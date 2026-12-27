from __future__ import annotations

import csv
import hashlib
import json
import math
import re
from collections import Counter
from datetime import date
from decimal import Decimal, DecimalException
from pathlib import Path
from typing import Any

from klenodi.import_normalization import (
    normalize_currency,
    parse_decimal,
    with_import_diagnostics,
)
from klenodi.plugin_engine.hookspecs import hookimpl

_PROVIDER = "sharesight-trades-csv"
_SCOPE = "sharesight-trades-csv:unverified-portfolio"
_COLUMNS = {
    "market": "market",
    "market code": "market",
    "code": "code",
    "type": "side",
    "date": "date",
    "quantity": "quantity",
    "qty": "quantity",
    "price *": "price",
    "price": "price",
    "brokerage *": "brokerage",
    "brokerage": "brokerage",
    "currency": "currency",
    "instrument currency": "currency",
    "brokerage currency": "brokerage_currency",
    "exchange rate": "exchange_rate",
    "exch. rate": "exchange_rate",
    "value": "value",
    "comments": "comments",
}
_REQUIRED = {
    "market",
    "code",
    "side",
    "date",
    "quantity",
    "price",
    "brokerage",
    "currency",
    "exchange_rate",
    "value",
}
_MARKET_CURRENCY_NOTE = "* prices and brokerage are specified in market currency."
_MARKET_OR_CODE = re.compile(r"[A-Z0-9][A-Z0-9./:_-]{0,39}")
_OPTION_CODE = re.compile(r"[A-Z0-9]{1,6}[0-9]{6}[CP][0-9]{8}")


