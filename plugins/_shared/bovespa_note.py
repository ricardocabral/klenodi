"""Read the bundled brokers' single-sheet Bovespa Sinacor profile."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
import hashlib
from pathlib import Path
import re
import subprocess
import unicodedata
from zoneinfo import ZoneInfo

from klenodi.import_normalization import normalize_datetime, with_import_diagnostics


ISSUERS = {
    "xp-brokerage-notes": r"xp investimentos\b",
    "nubank-brokerage-notes": r"nu\s*invest(?:imentos\b|\s+corretora\b)|easynvest\b",
    "inter-brokerage-notes": r"inter (?:distribuidora de titulos\b|dtvm\b)|banco inter(?:\s+s\.?a\.?)?\s*$",
    "rico-brokerage-notes": r"rico corretora\b",
}
DATE = r"[0-9]{2}/[0-9]{2}/[0-9]{4}"
INTEGER = r"(?:[0-9]{1,3}(?:\.[0-9]{3})+|[0-9]+)"
MONEY = rf"{INTEGER},[0-9]{{2}}"
PRICE = rf"{INTEGER},[0-9]{{2,8}}"
NOTE_HEADER = re.compile(r"\bnr\.?\s+nota\s+folha\s+data (?:do )?pregao\s*$")
CLIENT_HEADER = re.compile(r"^\s*cliente\s{2,}c\.?p\.?f\.?\s*/")
COLUMNS = re.compile(
    r"^\s*q\s+negociacao\s+c/v\s+tipo mercado\s+prazo\s+"
    r"(?P<security>especificacao do titulo)\s+(?P<remarks>obs\.\s*\(\*\))\s+"
    r"quantidade\s+preco\s*/\s*ajuste\s+valor (?:da )?operacao\s*/\s*ajuste\s+d/c\s*$"
)
TRADE_PREFIX = re.compile(
    r"^\s*1\s*-\s*bovespa\s+(?P<side>[cv])\s+(?P<market>vista|fracionario)\s+"
)
TRADE_AMOUNTS = re.compile(
    rf"(?<!\S)(?P<quantity>{INTEGER})\s+(?P<price>{PRICE})\s+"
    rf"(?P<gross>{MONEY})\s+(?P<direction>[dc])\s*$"
)
SUMMARY = re.compile(r"^\s*resumo dos negocios\s+(?P<financial>resumo financeiro)\s*$")
MARKET_TOTALS = (
    r"debentures|opcoes\s*-\s*(?:compras|vendas)|operacoes a termo|"
    r"valor das oper\.\s+c/\s*titulos publ\.\s*\(v\.\s*nom\.\)"
)
NOTE_NET = rf"liquido para(?:\s+(?P<date>{DATE}))?"
FINANCIAL_AMOUNT = re.compile(rf"(?<!\S){MONEY}(?:\s+[dc])?\s*$")
FINANCIAL_FIELDS = {
    "clearing_gross_trade_balance": r"valor liquido das operacoes",
    "settlement_fee": r"taxa de liquidacao",
    "registration_fee": r"taxa de registro",
    "clearing_total": r"total cblc",
    "term_options_fee": r"taxa de termo\s*/\s*opcoes",
    "ana_fee": r"taxa a\.?n\.?a\.?",
    "exchange_fee": r"emolumentos",
    "exchange_total": r"total bovespa\s*/\s*soma",
    "operational_fee": r"taxa operacional",
    "brokerage_fee": r"corretagem",
    "broker_clearing_fee": r"clearing",
    "execution_fee": r"execucao",
    "in_house_execution_fee": r"execucao casa",
    "custody_fee": r"taxa de custodia",
    "taxes": r"impostos",
    "iss_tax": r"i\.?s\.?s\.?",
    "withheld_income_tax": rf"i\.?r\.?r\.?f\.?\s+s/\s*operacoes,\s*base\s*r\$\s*(?P<base>{MONEY})",
    "estimated_day_trade_withholding": r"i\.?r\.?r\.?f\.?\s+day trade(?:\s*\(projecao\))?",
    "other_costs": r"outros",
    "other_exchange_costs": r"outras bovespa",
    "operational_costs_total": r"total (?:custos|corretagem)\s*/\s*despesas",
    "note_net_settlement": NOTE_NET,
}
FINANCIAL_LINES = {
    field: re.compile(rf"(?<!\S)(?:{label})\s+(?P<amount>{MONEY})(?:\s+(?P<direction>[dc]))?\s*$")
    for field, label in FINANCIAL_FIELDS.items()
}
BR_TIMEZONE = ZoneInfo("America/Sao_Paulo")


def _read_layout(path: Path) -> tuple[str, str]:
    suffix = path.suffix.lower()
    if suffix not in {".pdf", ".txt"}:
        raise ValueError("Expected a brokerage note PDF or UTF-8 layout text")
    raw = path.read_bytes()
    content = raw
    if suffix == ".pdf":
        try:
            result = subprocess.run(
                ["pdftotext", "-layout", "-enc", "UTF-8", "-", "-"],
                input=raw,
                capture_output=True,
                check=True,
                timeout=30,
            )
        except FileNotFoundError as exc:
            raise ValueError("Install Poppler to read brokerage note PDFs with pdftotext") from exc
        except subprocess.CalledProcessError as exc:
            raise ValueError("Could not extract brokerage note PDF; use an unlocked PDF with text") from exc
        except subprocess.TimeoutExpired as exc:
            raise ValueError("Brokerage note PDF text extraction timed out") from exc
        content = result.stdout
    try:
        return content.decode("utf-8-sig"), hashlib.sha256(raw).hexdigest()
    except UnicodeDecodeError as exc:
        raise ValueError("Brokerage note layout text must use UTF-8") from exc


def _fold(line: str) -> str:
    # Keep column positions in sync with the original text.
    return "".join(
        unicodedata.normalize("NFD", letter)[0].lower()
        for letter in line
    )


def _one_line(lines: list[str], pattern: re.Pattern[str], label: str) -> tuple[int, re.Match[str]]:
    matches = [(index, match) for index, line in enumerate(lines) if (match := pattern.search(line))]
    if len(matches) != 1:
        raise ValueError(f"Unsupported Bovespa layout: expected one {label}")
    return matches[0]


def _parse_date(value: str) -> date:
    try:
        return datetime.strptime(value, "%d/%m/%Y").date()
    except ValueError as exc:
        raise ValueError("Invalid date in brokerage note") from exc


def _decimal(value: str) -> Decimal:
    return Decimal(value.replace(".", "").replace(",", "."))


def _money(amount: Decimal) -> dict:
    return {"amount": float(amount), "currency": "BRL"}


def _reference(index: int) -> str:
    return f"page:1:line:{index + 1}"


def _identity(header: list[str], provider: str) -> tuple[str, date]:
    _one_line(header, re.compile(r"^\s*nota de (?:negociacao|corretagem)\b"), "brokerage note title")
    client_index, _ = _one_line(header, CLIENT_HEADER, "client header")
    issuer_lines = header[:client_index]
    issuers = {
        issuer for issuer, pattern in ISSUERS.items()
        if any(re.match(rf"^\s*(?:{pattern})", line) for line in issuer_lines)
    }
    clear_header = any(re.match(r"^\s*clear corretora\b", line) for line in issuer_lines)
    if issuers != {provider} or clear_header:
        raise ValueError(f"Broker header does not identify {provider}")

    note_index, _ = _one_line(issuer_lines, NOTE_HEADER, "note header")
    if client_index + 1 >= len(header):
        raise ValueError("Missing Bovespa client reference")
    note = re.fullmatch(rf"\s*([0-9]{{1,24}})\s+1\s+({DATE})\s*", header[note_index + 1])
    client = re.match(r"^\s*([0-9][a-z0-9-]{2,23})(?:\s{2,}|\s*$)", header[client_index + 1])
    if note is None or client is None or int(note[1]) == 0:
        raise ValueError("Expected a note number, first sheet, trade date and client reference")
    trade_date = _parse_date(note[2])
    client_key = client[1].lstrip("0")
    if not client_key:
        raise ValueError("Invalid Bovespa client reference")
    identity = f"{provider}:{client_key}:{int(note[1])}:{trade_date.isoformat()}"
    return f"{provider}-{hashlib.sha256(identity.encode()).hexdigest()}", trade_date


def _trade_columns(folded: list[str], start: int, end: int) -> tuple[int, re.Match[str]]:
    column_line = folded[start].rstrip()
    if column_line.endswith("obs.") and start + 1 < end:
        start += 1
        column_line += " " + folded[start].lstrip()
    columns = COLUMNS.fullmatch(column_line)
    if columns is None:
        raise ValueError("Unsupported Bovespa execution column layout")
    return start + 1, columns


def _trades(
    lines: list[str], folded: list[str], start: int, end: int, columns: re.Match[str],
) -> tuple[list[dict], dict[str, Decimal]]:
    rows = []
    totals = {"buy": Decimal(0), "sell": Decimal(0)}
    for index in range(start, end):
        line = folded[index]
        if not line.strip():
            continue
        source_ref = _reference(index)
        prefix = TRADE_PREFIX.match(line)
        if prefix is None:
            raise ValueError(f"Unsupported Bovespa execution at {source_ref}; expected an unqualified spot trade")
        numbers = TRADE_AMOUNTS.search(line)
        remark_column = columns.start("remarks")
        # Spot rows leave the maturity column blank.
        title_start = prefix.end()
        if numbers is None or not columns.start("security") - 2 <= title_start < remark_column <= numbers.start():
            raise ValueError(f"Invalid Bovespa execution columns at {source_ref}")
        title = " ".join(lines[index][title_start:remark_column].split())
        remarks = "".join(lines[index][remark_column:numbers.start()].split())
        if not title or len(title) > 100 or not re.fullmatch(r"[A-Z0-9#]{0,8}", remarks):
            raise ValueError(f"Invalid Bovespa execution description at {source_ref}")
        quantity = int(numbers["quantity"].replace(".", ""))
        price = _decimal(numbers["price"])
        gross = _decimal(numbers["gross"])
        side, direction = ("buy", "d") if prefix["side"] == "c" else ("sell", "c")
        if quantity <= 0 or price <= 0 or gross <= 0 or quantity * price != gross or numbers["direction"] != direction:
            raise ValueError(f"Unreconciled Bovespa execution at {source_ref}")
        totals[side] += gross
        rows.append({
            "source_ref": source_ref,
            "side": side,
            "market": "spot" if prefix["market"] == "vista" else "fractional",
            "reported_security": title,
            "quantity": quantity,
            "unit_price": _money(price),
            "gross_value": _money(gross),
            "debit_credit": direction.upper(),
            "remarks": remarks,
        })
    if not rows:
        raise ValueError("No Bovespa spot executions found")
    return rows, totals


def _verify_spot_totals(lines: list[str], totals: dict[str, Decimal]) -> None:
    for side, label in (("buy", "compras"), ("sell", "vendas")):
        pattern = re.compile(rf"^\s*{label} a vista\s+({MONEY})(?=\s|$)")
        values = [match[1] for line in lines if (match := pattern.search(line))]
        if len(values) != 1 or _decimal(values[0]) != totals[side]:
            raise ValueError("Bovespa spot executions do not match the note totals")
    outside_spot = re.compile(rf"^\s*(?:{MARKET_TOTALS})\s+({MONEY})(?=\s|$)")
    if any(_decimal(match[1]) for line in lines if (match := outside_spot.search(line))):
        raise ValueError("Bovespa note reports totals outside the spot market")


def _financial(
    lines: list[str], start: int, financial_column: int, trade_date: date, totals: dict[str, Decimal],
) -> list[dict]:
    rows = {}
    for index, line in enumerate(lines, start):
        for field, pattern in FINANCIAL_LINES.items():
            match = pattern.search(line)
            if not match:
                continue
            if field in rows:
                raise ValueError(f"Repeated financial field in brokerage note at {_reference(index)}")
            values = match.groupdict()
            amount = _decimal(values["amount"])
            direction = values["direction"]
            row = {"source_ref": _reference(index), "field": field, "money": _money(amount)}
            if direction:
                row["debit_credit"] = direction.upper()
            if values.get("base"):
                row["reported_tax_base"] = _money(_decimal(values["base"]))
            if field == "clearing_gross_trade_balance":
                signed = -amount if direction == "d" else amount
                if (amount and not direction) or signed != totals["sell"] - totals["buy"]:
                    raise ValueError("Bovespa gross trade balance does not match the note totals")
            if field == "note_net_settlement":
                if amount and not direction:
                    raise ValueError("Missing net settlement debit or credit in brokerage note")
                if values.get("date"):
                    settlement_date = _parse_date(values["date"])
                    if settlement_date < trade_date:
                        raise ValueError("Brokerage note settlement date precedes the trade date")
                    row["reported_settlement_date"] = settlement_date.isoformat()
            rows[field] = row
            break
        else:
            if "note_net_settlement" not in rows and FINANCIAL_AMOUNT.search(line[financial_column:]):
                raise ValueError(f"Unsupported financial line in brokerage note at {_reference(index)}")
    if "note_net_settlement" not in rows:
        raise ValueError("Missing net settlement amount in brokerage note")
    return list(rows.values())


def parse_statement(path: Path, provider: str) -> dict:
    layout, digest = _read_layout(path)
    pages = layout.rstrip("\r\n").removesuffix("\f").split("\f")
    if len(pages) != 1:
        raise ValueError("Bovespa importer supports single-page notes only")
    lines = pages[0].splitlines()
    folded = [_fold(line) for line in lines]
    trade_heading, _ = _one_line(folded, re.compile(r"^\s*negocios realizados\s*$"), "execution table")
    summary, headings = _one_line(folded, SUMMARY, "financial summary")
    if summary <= trade_heading + 2:
        raise ValueError("Bovespa financial summary must follow the execution table")
    observation_id, trade_date = _identity(folded[:trade_heading], provider)
    first_row, columns = _trade_columns(folded, trade_heading + 1, summary)
    trades, totals = _trades(lines, folded, first_row, summary, columns)
    summary_lines = folded[summary + 1:]
    _verify_spot_totals(summary_lines, totals)
    financial = _financial(summary_lines, summary + 1, headings.start("financial"), trade_date, totals)

    trade_day = trade_date.isoformat()
    observation = {
        "id": observation_id,
        "provider": provider,
        "period_start": trade_day,
        "period_end": trade_day,
        "currency": "BRL",
        "source": {"path": "[redacted]", "sha256": digest, "page_count": 1},
        "sections": [
            {"name": "Negócios realizados", "page": 1, "text": "", "rows": trades},
            {"name": "Resumo Financeiro", "page": 1, "text": "", "rows": financial},
        ],
        "metadata": {"layout_profile": "bovespa-sinacor-single-page-v1", "reported_trade_date": trade_day},
    }
    payload = with_import_diagnostics(
        {
            "provider": provider,
            "generated_at": normalize_datetime(trade_day, naive_timezone=BR_TIMEZONE),
            "statement_observations": [observation],
        },
        history_coverage=[{
            "scope": observation_id,
            "status": "partial",
            "from": trade_day,
            "through": trade_day,
            "event_types": [],
            "reasons": ["brokerage_note_observations_only"],
        }],
        unsupported_events=[],
    )
    payload["metadata"]["rikdom_import_diagnostics"]["document_fingerprint"] = digest
    return payload
