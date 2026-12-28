from __future__ import annotations

from datetime import datetime
from decimal import Decimal
import hashlib
from pathlib import Path
import re
import subprocess
import unicodedata
from zoneinfo import ZoneInfo

from klenodi.import_normalization import normalize_datetime, with_import_diagnostics
from klenodi.plugin_engine.hookspecs import hookimpl


PROVIDER = "clear-brokerage-notes"
PROFILE = "clear-bovespa-single-page-v1"
DATE = r"\d{2}/\d{2}/\d{4}"
INTEGER = r"(?:[0-9]+|[0-9]{1,3}(?:\.[0-9]{3})+)"
AMOUNT = rf"{INTEGER},\d{{2}}"
BR_TIMEZONE = ZoneInfo("America/Sao_Paulo")

NOTE_HEADER = re.compile(r"^\s*nr\. nota\s+folha\s+data pregao\s*$")
CLIENT_HEADER = re.compile(r"^\s*cliente\s{2,}c\.p\.f\.")
COLUMNS = re.compile(
    r"\bnegociacao\s+c/v\s+tipo mercado\s+prazo\s+especificacao do titulo\s+"
    r"(?P<remarks>obs\.\s*\(\*\))\s+quantidade\s+preco\s*/\s*ajuste\s+"
    r"valor operacao\s*/\s*ajuste\s+d/c\s*$"
)
TRADE_PREFIX = re.compile(r"^\s*(?P<qualified>[0-9A-Z]\s+)?1-BOVESPA\s+(?P<side>[CV])\s+")
TRADE_NUMBERS = re.compile(
    rf"(?<!\S)(?P<quantity>{INTEGER})\s+(?P<unit_price>{AMOUNT})\s+"
    rf"(?P<gross_value>{AMOUNT})\s+(?P<direction>[DC])\s*$"
)
FINANCIAL_FIELDS = {
    "clearing_gross_trade_balance": r"valor liquido das operacoes",
    "settlement_fee": r"taxa de liquidacao",
    "registration_fee": r"taxa de registro",
    "exchange_fee": r"emolumentos",
    "operational_costs_total": r"total (?:custos|corretagem)\s*/\s*despesas",
    "note_net_settlement": rf"liquido para(?:\s+(?P<date>{DATE}))?",
}


def _read_layout(path: Path) -> tuple[str, str]:
    if path.suffix.lower() not in {".pdf", ".txt"}:
        raise ValueError("Clear importer expects a PDF or UTF-8 layout text file")
    raw = path.read_bytes()
    if path.suffix.lower() == ".pdf":
        try:
            extraction = subprocess.run(
                ["pdftotext", "-layout", "-enc", "UTF-8", "-", "-"],
                input=raw,
                capture_output=True,
                check=True,
            )
        except FileNotFoundError as exc:
            raise ValueError("pdftotext is required for Clear PDFs; install Poppler") from exc
        except subprocess.CalledProcessError as exc:
            raise ValueError("Could not extract the Clear PDF; use an unlocked PDF with text") from exc
        layout = extraction.stdout
    else:
        layout = raw
    try:
        return layout.decode("utf-8-sig"), hashlib.sha256(raw).hexdigest()
    except UnicodeDecodeError as exc:
        raise ValueError("Clear layout text must be UTF-8") from exc


def _fold(text: str) -> str:
    return "".join(
        letter for letter in unicodedata.normalize("NFD", text.casefold())
        if not unicodedata.combining(letter)
    )


def _header_index(lines: list[str], pattern: re.Pattern[str]) -> int:
    matches = [index for index, line in enumerate(lines) if pattern.search(line)]
    if len(matches) != 1 or matches[0] + 1 == len(lines):
        raise ValueError("Unsupported Clear Bovespa layout: missing or repeated header")
    return matches[0]