def _serialize(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _table(path: Path) -> tuple[list[tuple[int, dict[str, str]]], bool]:
    rows: list[tuple[int, dict[str, str]]] = []
    columns: list[str | None] | None = None
    legacy_market_currency = False
    ended = False
    try:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.reader(stream, strict=True)
            for raw in reader:
                line = reader.line_num
                values = [cell.strip() for cell in raw]
                if not any(values):
                    continue
                first = values[0].casefold()
                single_cell = not any(values[1:])
                if columns is None:
                    if single_cell and "all trades report" in first:
                        continue
                    columns = [_COLUMNS.get(value.casefold()) for value in values]
                    known = [key for key in columns if key is not None]
                    if not _REQUIRED <= set(known) or len(known) != len(set(known)):
                        raise ValueError(
                            "Expected the Sharesight All Trades Report CSV header "
                            "with an explicit instrument Currency column"
                        )
                    continue
                if single_cell and first == _MARKET_CURRENCY_NOTE:
                    legacy_market_currency = True
                    ended = True
                    continue
                if ended or len(values) != len(columns):
                    raise ValueError(
                        f"Malformed Sharesight All Trades CSV at line {line}"
                    )
                rows.append(
                    (
                        line,
                        {
                            key: value
                            for key, value in zip(columns, values, strict=True)
                            if key
                        },
                    )
                )
    except (csv.Error, UnicodeError) as error:
        raise ValueError("Expected a UTF-8 Sharesight All Trades Report CSV") from error
    if not rows:
        raise ValueError("Sharesight All Trades Report CSV contains no trade rows")
    return rows, legacy_market_currency


def _day(value: str, line: int) -> str:
    try:
        if date.fromisoformat(value).isoformat() == value:
            return value
    except ValueError:
        pass
    raise ValueError(f"Format the Sharesight Date as YYYY-MM-DD at line {line}")


def _number(value: str, field: str, line: int) -> Decimal:
    number = parse_decimal(value, decimal_separator=".", grouping_separator=",")
    if number is None:
        raise ValueError(f"Invalid Sharesight {field} at line {line}")
    exact = Decimal(value.replace(",", ""))
    if exact and number == 0:
        raise ValueError(f"Invalid Sharesight {field} at line {line}")
    return exact


def _currency(value: str, field: str, line: int) -> str:
    currency = normalize_currency(value)
    if currency is None or not value.isascii():
        raise ValueError(
            f"Expected an explicit three-letter Sharesight {field} at line {line}"
        )
    return currency


def _unsupported_reason(row: dict[str, str]) -> str | None:
    if row["side"].casefold() not in {"buy", "sell"}:
        return "The reported trade type needs separate source evidence"
    market, code = row["market"].upper(), row["code"].upper()
    if market == "FX":
        return "Sharesight currency-account rows need both FX legs"
    if "stock activity" in row.get("comments", "").casefold():
        return "The reported stock activity needs grant or award evidence"
    if (
        not _MARKET_OR_CODE.fullmatch(market)
        or not _MARKET_OR_CODE.fullmatch(code)
        or _OPTION_CODE.fullmatch(code)
    ):
        return "The reported market or instrument needs review"
    return None


def _trade(
    row: dict[str, str], day: str, line: int, market_currency_fees: bool
) -> dict[str, Any]:
    side = row["side"].casefold()
    units = _number(row["quantity"], "Quantity", line)
    price = _number(row["price"], "Price", line)
    if price <= 0 or (side == "buy" and units <= 0) or (side == "sell" and units >= 0):
        raise ValueError(
            f"Review the reported Sharesight quantity or price at line {line}"
        )
    currency = _currency(row["currency"], "instrument currency", line)
    try:
        principal = float(abs(units) * price)
    except (DecimalException, OverflowError) as error:
        raise ValueError(
            f"Invalid Sharesight trade consideration at line {line}"
        ) from error
    if not math.isfinite(principal) or principal == 0:
        raise ValueError(f"Invalid Sharesight trade consideration at line {line}")

    activity = {
        "event_type": side,
        "status": "posted",
        "effective_at": f"{day}T00:00:00Z",
        "quantity": float(abs(units)),
        "money": {"amount": principal, "currency": currency},
        "instrument": {
            "reported_ticker": row["code"].upper(),
            "sharesight_market": row["market"].upper(),
        },
        "metadata": {
            "date_precision": "day",
            "date_basis": "source_trade_date",
            "reported_unit_price": float(price),
        },
    }
    if row["brokerage"]:
        amount = _number(row["brokerage"], "Brokerage", line)
        if amount < 0:
            raise ValueError(f"Review the reported Sharesight brokerage at line {line}")
        fee_currency = row.get("brokerage_currency", "")
        if (
            not fee_currency
            and market_currency_fees
            and "brokerage_currency" not in row
        ):
            fee_currency = currency
        activity["fees"] = {
            "amount": float(amount),
            "currency": _currency(fee_currency, "brokerage currency", line),
        }
    return activity


class Plugin:
    @hookimpl
    def source_input(self, ctx, input_path):
        rows, market_currency_fees = _table(Path(input_path))
        records: list[tuple[str, str, dict[str, Any]]] = []
        unsupported_records: list[tuple[str, str, dict[str, Any]]] = []
        days = []
        for line, row in rows:
            day = _day(row["date"], line)
            days.append(day)
            reason = _unsupported_reason(row)
            if reason is not None:
                source_event = row["side"]
                evidence = _serialize([row[key] for key in sorted(_REQUIRED)])
                identifiers = (row[field].upper() for field in ("market", "code"))
                market, code = (
                    value if _MARKET_OR_CODE.fullmatch(value) else "unknown"
                    for value in identifiers
                )
                unsupported_records.append(
                    (
                        evidence,
                        f"{day}:{market}:{code}",
                        {
                            "source_event": (
                                source_event
                                if re.fullmatch(r"[A-Za-z ]{1,24}", source_event)
                                else "unmapped"
                            ),
                            "reason": reason,
                            "scope": _SCOPE,
                            "affects_quantity": True,
                            "affects_cash": True,
                        },
                    )
                )
                continue
            activity = _trade(row, day, line, market_currency_fees)
            # Without source transaction IDs, two different reports that claim
            # trades on the same day need review, even when one row changed side.
            records.append((day, _serialize(activity), activity))

        document = _digest(
            _serialize(
                {
                    "trades": sorted(evidence for _, evidence, _ in records),
                    "unsupported": sorted(
                        evidence for evidence, _, _ in unsupported_records
                    ),
                }
            )
        )
        occurrences: Counter[str] = Counter()
        activities = []
        for day, _, activity in sorted(records, key=lambda record: record[:2]):
            signature = _digest(day)
            occurrence = occurrences[signature]
            occurrences[signature] += 1
            source_ref = f"{_PROVIDER}:{signature[:24]}:{occurrence}"
            activity.update(
                id=source_ref, idempotency_key=source_ref, source_ref=source_ref
            )
            activity["metadata"]["rikdom_source_identity"] = {
                "version": 1,
                "scope": _SCOPE,
                "document_fingerprint": document,
                "signature": signature,
                "occurrence": occurrence,
                "kind": "anonymous",
            }
            activities.append(activity)

        unsupported_events = []
        for evidence, locator, event in sorted(
            unsupported_records, key=lambda record: record[0]
        ):
            signature = _digest(evidence)
            occurrence = occurrences[signature]
            occurrences[signature] += 1
            event["source_ref"] = (
                f"{_PROVIDER}:unsupported:{locator}:{signature[:24]}:{occurrence}"
            )
            unsupported_events.append(event)

        reasons = ["trade_report_does_not_establish_complete_portfolio_history"]
        if unsupported_events:
            reasons.append("unsupported_source_events")
        payload = with_import_diagnostics(
            {
                "provider": _PROVIDER,
                "generated_at": f"{max(days)}T00:00:00Z",
                "activities": activities,
            },
            history_coverage=[
                {
                    "scope": _SCOPE,
                    "status": "partial",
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
