#!/usr/bin/env python3
from __future__ import annotations

import csv
import hashlib
import io
import json
import sys
from datetime import datetime, timezone
from functools import partial
from math import isclose
from pathlib import Path
from typing import Any

from klenodi.import_normalization import normalize_currency, normalize_datetime as _normalize_datetime, parse_decimal as _parse_decimal

# This export dialect uses ISO dates and UTC for dates without a zone.
normalize_datetime = partial(_normalize_datetime, naive_timezone=timezone.utc)

PROVIDER = "wealthfolio_activity_csv"

_HEADER_ALIASES: dict[str, str] = {
    "date": "date",
    "activity_date": "date",
    "activitydate": "date",
    "symbol": "symbol",
    "ticker": "symbol",
    "asset_symbol": "symbol",
    "isin": "isin",
    "name": "name",
    "asset_name": "name",
    "quantity": "quantity",
    "shares": "quantity",
    "units": "quantity",
    "activity_type": "activity_type",
    "activitytype": "activity_type",
    "type": "activity_type",
    "unit_price": "unit_price",
    "unitprice": "unit_price",
    "price": "unit_price",
    "amount": "amount",
    "value": "amount",
    "currency": "currency",
    "fee": "fee",
    "fees": "fee",
    "tax": "tax",
    "account_id": "account_id",
    "accountid": "account_id",
    "account": "account_id",
    "comment": "comment",
    "note": "comment",
    "is_draft": "is_draft",
    "isdraft": "is_draft",
    "id": "id",
    "activity_id": "id",
}

_ACTIVITY_TYPE_MAP: dict[str, str] = {
    "buy": "buy",
    "sell": "sell",
    "dividend": "dividend",
    "interest": "interest",
    "deposit": "transfer_in",
    "withdrawal": "transfer_out",
    "fee": "fee",
    "transfer_in": "transfer_in",
    "transfer-in": "transfer_in",
    "transfer_out": "transfer_out",
    "transfer-out": "transfer_out",
    "conversion_in": "transfer_in",
    "conversion_out": "transfer_out",
    "split": "split",
    "add_holding": "transfer_in",
    "remove_holding": "transfer_out",
    "tax": "tax_withheld",
    "tax_refund": "tax_withheld",
    "income": "income",
}

_NEGATIVE_CASHFLOW = {"buy", "transfer_out", "fee"}

# The native export's "symbol" is the asset ID. "assetSymbol" is the ticker.
_NATIVE_EXPORT_MARKERS = {"accountid", "activitytype", "assetsymbol"}
_NATIVE_HEADER_ALIASES = _HEADER_ALIASES | {
    "symbol": "asset_id",
    "assetsymbol": "symbol",
    "assetname": "name",
    "instrumenttype": "instrument_type",
    "assetcontractmultiplier": "contract_multiplier",
    "status": "status",
}
_NATIVE_STATUSES = {"posted": "posted", "pending": "pending", "draft": "pending", "void": "cancelled"}
_NATIVE_DERIVATIVES = {"option", "future", "futures", "forward", "swap", "cfd", "warrant"}
_NATIVE_ASSET_MOVES = {"transfer_in", "transfer_out", "conversion_in", "conversion_out", "add_holding", "remove_holding"}