def _trade_columns(lines: list[str], header_index: int) -> tuple[int, int]:
    header = lines[header_index].rstrip()
    first_trade = header_index + 1
    if header.endswith("obs.") and first_trade < len(lines):
        header += " " + lines[first_trade].lstrip()
        first_trade += 1
    columns = COLUMNS.search(header)
    if columns is None:
        raise ValueError("Unsupported Clear Bovespa execution column layout")
    return first_trade, columns.start("remarks")


def _date(value: str) -> str:
    try:
        return datetime.strptime(value, "%d/%m/%Y").date().isoformat()
    except ValueError as exc:
        raise ValueError("Clear Bovespa note contains an invalid date") from exc


def _amount(value: str) -> Decimal:
    return Decimal(value.replace(".", "").replace(",", "."))


def _money(amount: Decimal) -> dict:
    return {"amount": float(amount), "currency": "BRL"}


def _trade_rows(lines: list[str], first_line: int, remark_column: int, scope: str) -> tuple[list, list]:
    rows, unsupported = [], []
    for line_number, line in enumerate(lines, first_line):
        if not line.strip():
            continue
        source_ref = f"page:1:line:{line_number}"
        prefix = TRADE_PREFIX.match(line)
        if prefix is None:
            raise ValueError(f"Unrecognized Clear Bovespa trade row at {source_ref}")
        spot = re.match(r"VISTA\s+", line[prefix.end():])
        if spot is None or prefix["qualified"]:
            unsupported.append({
                "source_ref": source_ref,
                "source_event": "Bovespa execution",
                "reason": "outside_unqualified_spot_market_profile",
                "scope": scope,
                "affects_quantity": True,
                "affects_cash": True,
            })
            continue
        numbers = TRADE_NUMBERS.search(line)
        title_start = prefix.end() + spot.end()
        if numbers is None or not title_start < remark_column <= numbers.start():
            raise ValueError(f"Invalid Clear Bovespa execution columns at {source_ref}")
        title = " ".join(line[title_start:remark_column].split())
        remarks = "".join(line[remark_column:numbers.start()].split())
        if not title or len(title) > 80 or not re.fullmatch(r"[A-Z0-9#]{0,8}", remarks):
            raise ValueError(f"Invalid Clear Bovespa execution description at {source_ref}")
        quantity = int(numbers["quantity"].replace(".", ""))
        unit_price = _amount(numbers["unit_price"])
        gross_value = _amount(numbers["gross_value"])
        direction = {"C": "D", "V": "C"}[prefix["side"]]
        if quantity <= 0 or unit_price <= 0 or quantity * unit_price != gross_value or numbers["direction"] != direction:
            raise ValueError(f"Unreconciled Clear Bovespa execution at {source_ref}")
        rows.append({
            "source_ref": source_ref,
            "side": {"C": "buy", "V": "sell"}[prefix["side"]],
            "reported_security": title,
            "quantity": quantity,
            "unit_price": _money(unit_price),
            "gross_value": _money(gross_value),
            "debit_credit": direction,
            "remarks": remarks,
        })
    return rows, unsupported


def _financial_rows(lines: list[str], first_line: int) -> list[dict]:
    rows = []
    for field, label in FINANCIAL_FIELDS.items():
        pattern = re.compile(rf"\b{label}\s+(?P<amount>{AMOUNT})(?:\s+(?P<direction>[dc]))?\s*$")
        matches = [
            (index, match) for index, line in enumerate(lines, first_line)
            if (match := pattern.search(line))
        ]
        if len(matches) > 1:
            raise ValueError("Repeated financial field in Clear Bovespa note")
        if not matches:
            continue
        index, match = matches[0]
        row = {
            "source_ref": f"page:1:line:{index}",
            "field": field,
            "money": _money(_amount(match["amount"])),
        }
        if match["direction"]:
            row["debit_credit"] = match["direction"].upper()
        if match.groupdict().get("date"):
            row["reported_settlement_date"] = _date(match["date"])
        rows.append(row)
    if not any(row["field"] == "note_net_settlement" for row in rows):
        raise ValueError("Missing net settlement amount in Clear Bovespa note")
    return rows


