from __future__ import annotations

import csv
import hashlib
import json
import re
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from klenodi.import_normalization import parse_decimal, with_import_diagnostics
from klenodi.plugin_engine.hookspecs import hookimpl

_PROVIDER = "robinhood-csv"
_SCOPE = f"{_PROVIDER}:unverified-account"
_REQUIRED_COLUMNS = {
    "activity date",
    "process date",
    "settle date",
    "instrument",
    "description",
    "trans code",
    "quantity",
    "price",
    "amount",
}
_OPTIONAL_COLUMNS = {"account type", "suppressed"}
_FOOTER_PREFIX = "the data provided is for informational purposes only"
_EVENT_TYPES = {"BUY": "buy", "SELL": "sell", "CDIV": "dividend", "INT": "interest"}
_OPTION_SYMBOL = re.compile(r"[A-Z0-9]{1,6} *[0-9]{6}[CP][0-9]{8}")
_OPTION_DESCRIPTION = re.compile(
    r"\b[0-9]{1,2}/[0-9]{1,2}/(?:[0-9]{4}|[0-9]{2})\s+(?:call|put)\s+\$?\s*[0-9]",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class _Record:
    day: str
    signature: str
    evidence: str
    payload: dict[str, Any]
    supported: bool


def _encode(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _read_rows(path: Path) -> list[tuple[int, dict[str, str]]]:
    rows: list[tuple[int, dict[str, str]]] = []
    saw_footer = False
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        try:
            columns = [part.strip().casefold() for part in next(reader, [])]
            columns_set = set(columns)
            if len(columns_set) != len(
                columns
            ) or not _REQUIRED_COLUMNS <= columns_set <= (
                _REQUIRED_COLUMNS | _OPTIONAL_COLUMNS
            ):
                raise ValueError("Expected the Robinhood account activity CSV header")
            for values in reader:
                line = reader.line_num
                parts = [value.strip() for value in values]
                nonempty = [part for part in parts if part]
                if not nonempty:
                    continue
                if len(nonempty) == 1 and nonempty[0].casefold().startswith(
                    _FOOTER_PREFIX
                ):
                    saw_footer = True
                    continue
                if saw_footer or len(parts) != len(columns):
                    raise ValueError(f"Malformed Robinhood activity CSV at line {line}")
                row = dict(zip(columns, parts, strict=True))
                if row.get("account type", "").casefold() not in {"", "individual"}:
                    raise ValueError(
                        f"Expected an individual brokerage Account Type at line {line}"
                    )
                rows.append((line, row))
        except (csv.Error, UnicodeError) as error:
            raise ValueError(
                f"Malformed Robinhood activity CSV near line {reader.line_num + 1}"
            ) from error
    if not rows:
        raise ValueError("Robinhood activity CSV contains no activity rows")
    return rows


def _day(value: str, field: str, line: int) -> str:
    try:
        return datetime.strptime(value, "%m/%d/%Y").date().isoformat()
    except ValueError:
        raise ValueError(
            f"Robinhood activity CSV has invalid {field} at line {line}"
        ) from None


def _number(value: str, field: str, line: int, *, dollar: bool = False) -> float:
    parenthesized = dollar and value.startswith("(") and value.endswith(")")
    if parenthesized:
        value = value[1:-1].strip()
    if dollar:
        value = "-" + value[2:] if value.startswith("-$") else value.removeprefix("$")
    normalized = value.strip()
    if parenthesized and normalized.startswith(("-", "+")):
        raise ValueError(f"Robinhood activity CSV has invalid {field} at line {line}")
    amount = parse_decimal(normalized, decimal_separator=".", grouping_separator=",")
    if amount is None:
        raise ValueError(f"Robinhood activity CSV has invalid {field} at line {line}")
    return -amount if parenthesized else amount


def _unsupported(day: str, code: str, row: dict[str, str], reason: str) -> _Record:
    evidence = _encode(
        [
            day,
            code,
            *(
                row.get(field)
                for field in (
                    "instrument",
                    "quantity",
                    "price",
                    "amount",
                    "process date",
                    "settle date",
                    "suppressed",
                )
            ),
        ]
    )
    return _Record(
        day,
        _digest(evidence),
        evidence,
        {
            "source_event": code,
            "reason": reason,
            "scope": _SCOPE,
            "affects_quantity": code not in {"ACH", "CDIV", "INT"},
            "affects_cash": True,
        },
        False,
    )


def _record(line: int, row: dict[str, str]) -> _Record:
    day = _day(row["activity date"], "Activity Date", line)
    code = row["trans code"].upper()
    if not re.fullmatch(r"[A-Z0-9]{1,16}", code):
        raise ValueError(
            f"Robinhood activity CSV has invalid Trans Code at line {line}"
        )
    event_type = _EVENT_TYPES.get(code)
    if event_type is None:
        return _unsupported(
            day, code, row, "No supported mapping for this source transaction code"
        )
    if row.get("suppressed", "").casefold() not in ("", "false", "no", "0"):
        return _unsupported(
            day, code, row, "The source suppression flag requires review"
        )

    ticker = row["instrument"].upper()
    trade = event_type in {"buy", "sell"}
    if trade and (
        _OPTION_SYMBOL.fullmatch(ticker)
        or _OPTION_DESCRIPTION.search(row["description"])
    ):
        return _unsupported(
            day, code, row, "The reported option contract requires review"
        )
    if (ticker or trade or code == "CDIV") and not re.fullmatch(
        r"[A-Z][A-Z0-9./-]{0,19}", ticker
    ):
        return _unsupported(
            day,
            code,
            row,
            "The source instrument is missing or has an unsupported identifier",
        )

    amount = _number(row["amount"], "amount", line, dollar=True)
    if (event_type == "buy" and amount >= 0) or (event_type != "buy" and amount <= 0):
        return _unsupported(
            day, code, row, "The reported amount is zero or its sign requires review"
        )

    metadata: dict[str, Any] = {
        "source_code": code,
        "date_precision": "day",
        "date_basis": "source_activity_date",
    }
    for field, key in (
        ("process date", "reported_process_date"),
        ("settle date", "reported_settle_date"),
    ):
        if row[field]:
            metadata[key] = _day(row[field], field.title(), line)
    if row["price"]:
        metadata["reported_unit_price"] = _number(
            row["price"], "price", line, dollar=True
        )
    if event_type in {"dividend", "interest"}:
        metadata["rikdom_income"] = {"version": 1, "amount_basis": "unknown"}

    activity = {
        "event_type": event_type,
        "status": "posted",
        "effective_at": f"{day}T00:00:00Z",
        "money": {"amount": amount, "currency": "USD"},
        "metadata": metadata,
    }
    if ticker:
        activity["instrument"] = {"ticker": ticker}
    if trade:
        quantity = _number(row["quantity"], "quantity", line)
        if quantity <= 0:
            return _unsupported(
                day, code, row, "A positive reported trade quantity is required"
            )
        activity["quantity"] = quantity

    # Separate same-day executions by occurrence. Corrected amounts or quantities
    # change the document evidence while keeping the anonymous overlap signature.
    signature = _digest(_encode([day, code, ticker]))
    return _Record(day, signature, _encode(activity), activity, True)


class Plugin:
    @hookimpl
    def source_input(self, ctx, input_path):
        records = [_record(line, row) for line, row in _read_rows(Path(input_path))]
        # A sorted multiset preserves two identical executions and ignores row order.
        document = _digest(_encode(sorted(record.evidence for record in records)))
        occurrences: Counter[str] = Counter()
        activities, unsupported_events = [], []
        for record in sorted(
            records, key=lambda item: (item.day, item.signature, item.evidence)
        ):
            occurrence = occurrences[record.signature]
            occurrences[record.signature] += 1
            source_ref = f"{_PROVIDER}:{record.signature[:24]}:{occurrence}"
            record.payload["source_ref"] = source_ref
            if not record.supported:
                unsupported_events.append(record.payload)
                continue
            record.payload.update(id=source_ref, idempotency_key=source_ref)
            record.payload["metadata"]["rikdom_source_identity"] = {
                "version": 1,
                "scope": _SCOPE,
                "document_fingerprint": document,
                "signature": record.signature,
                "occurrence": occurrence,
                "kind": "anonymous",
            }
            activities.append(record.payload)

        reasons = ["account_id_not_reported", "statement_period_not_reported"]
        if unsupported_events:
            reasons.append("unsupported_source_events")
        payload = with_import_diagnostics(
            {
                "provider": _PROVIDER,
                "generated_at": f"{max(record.day for record in records)}T00:00:00Z",
                "base_currency": "USD",
                "activities": activities,
            },
            history_coverage=[
                {
                    "scope": _SCOPE,
                    "status": "partial" if unsupported_events else "unknown",
                    "event_types": sorted(
                        {activity["event_type"] for activity in activities}
                    ),
                    "reasons": reasons,
                }
            ],
            unsupported_events=unsupported_events,
        )
        payload["metadata"]["rikdom_import_diagnostics"]["document_fingerprint"] = (
            document
        )
        return payload
