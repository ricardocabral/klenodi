#!/usr/bin/env python3
from __future__ import annotations

import csv
import hashlib
import json
import math
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from functools import partial
from pathlib import Path
from typing import Any, TextIO

from klenodi.import_normalization import (
    normalize_currency,
    normalize_datetime as _normalize_datetime,
    parse_decimal as _parse_decimal,
    with_import_diagnostics,
)

# This export dialect uses ISO dates and UTC for dates without a zone.
normalize_datetime = partial(_normalize_datetime, naive_timezone=timezone.utc)


def _assign_canonical_key(holding: dict) -> None:
    """Identify instruments in this provider's US statement dialect."""
    metadata = holding.setdefault("metadata", {})
    if "canonical_key" in metadata:
        return
    kind = holding.get("asset_type_id")
    if kind == "cash_equivalent" and holding.get("identifiers", {}).get("ticker", "").upper() == "CASH":
        currency = holding.get("market_value", {}).get("currency", "").lower()
        if re.fullmatch(r"[a-z]{3}", currency):
            metadata["canonical_key"] = f"cash:{currency}"
    elif kind in {"stock", "etf", "fund"}:
        ticker = str(holding.get("identifiers", {}).get("ticker") or "").strip().lower()
        if ticker and ticker not in {"cash", "unknown"} and holding.get("jurisdiction", {}).get("country") == "US":
            metadata["canonical_key"] = f"us:{kind}:{ticker}"



def parse_decimal(value: Any) -> float | None:
    # These broker CSV exports use dot decimals, comma groups and dollar labels.
    if isinstance(value, str):
        value = value.strip().removeprefix("$").strip()
    return _parse_decimal(value, decimal_separator=".", grouping_separator=",")


PROVIDER = "fidelity"
_DEFAULT_CURRENCY = "USD"