def _now_iso() -> str:
    return datetime.now(tz=timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _detect_delimiter(sample: str) -> str:
    candidates = [",", ";", "\t", "|"]
    counts = {c: sample.count(c) for c in candidates}
    delimiter = max(counts, key=lambda c: counts[c])
    if counts[delimiter] == 0:
        return ","
    return delimiter


def _read_rows(path: Path) -> tuple[list[dict[str, str]], str, bool]:
    raw = path.read_text(encoding="utf-8-sig")
    if not raw.strip():
        raise ValueError("Wealthfolio activity CSV input is empty")
    delimiter = _detect_delimiter(raw.split("\n", 1)[0])
    reader = csv.DictReader(io.StringIO(raw), delimiter=delimiter)
    headers = {header.strip().lower() for header in reader.fieldnames or []}
    native_export = _NATIVE_EXPORT_MARKERS <= headers
    aliases = _NATIVE_HEADER_ALIASES if native_export else _HEADER_ALIASES
    rows: list[dict[str, str]] = []
    for raw_row in reader:
        if raw_row is None:
            continue
        normalized: dict[str, str] = {}
        for header, value in raw_row.items():
            if header is None:
                continue
            key = aliases.get(header.strip().lower())
            if key is None:
                continue
            if value is None:
                continue
            text = value.strip()
            if not text:
                continue
            normalized[key] = text
        if normalized:
            rows.append(normalized)
    return rows, ("," if delimiter == ";" else "."), native_export


def _stable_id(row: dict[str, str]) -> str:
    # Tax was ignored by the original dialect. Adding evidence must not rekey old rows.
    row = {key: value for key, value in row.items() if key != "tax"}
    digest = hashlib.sha256(
        json.dumps(row, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    return f"wf-csv-{digest[:16]}"


def _resolve_event_type(raw: str) -> tuple[str, str]:
    text = raw.strip().lower().replace("-", "_")
    return _ACTIVITY_TYPE_MAP.get(text, "other"), text


def _parse_bool(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "y", "t"}


def _parse_date(row: dict[str, str], row_id: str) -> str:
    raw = row.get("date")
    if not raw:
        raise ValueError(
            f"Wealthfolio activity CSV row '{row_id}' is missing required date column"
        )
    normalized = normalize_datetime(raw)
    if normalized:
        return normalized
    raise ValueError(
        f"Wealthfolio activity CSV row '{row_id}' has unparseable date '{raw}'"
    )


def _native_amount(
    row: dict[str, str], activity_id: str, source_type: str, event_type: str,
    amount: float | None, quantity: float | None, price: float | None,
    fee: float | None, tax: float | None, decimal_separator: str,
) -> float:
    label = f"Wealthfolio native activity CSV row '{activity_id}'"
    if amount is None:
        raise ValueError(f"{label} requires an explicit amount")

    multiplier = row.get("contract_multiplier")
    if row.get("instrument_type", "").casefold() in _NATIVE_DERIVATIVES or (
        multiplier is not None and _parse_decimal(multiplier, decimal_separator=decimal_separator) != 1
    ):
        raise ValueError(f"{label} uses an unsupported derivative or contract multiplier")

    if source_type in _NATIVE_ASSET_MOVES and (row.get("asset_id") or row.get("symbol")):
        raise ValueError(f"{label} requires reviewed evidence for an asset-linked transfer")

    charges = abs(fee or 0) + abs(tax or 0)
    if event_type in {"buy", "sell"}:
        # The provider reports net settlement. Klenodi stores consideration and costs separately.
        gross = abs(amount) + (charges if event_type == "sell" else -charges)
        if quantity is None or price is None or gross <= 0 or (
            event_type == "sell" and amount < 0
        ) or not isclose(
            gross, abs(quantity) * price, rel_tol=1e-9, abs_tol=0.01,
        ):
            raise ValueError(f"{label} has trade cash that cannot be reconciled")
        return gross

    if event_type in {"transfer_in", "transfer_out"}:
        gross = abs(amount) + (charges if event_type == "transfer_in" else -charges)
        if gross < 0:
            raise ValueError(f"{label} has transfer cash that cannot be reconciled")
        return gross

    if event_type in {"fee", "tax_withheld", "reimbursement"}:
        return abs(amount)
    return amount


def _normalize_row(
    row: dict[str, str], *, decimal_separator: str, native_export: bool,
) -> dict[str, Any]:
    if native_export and "id" not in row:
        raise ValueError("Wealthfolio native activity CSV row is missing its source id")
    activity_id = row.get("id") or _stable_id(row)
    raw_type = row.get("activity_type") or ""
    if not raw_type:
        raise ValueError(
            f"Wealthfolio activity CSV row '{activity_id}' is missing activity_type"
        )
    event_type, normalized_type = _resolve_event_type(raw_type)
    if native_export and normalized_type == "tax_refund":
        event_type = "reimbursement"
    raw_status = row.get("status", "").lower()
    if native_export:
        if raw_status not in _NATIVE_STATUSES:
            raise ValueError(f"Wealthfolio activity CSV row '{activity_id}' has invalid native activity status")
        status = _NATIVE_STATUSES[raw_status]
    else:
        status = "pending" if _parse_bool(row.get("is_draft", "")) else "posted"
    effective_at = _parse_date(row, activity_id)

    currency = normalize_currency(row.get("currency"))
    if not currency:
        raise ValueError(
            f"Wealthfolio activity CSV row '{activity_id}' is missing currency"
        )

    quantity = _parse_decimal(row.get("quantity"), decimal_separator=decimal_separator, grouping_separator="." if decimal_separator == "," else ",")
    unit_price = _parse_decimal(row.get("unit_price"), decimal_separator=decimal_separator, grouping_separator="." if decimal_separator == "," else ",")
    explicit_amount = _parse_decimal(row.get("amount"), decimal_separator=decimal_separator, grouping_separator="." if decimal_separator == "," else ",")
    fee_amount = _parse_decimal(row.get("fee"), decimal_separator=decimal_separator, grouping_separator="." if decimal_separator == "," else ",")

    tax_amount = _parse_decimal(row.get("tax"), decimal_separator=decimal_separator, grouping_separator="." if decimal_separator == "," else ",")
    for field, value in (("amount", explicit_amount), ("fee", fee_amount), ("tax", tax_amount)):
        if field in row and value is None:
            raise ValueError(f"Wealthfolio activity CSV row '{activity_id}' has invalid {field}")

    if native_export:
        amount = _native_amount(
            row, activity_id, normalized_type, event_type, explicit_amount, quantity, unit_price,
            fee_amount, tax_amount, decimal_separator,
        )
    elif explicit_amount is not None:
        amount = explicit_amount
    else:
        if quantity is not None and unit_price is not None:
            magnitude = abs(quantity * unit_price)
        elif quantity is not None and event_type in {"transfer_in", "transfer_out", "dividend", "interest"}:
            magnitude = abs(quantity)
        else:
            raise ValueError(f"Wealthfolio activity CSV row '{activity_id}' has no resolvable amount")
        amount = -magnitude if event_type in _NEGATIVE_CASHFLOW else magnitude

    activity: dict[str, Any] = {
        "id": f"wealthfolio-csv-{activity_id}",
        "event_type": event_type,
        "effective_at": effective_at,
        "status": status,
        "money": {"amount": amount, "currency": currency},
        "source_ref": row.get("account_id") or f"{PROVIDER}#{activity_id}",
        "metadata": {
            "raw_activity_type": normalized_type,
        },
    }
    if native_export:
        activity["metadata"]["raw_activity_status"] = raw_status
        activity["metadata"]["wealthfolio_reported_amount"] = explicit_amount
    if event_type in {"dividend", "interest", "income"}:
        activity["metadata"]["rikdom_income"] = {
            "version": 1, "amount_basis": "net" if explicit_amount is not None else "unknown",
        }
    if tax_amount is not None and (
        event_type in {"dividend", "interest", "income"}
        or (native_export and event_type in {"buy", "sell", "transfer_in", "transfer_out"})
    ):
        activity["withholding_tax"] = {"amount": tax_amount, "currency": currency}
    if event_type == "other" and normalized_type:
        activity["subtype"] = f"wealthfolio:{normalized_type}"

    if quantity is not None:
        activity["quantity"] = abs(quantity)

    if fee_amount is not None:
        activity["fees"] = {"amount": fee_amount, "currency": currency}

    instrument: dict[str, Any] = {}
    symbol = row.get("symbol")
    if symbol:
        instrument["ticker"] = symbol
    isin = row.get("isin")
    if isin:
        instrument["isin"] = isin
    name = row.get("name")
    if name:
        instrument["name"] = name
    if instrument:
        activity["instrument"] = instrument

    comment = row.get("comment")
    if comment:
        activity["metadata"]["comment"] = comment

    return activity


def parse_activity_csv(path: Path) -> dict[str, Any]:
    rows, decimal_separator, native_export = _read_rows(path)
    if not rows:
        raise ValueError("Wealthfolio activity CSV did not contain any data rows")

    activities: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in rows:
        activity = _normalize_row(row, decimal_separator=decimal_separator, native_export=native_export)
        aid = activity["id"]
        if aid in seen:
            continue
        seen.add(aid)
        activities.append(activity)

    return {
        "provider": PROVIDER,
        "generated_at": _now_iso(),
        "activities": activities,
    }


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: importer.py <wealthfolio-activities.csv>", file=sys.stderr)
        return 1
    payload = parse_activity_csv(Path(sys.argv[1]))
    print(json.dumps(payload, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