def _verify_spot_totals(lines: list[str], trades: list[dict]) -> None:
    for side, label in (("buy", "compras"), ("sell", "vendas")):
        pattern = re.compile(rf"^\s*{label} a vista\s+({AMOUNT})(?=\s|$)")
        totals = [match[1] for line in lines if (match := pattern.search(line))]
        amount = sum(Decimal(str(row["gross_value"]["amount"])) for row in trades if row["side"] == side)
        if len(totals) != 1 or _amount(totals[0]) != amount:
            raise ValueError("Clear Bovespa spot executions do not match the note totals")


def parse_statement(path: Path) -> dict:
    text, source_digest = _read_layout(path)
    pages = text.rstrip("\r\n").removesuffix("\f").split("\f")
    if len(pages) != 1:
        raise ValueError("Clear Bovespa importer supports single-page notes only")
    lines = pages[0].splitlines()
    folded = [_fold(line) for line in lines]
    trade_start = _header_index(folded, re.compile(r"^\s*negocios realizados\s*$"))
    header = folded[:trade_start]
    if not any(re.match(r"^\s*clear corretora\b", line) for line in header):
        raise ValueError("Clear Bovespa broker header not found")
    note_index = _header_index(header, NOTE_HEADER)
    note = re.fullmatch(rf"\s*(\d+)\s+1\s+({DATE})\s*", header[note_index + 1])
    if note is None:
        raise ValueError("Clear Bovespa note requires a note number, first sheet and trade date")
    trade_date = _date(note[2])
    client_index = _header_index(header, CLIENT_HEADER)
    client = re.match(r"^\s*(\d[A-Za-z0-9-]{2,23})\s{2,}", lines[client_index + 1])
    if client is None:
        raise ValueError("Clear Bovespa client reference not found")
    identity = f"{PROVIDER}:{client[1].upper()}:{note[1].lstrip('0')}:{trade_date}"
    observation_id = f"{PROVIDER}-{hashlib.sha256(identity.encode()).hexdigest()}"
    first_trade, remark_column = _trade_columns(folded, trade_start + 1)
    summary = _header_index(
        folded, re.compile(r"^\s*resumo dos negocios\s+resumo financeiro\s*$"),
    )
    if summary <= first_trade:
        raise ValueError("Clear Bovespa financial summary must follow executions")
    trades, unsupported = _trade_rows(
        lines[first_trade:summary], first_trade + 1, remark_column, observation_id,
    )
    if not trades:
        raise ValueError("No supported spot executions in Clear Bovespa note")
    summary_lines = folded[summary + 1:]
    if not unsupported:
        _verify_spot_totals(summary_lines, trades)
    financial = _financial_rows(summary_lines, summary + 2)

    observation = {
        "id": observation_id,
        "provider": PROVIDER,
        "period_start": trade_date,
        "period_end": trade_date,
        "currency": "BRL",
        "source": {"path": "[redacted]", "sha256": source_digest, "page_count": 1},
        "sections": [
            {"name": "Negócios realizados", "page": 1, "text": "", "rows": trades},
            {"name": "Resumo Financeiro", "page": 1, "text": "", "rows": financial},
        ],
        "metadata": {"layout_profile": PROFILE, "reported_trade_date": trade_date},
    }
    payload = with_import_diagnostics(
        {
            "provider": PROVIDER,
            "generated_at": normalize_datetime(trade_date, naive_timezone=BR_TIMEZONE),
            "statement_observations": [observation],
        },
        history_coverage=[{
            "scope": observation_id,
            "status": "partial",
            "from": trade_date,
            "through": trade_date,
            "event_types": [],
            "reasons": ["brokerage_note_observations_only"],
        }],
        unsupported_events=unsupported,
    )
    payload["metadata"]["rikdom_import_diagnostics"]["document_fingerprint"] = source_digest
    return payload


class Plugin:
    @hookimpl
    def source_input(self, ctx, input_path):
        return parse_statement(Path(input_path))