def _now_iso() -> str:
    return (
        datetime.now(tz=timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _slug(value: str) -> str:
    lowered = value.strip().lower()
    lowered = re.sub(r"[^a-z0-9]+", "-", lowered)
    lowered = re.sub(r"-{2,}", "-", lowered).strip("-")
    return lowered or "unknown"


def _norm_header(value: str) -> str:
    normalized = value.strip().lower()
    normalized = re.sub(r"[^a-z0-9]+", "_", normalized)
    normalized = re.sub(r"_{2,}", "_", normalized).strip("_")
    return normalized


def _read_normalized_rows(stream: TextIO) -> list[dict[str, str]]:
    reader = csv.DictReader(stream)
    rows: list[dict[str, str]] = []
    for raw in reader:
        normalized_row = {
            _norm_header(key): (value or "").strip()
            for key, value in raw.items()
            if key is not None
        }
        if any(normalized_row.values()):
            rows.append(normalized_row)
    return rows


def _required(row: dict[str, str], field: str, *, context: str) -> str:
    value = row.get(field, "").strip()
    if not value:
        raise ValueError(f"Fidelity {context} row missing required field '{field}'")
    return value


def _stable_digest(payload: dict[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode(
            "utf-8"
        )
    ).hexdigest()[:16]


def _normalize_fidelity_date(value: str) -> str | None:
    raw = value.strip()
    if not raw:
        return None
    for fmt in ("%m/%d/%Y", "%m-%d-%Y", "%Y%m%d"):
        try:
            dt = datetime.strptime(raw, fmt)
            return dt.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")
        except ValueError:
            continue
    return normalize_datetime(raw)


def _has_word(value: str, word: str) -> bool:
    return re.search(rf"\b{re.escape(word)}\b", value) is not None


def _has_any_word(value: str, words: tuple[str, ...]) -> bool:
    return any(_has_word(value, word) for word in words)


def _has_any_phrase(value: str, phrases: tuple[str, ...]) -> bool:
    return any(re.search(rf"\b{re.escape(phrase)}\b", value) for phrase in phrases)


def _activity_type(action: str, *, legacy_identity: bool = False) -> tuple[str, str | None]:
    lowered = action.lower()
    # The original classifier remains available only to preserve stored IDs.
    if not legacy_identity:
        if re.search(r"\bwithholding\b|\btax(?:es)?\s+(?:withheld|refund)\b", lowered) or lowered.strip() in {"tax", "taxes"}:
            return "tax_withheld", None
        if re.fullmatch(r"income(?:\s+adjustment)?", lowered.strip()):
            return "income", None
    if _has_any_phrase(lowered, ("you bought",)) or _has_any_word(
        lowered, ("buy", "purchase", "reinvestment", "reinvest")
    ):
        return "buy", None
    if _has_any_phrase(lowered, ("you sold",)) or _has_any_word(
        lowered, ("sell", "redemption")
    ):
        return "sell", None
    if _has_word(lowered, "dividend"):
        return "dividend", None
    if _has_word(lowered, "interest"):
        return "interest", None
    if _has_any_word(lowered, ("fee", "commission", "advisor")):
        return "fee", None
    if _has_any_phrase(lowered, ("transfer in",)) or _has_any_word(
        lowered, ("deposit", "contribution")
    ):
        return "transfer_in", None
    if _has_any_phrase(lowered, ("transfer out",)) or _has_any_word(
        lowered, ("withdraw", "withdrawal", "distribution")
    ):
        return "transfer_out", None
    return "other", f"fidelity:{_slug(action)}"


def _normalize_amount_sign(event_type: str, amount: float) -> float:
    if event_type in {"buy", "fee", "transfer_out"}:
        return -abs(amount)
    if event_type in {"sell", "transfer_in"}:
        return abs(amount)
    return amount


def _derive_base_currency(detected_currencies: list[str]) -> str:
    unique = list(dict.fromkeys(detected_currencies))
    if not unique:
        return _DEFAULT_CURRENCY
    if len(unique) == 1:
        return unique[0]
    if _DEFAULT_CURRENCY in unique:
        return _DEFAULT_CURRENCY
    return unique[0]


def _asset_type_for_security(security_type: str, symbol: str) -> str:
    lower_type = security_type.lower()
    upper_symbol = symbol.upper()
    if upper_symbol in {"CASH", "SPAXX", "FDRXX", "FCASH"}:
        return "cash_equivalent"
    if any(token in lower_type for token in ("cash", "core", "money market")):
        return "cash_equivalent"
    if any(token in lower_type for token in ("etf", "fund", "mutual")):
        return "fund"
    if any(token in lower_type for token in ("bond", "fixed income", "cd")):
        return "debt_instrument"
    if any(token in lower_type for token in ("stock", "equity")):
        return "stock"
    return "other"


def _parse_position(row: dict[str, str]) -> dict[str, Any]:
    account_number = _required(row, "account_number", context="position")
    symbol = _required(row, "symbol", context="position").upper()
    label = _required(row, "description", context="position")

    quantity = parse_decimal(_required(row, "quantity", context="position"))
    if quantity is None:
        raise ValueError("Fidelity position row has invalid quantity")

    market_value = parse_decimal(_required(row, "market_value", context="position"))
    if market_value is None:
        raise ValueError("Fidelity position row has invalid market_value")

    security_type = row.get("security_type", "")
    currency = normalize_currency(row.get("currency")) or _DEFAULT_CURRENCY
    identifiers: dict[str, str] = {
        "ticker": symbol,
        "provider_account_id": account_number,
    }
    if row.get("cusip", "").strip():
        identifiers["cusip"] = row["cusip"].strip()

    holding: dict[str, Any] = {
        "id": f"fidelity:{_slug(account_number)}:pos:{_slug(symbol)}",
        "asset_type_id": _asset_type_for_security(security_type, symbol),
        "label": label,
        "quantity": quantity,
        "market_value": {"amount": market_value, "currency": currency},
        "identifiers": identifiers,
        "jurisdiction": {"country": "US"},
    }
    if security_type:
        holding["metadata"] = {"security_type": security_type}
    return holding


def _parse_cash(row: dict[str, str]) -> dict[str, Any]:
    account_number = _required(row, "account_number", context="cash")
    cash_balance = parse_decimal(_required(row, "cash_balance", context="cash"))
    if cash_balance is None:
        raise ValueError("Fidelity cash row has invalid cash_balance")

    currency = normalize_currency(row.get("currency")) or _DEFAULT_CURRENCY
    return {
        "id": f"fidelity:{_slug(account_number)}:cash:{currency.lower()}",
        "asset_type_id": "cash_equivalent",
        "label": f"Cash balance ({currency})",
        "market_value": {"amount": cash_balance, "currency": currency},
        "identifiers": {"provider_account_id": account_number, "ticker": "CASH"},
        "jurisdiction": {"country": "US"},
    }


def _parse_transaction(
    row: dict[str, str], *, account_currency: str | None = None
) -> dict[str, Any]:
    account_number = _required(row, "account_number", context="transaction")
    action = _required(row, "action", context="transaction")
    raw_amount = _required(row, "amount", context="transaction")

    amount = parse_decimal(raw_amount)
    if amount is None:
        raise ValueError("Fidelity transaction row has invalid amount")

    legacy_type, _ = _activity_type(action, legacy_identity=True)
    identity_amount = (
        abs(amount) if legacy_type in {"dividend", "interest"}
        else _normalize_amount_sign(legacy_type, amount)
    )
    event_type, subtype = _activity_type(action)
    amount = _normalize_amount_sign(event_type, amount)

    raw_date = _required(row, "date", context="transaction")
    effective_at = _normalize_fidelity_date(raw_date)
    if not effective_at:
        raise ValueError(f"Fidelity transaction row has invalid date '{raw_date}'")

    if row.get("currency", "").strip() and normalize_currency(row["currency"]) is None:
        raise ValueError("Fidelity transaction row has invalid currency")
    currency = (
        normalize_currency(row.get("currency")) or account_currency or _DEFAULT_CURRENCY
    )
    symbol = row.get("symbol", "").upper()

    raw_quantity = row.get("quantity", "").strip()
    quantity = parse_decimal(raw_quantity)
    if raw_quantity and quantity is None:
        raise ValueError("Fidelity transaction row has invalid quantity")
    if event_type in {"buy", "sell"} and (quantity is None or quantity == 0):
        raise ValueError(
            "Fidelity transaction row missing required quantity for buy/sell"
        )

    raw_fees = row.get("fees", "").strip()
    fees = parse_decimal(raw_fees)
    if raw_fees and fees is None:
        raise ValueError("Fidelity transaction row has invalid fees")

    reference_id = row.get("reference_id", "").strip()
    fingerprint = {
        "account_number": account_number,
        "date": effective_at,
        "action": action,
        "symbol": symbol,
        "amount": identity_amount,
        "quantity": quantity,
        "fees": fees,
        "reference_id": reference_id,
        "description": row.get("description", ""),
    }
    digest = _stable_digest(fingerprint)
    tx_ref = reference_id or digest

    activity: dict[str, Any] = {
        "id": f"fidelity-txn-{_slug(account_number)}-{tx_ref}",
        "event_type": event_type,
        "status": "posted",
        "effective_at": effective_at,
        "money": {"amount": amount, "currency": currency},
        "idempotency_key": f"fidelity:{_slug(account_number)}:{digest}",
        "source_ref": f"fidelity:{account_number}#txn:{tx_ref}",
        "metadata": {"action": action, "description": row.get("description", "")},
    }
    activity["metadata"]["rikdom_source_identity"] = {
        "version": 1, "scope": f"{PROVIDER}:account:{account_number}",
        "signature": digest, "occurrence": 0,
        "kind": "source" if reference_id else "anonymous",
    }
    if event_type in {"dividend", "interest", "income"}:
        activity["metadata"]["rikdom_income"] = {"version": 1, "amount_basis": "unknown"}

    if subtype:
        activity["subtype"] = subtype
    if symbol and symbol not in {"CASH", "USD"}:
        activity["instrument"] = {"ticker": symbol, "country": "US"}
    if quantity is not None and quantity != 0:
        activity["quantity"] = abs(quantity)
    if fees is not None and (fees != 0 or event_type in {"dividend", "interest", "income"}):
        activity["fees"] = {
            "amount": fees if event_type in {"dividend", "interest", "income"} else abs(fees),
            "currency": currency,
        }

    return activity


def _parse_normalized_statement(path: Path, rows: list[dict[str, str]]) -> dict[str, Any]:
    if not rows:
        raise ValueError("Fidelity CSV contains no rows")

    holdings: list[dict[str, Any]] = []
    activities: list[dict[str, Any]] = []
    accounts: dict[str, dict[str, Any]] = {}
    generated_candidates: list[str] = []
    detected_currencies: list[str] = []
    seen_holding_ids: set[str] = set()
    seen_activities: dict[str, dict[str, Any]] = {}
    seen_transaction_rows: dict[str, dict[str, str]] = {}

    for row in rows:
        record_type = row.get("record_type", "").strip().lower()
        account_number = row.get("account_number", "").strip()
        account_name = row.get("account_name", "").strip()
        account_type = row.get("account_type", "").strip()
        row_currency = normalize_currency(row.get("currency"))
        if row_currency:
            detected_currencies.append(row_currency)
        currency = row_currency or _DEFAULT_CURRENCY

        if account_number:
            info = accounts.setdefault(
                account_number, {"account_number": account_number, "currency": currency}
            )
            if row_currency:
                info["currency"] = row_currency
            if account_name:
                info["account_name"] = account_name
            if account_type:
                info["account_type"] = account_type

        statement_date = _normalize_fidelity_date(row.get("statement_date", ""))
        if statement_date:
            generated_candidates.append(statement_date)

        if record_type == "account":
            continue
        if record_type == "position":
            holding = _parse_position(row)
            if holding["id"] not in seen_holding_ids:
                holdings.append(holding)
                seen_holding_ids.add(holding["id"])
            continue
        if record_type == "cash":
            holding = _parse_cash(row)
            if holding["id"] not in seen_holding_ids:
                holdings.append(holding)
                seen_holding_ids.add(holding["id"])
            continue
        if record_type == "transaction":
            activity = _parse_transaction(
                row,
                account_currency=accounts.get(account_number, {}).get("currency"),
            )
            previous = seen_transaction_rows.get(activity["idempotency_key"])
            if previous is not None:
                if previous != row:
                    raise ValueError("Fidelity transactions have conflicting content for identity " + activity["id"])
                continue
            seen_transaction_rows[activity["idempotency_key"]] = row
            if activity["id"] in seen_activities:
                digest = activity["idempotency_key"].rsplit(":", 1)[-1]
                activity["metadata"]["duplicate_reference_id"] = activity["source_ref"].rsplit("#txn:", 1)[-1]
                activity["id"] = f"fidelity-txn-{_slug(account_number)}-{digest}"
                activity["source_ref"] = f"fidelity:{account_number}#txn:{digest}"
            activities.append(activity)
            seen_activities[activity["id"]] = activity
            continue
        raise ValueError(
            "Fidelity row has unknown record_type; expected one of account, position, cash, transaction"
        )

    if not holdings and not activities:
        raise ValueError("Fidelity CSV did not produce holdings or activities")

    document = hashlib.sha256(json.dumps(sorted(
        json.dumps(a, sort_keys=True, ensure_ascii=False) for a in activities
    ), ensure_ascii=False).encode("utf-8")).hexdigest()
    for activity in activities:
        activity["metadata"]["rikdom_source_identity"]["document_fingerprint"] = document

    metadata: dict[str, Any] = {
        "source_file": path.name,
        "input_format": "csv",
        "accounts": sorted(accounts.values(), key=lambda item: item["account_number"]),
    }
    generated_at = max(generated_candidates) if generated_candidates else _now_iso()
    for holding in holdings:
        _assign_canonical_key(holding)
    return {
        "provider": PROVIDER,
        "generated_at": generated_at,
        "base_currency": _derive_base_currency(detected_currencies),
        "metadata": metadata,
        **({"holdings": holdings} if holdings else {}),
        **({"activities": activities} if activities else {}),
    }


_HISTORY_REQUIRED = {"run_date", "action", "symbol", "description", "quantity", "amount"}
_HISTORY_ALIASES = {
    "security_description": "description",
    "security_type": "type",
}
_HISTORY_FOOTERS = (
    "the data and information",
    "data and information shown",
    "brokerage services are provided",
    "date downloaded",
)
_HISTORY_ACTIONS = {
    "buy": ("you bought", "reinvestment"),
    "sell": ("you sold",),
    "dividend": ("dividend received",),
    "interest": ("interest earned",),
    "fee": ("annual fee", "advisory fee", "advisor fee", "fee charged"),
    "transfer_in": ("electronic funds transfer received", "direct deposit"),
    "transfer_out": ("electronic funds transfer paid", "direct debit"),
    "tax_withheld": (
        "non-resident tax", "adj non-resident tax", "foreign tax paid",
        "foreign tax withheld", "tax withheld", "tax refund",
    ),
}
_UNVERIFIED_HISTORY_ACCOUNT = "fidelity:history:unverified-account"
_OPTION_CONTRACT = re.compile(r"-?[A-Z0-9]{1,6} *[0-9]{6}[CP][0-9.]+")
_TRADE_TYPES = {"buy", "sell"}
_INCOME_TYPES = {"dividend", "interest"}


@dataclass(frozen=True)
class _HistoryRecord:
    day: str
    signature: str
    evidence: str
    payload: dict[str, Any]
    supported: bool


def _history_digest(data: Any) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode("utf-8")).hexdigest()


def _history_day(value: str, field: str, line: int) -> str:
    try:
        return datetime.strptime(value, "%m/%d/%Y").date().isoformat()
    except ValueError:
        raise ValueError(f"Fidelity History CSV has invalid {field} at line {line}") from None


def _history_number(
    row: dict[str, str], field: str, line: int, *, required: bool = False
) -> float | None:
    raw = row.get(field, "")
    if not raw and not required:
        return None
    if raw.startswith("(") and raw.endswith(")"):
        inner = raw[1:-1].strip().removeprefix("$").strip()
        raw = "" if inner.startswith(("+", "-")) else "-" + inner
    raw = raw.replace("-$", "-", 1) if raw.startswith("-$") else raw
    value = parse_decimal(raw)
    if value is None:
        raise ValueError(f"Fidelity History CSV has invalid {field} at line {line}")
    return value


def _history_unsupported(
    row: dict[str, str], line: int, scope: str, day: str, reason: str
) -> _HistoryRecord:
    evidence = _history_digest([scope, row])
    return _HistoryRecord(
        day, evidence, evidence,
        payload={
            "scope": scope,
            "source_ref": f"fidelity:history#line:{line}",
            "source_event": row["action"],
            "reason": reason,
            "affects_quantity": bool(row["symbol"] or parse_decimal(row["quantity"])),
            "affects_cash": True,
        },
        supported=False,
    )


def _history_record(row: dict[str, str], line: int, scope: str) -> _HistoryRecord:
    day = _history_day(row["run_date"], "Run Date", line)
    action = " ".join(row["action"].lower().split())
    if not action:
        raise ValueError(f"Fidelity History CSV has missing Action at line {line}")
    event_type = next(
        (kind for kind, prefixes in _HISTORY_ACTIONS.items()
         if any(action == prefix or action.startswith(prefix + " ") for prefix in prefixes)),
        None,
    )
    if event_type is None:
        return _history_unsupported(
            row, line, scope, day, "source_event_has_no_supported_taxonomy_mapping"
        )

    ticker = row["symbol"].upper()
    if (
        _OPTION_CONTRACT.fullmatch(ticker)
        or "opening transaction" in action
        or "closing transaction" in action
        or row.get("type", "").lower() in {"option", "options"}
    ):
        return _history_unsupported(row, line, scope, day, "option_contract_requires_review")
    if action.startswith(("you sold short", "you bought short cover", "you bought to cover")):
        return _history_unsupported(row, line, scope, day, "short_position_requires_review")
    if ticker in {"USD", "CASH"}:
        ticker = ""
    if (ticker and not re.fullmatch(r"[A-Z][A-Z0-9./-]{0,19}", ticker)) or (
        not ticker and event_type in {"buy", "sell", "dividend"}
    ):
        return _history_unsupported(
            row, line, scope, day, "missing_or_unsupported_instrument"
        )

    currency = row.get("currency", "").upper()
    exchange_currency = row.get("exchange_currency", "").upper()
    exchange_quantity = _history_number(row, "exchange_quantity", line)
    exchange_rate = _history_number(row, "exchange_rate", line)
    if (
        currency not in ("", "USD")
        or exchange_currency not in ("", "USD")
        or exchange_quantity not in (None, 0)
        or exchange_rate not in (None, 0, 1)
    ):
        return _history_unsupported(row, line, scope, day, "currency_or_exchange_requires_review")
    if _history_number(row, "accrued_interest", line):
        return _history_unsupported(row, line, scope, day, "accrued_interest_requires_review")

    amount = _history_number(row, "amount", line, required=True)
    quantity = _history_number(row, "quantity", line)
    trade = event_type in _TRADE_TYPES
    if trade and not quantity:
        return _history_unsupported(row, line, scope, day, "missing_trade_quantity")
    if not trade and quantity:
        return _history_unsupported(row, line, scope, day, "unexpected_quantity_for_cash_event")
    if (
        (event_type in {"buy", "fee", "transfer_out"} and amount >= 0)
        or (event_type in {"sell", "transfer_in"} and amount <= 0)
    ):
        return _history_unsupported(row, line, scope, day, "amount_sign_requires_review")

    metadata: dict[str, Any] = {
        "action": row["action"],
        "description": row["description"],
        "date_basis": "source_run_date",
        "date_precision": "day",
    }
    if row.get("settlement_date"):
        metadata["reported_settlement_date"] = _history_day(
            row["settlement_date"], "Settlement Date", line
        )
    if row.get("price"):
        metadata["reported_unit_price"] = _history_number(row, "price", line)
    charges = []
    for field in ("commission", "fees"):
        if (charge := _history_number(row, field, line)) is not None:
            metadata[f"reported_{field}"] = charge
            charges.append(Decimal(str(charge)))
    fee_total = sum(charges, Decimal(0))
    if not math.isfinite(float(fee_total)):
        raise ValueError(f"Fidelity History CSV fees overflow at line {line}")
    if trade:
        if any(charge < 0 for charge in charges):
            return _history_unsupported(row, line, scope, day, "trade_charge_sign_requires_review")
        # History Amount is signed settlement cash. Klenodi applies canonical
        # fees separately, so recover the signed principal for the trade.
        metadata["reported_cash_amount"] = amount
        amount = float(Decimal(str(amount)) + fee_total)
        if not math.isfinite(amount) or (event_type == "buy" and amount >= 0):
            return _history_unsupported(row, line, scope, day, "trade_principal_requires_review")
    elif event_type not in _INCOME_TYPES and any(charges):
        return _history_unsupported(row, line, scope, day, "cash_event_charges_require_review")

    activity: dict[str, Any] = {
        "status": "posted",
        "event_type": event_type,
        "effective_at": f"{day}T00:00:00Z",
        "money": {"amount": amount, "currency": "USD"},
        "metadata": metadata,
    }
    if ticker:
        activity["instrument"] = {"ticker": ticker, "country": "US"}
    if trade:
        activity["quantity"] = abs(quantity)
    if event_type in _INCOME_TYPES:
        metadata["rikdom_income"] = {"version": 1, "amount_basis": "unknown"}
    if charges:
        activity["fees"] = {"amount": float(fee_total), "currency": "USD"}

    # Same-day occurrences distinguish identical payments. Excluding amounts
    # and quantities from the signature lets preflight catch changed evidence.
    signature = _history_digest([scope, day, event_type, ticker])
    return _HistoryRecord(day, signature, _history_digest(activity), activity, supported=True)


def _history_column(value: str) -> str:
    column = _norm_header(value.strip().removesuffix("($)"))
    return _HISTORY_ALIASES.get(column, column)


def _read_history_rows(
    reader: Any, columns: list[str]
) -> tuple[dict[str, list[_HistoryRecord]], set[str]]:
    records: dict[str, list[_HistoryRecord]] = defaultdict(list)
    account_numbers: set[str] = set()
    account_labels_without_number: set[str] = set()
    saw_footer = False
    for values in reader:
        line = reader.line_num
        parts = [part.strip() for part in values]
        nonempty = [part for part in parts if part]
        if not nonempty:
            continue
        if len(nonempty) == 1 and nonempty[0].lower().startswith(_HISTORY_FOOTERS):
            saw_footer = True
            continue
        if saw_footer or len(parts) != len(columns):
            raise ValueError(f"Malformed Fidelity History CSV at line {line}")
        row = dict(zip(columns, parts, strict=True))
        scope = _UNVERIFIED_HISTORY_ACCOUNT
        if "account_number" in row:
            account_number = row["account_number"].upper()
            if not re.fullmatch(r"[A-Z0-9][A-Z0-9-]*", account_number):
                raise ValueError(f"Fidelity History CSV has invalid Account Number at line {line}")
            account_numbers.add(account_number)
            scope = f"fidelity:history:account:{account_number}"
        elif row.get("account"):
            account_labels_without_number.add(row["account"])
            if len(account_labels_without_number) > 1:
                raise ValueError("Fidelity History CSV has multiple accounts without Account Number")
        records[scope].append(_history_record(row, line, scope))

    if not records:
        raise ValueError("Fidelity History CSV contains no activity rows")

    return records, account_numbers


def _parse_history_statement(
    path: Path, reader: Any, columns: list[str]
) -> dict[str, Any]:
    columns = [_history_column(column) for column in columns]
    if len(set(columns)) != len(columns) or not _HISTORY_REQUIRED.issubset(columns):
        raise ValueError("Fidelity History CSV has missing or duplicate columns")

    records, account_numbers = _read_history_rows(reader, columns)
    activities, unsupported, history = [], [], []
    documents = {}
    for scope, rows in sorted(records.items()):
        # Preserve multiplicity but ignore row order, filename, and account label.
        document = _history_digest(sorted(record.evidence for record in rows))
        documents[scope] = document
        occurrences: Counter[str] = Counter()
        event_types: set[str] = set()
        partial = False
        for record in sorted(rows, key=lambda item: (item.day, item.signature, item.evidence)):
            if not record.supported:
                partial = True
                unsupported.append(record.payload)
                continue
            activity = record.payload
            occurrence = occurrences[record.signature]
            occurrences[record.signature] += 1
            source_ref = f"fidelity:history:{record.signature[:24]}:{occurrence}"
            activity.update(id=source_ref, idempotency_key=source_ref, source_ref=source_ref)
            activity["metadata"]["rikdom_source_identity"] = {
                "version": 1,
                "scope": scope,
                "signature": record.signature,
                "document_fingerprint": document,
                "occurrence": occurrence,
                "kind": "anonymous",
            }
            if scope != _UNVERIFIED_HISTORY_ACCOUNT:
                ticker = activity.get("instrument", {}).get("ticker", "")
                activity["metadata"]["rikdom_source_identity"]["unscoped_signature"] = _history_digest(
                    [_UNVERIFIED_HISTORY_ACCOUNT, record.day, activity["event_type"], ticker]
                )
            event_types.add(activity["event_type"])
            activities.append(activity)

        reasons = ["source_does_not_declare_complete_history"]
        if scope == _UNVERIFIED_HISTORY_ACCOUNT:
            reasons.append("account_id_not_reported")
        if partial:
            reasons.append("unsupported_source_events")
        history.append({
            "scope": scope,
            "status": "partial" if partial else "unknown",
            "event_types": sorted(event_types),
            "reasons": reasons,
        })

    generated_day = max(record.day for rows in records.values() for record in rows)
    payload = with_import_diagnostics(
        {
            "provider": PROVIDER,
            "generated_at": f"{generated_day}T00:00:00Z",
            "base_currency": _DEFAULT_CURRENCY,
            "metadata": {
                "input_format": "csv",
                "csv_layout": "activity_and_orders_history",
                "source_file": path.name,
                "accounts": [
                    {"account_number": number, "currency": _DEFAULT_CURRENCY}
                    for number in sorted(account_numbers)
                ],
            },
            "activities": activities,
        },
        history_coverage=history,
        unsupported_events=unsupported,
    )
    payload["metadata"]["rikdom_import_diagnostics"]["document_fingerprint"] = (
        _history_digest(documents)
    )
    return payload


def parse_statement(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise ValueError(f"input file does not exist: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        try:
            columns = next((row for row in reader if any(part.strip() for part in row)), [])
            if not columns:
                raise ValueError("Fidelity CSV is missing header row")
            header = {_norm_header(part) for part in columns}
            if "run_date" in header and "record_type" not in header:
                return _parse_history_statement(path, reader, columns)
            if "record_type" not in header:
                raise ValueError("Expected a Fidelity Activity & Orders History or normalized record_type CSV")
        except (csv.Error, UnicodeError) as error:
            raise ValueError(f"Malformed Fidelity CSV near line {max(reader.line_num, 1)}") from error
        stream.seek(0)
        return _parse_normalized_statement(path, _read_normalized_rows(stream))


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: importer.py <fidelity-statement.csv>", file=sys.stderr)
        return 1
    payload = parse_statement(Path(sys.argv[1]))
    print(json.dumps(payload, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
