from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from html import escape
from math import isclose, isfinite
from pathlib import Path
import re
from tempfile import NamedTemporaryFile

from klenodi.activities import check_financial_contract
from klenodi.aggregate import UNCLASSIFIED, aggregate_portfolio
from klenodi.fx import ensure_snapshot_fx_lock
from klenodi.performance_report import reject_report_collisions
from klenodi.plugin_engine.hookspecs import hookimpl
from klenodi.policy import validate_policy
from klenodi.storage import load_json, load_jsonl, save_json


PLUGIN_NAME = "allocation-drift-report"
HTML_NAME = "allocation-drift.html"
JSON_NAME = "allocation-drift.json"
DIMENSIONS = (
    "asset_class", "asset_type_id", "region", "currency", "duration", "liquidity_tier",
)
RESERVED_BUCKETS = {UNCLASSIFIED, "__unallocated__"}


def _read_object(path, label):
    try:
        payload = load_json(path)
    except (OSError, ValueError) as exc:
        raise ValueError(f"Cannot read {label} file {path}: {exc}") from exc
    if not isinstance(payload, dict):
        raise ValueError(f"{label.capitalize()} file {path} must contain a JSON object")
    return payload


def _targets_by_dimension(policy):
    try:
        errors = validate_policy(policy)
    except (TypeError, AttributeError) as exc:
        raise ValueError("Invalid policy structure; check strategic_allocation and other policy fields") from exc
    if errors:
        raise ValueError(f"Invalid policy: {errors[0]}")
    allocation = policy["strategic_allocation"]
    targets = {dimension: {} for dimension in allocation["dimensions"]}
    unsupported = targets.keys() - set(DIMENSIONS)
    if unsupported:
        raise ValueError(f"Unsupported allocation dimensions: {', '.join(sorted(unsupported))}")

    for target in allocation["targets"]:
        dimension, bucket = target["dimension"], target["bucket"]
        if dimension not in targets:
            raise ValueError(f"Target dimension {dimension!r} is missing from strategic_allocation.dimensions")
        if not bucket or bucket.strip() != bucket or bucket in RESERVED_BUCKETS:
            raise ValueError(f"Invalid allocation bucket {bucket!r} in {dimension}")
        if bucket in targets[dimension]:
            raise ValueError(f"Duplicate allocation target {dimension}/{bucket}")
        for field in ("weight_pct", "min_pct", "max_pct"):
            if field in target and not isfinite(target[field]):
                raise ValueError(f"Non-finite {field} in allocation target {dimension}/{bucket}")
        targets[dimension][bucket] = target

    tolerance = allocation.get("rounding_tolerance_pct", 0.5)
    if not isfinite(tolerance):
        raise ValueError("strategic_allocation.rounding_tolerance_pct must be finite")
    for dimension, entries in targets.items():
        if not entries:
            raise ValueError(f"No allocation targets supplied for {dimension}")
        total = sum(entry["weight_pct"] for entry in entries.values())
        if allocation.get("enforce_sum_to_100", True) and not isclose(
            total, 100, abs_tol=tolerance, rel_tol=0,
        ):
            raise ValueError(f"{dimension} targets sum to {total:g}%, expected 100% ± {tolerance:g} pp")
    return targets


def _observation_time(holding):
    value = holding.get("as_of") if isinstance(holding, dict) else None
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if parsed.tzinfo is not None:
                return parsed.astimezone(timezone.utc)
        except (ValueError, OverflowError):
            pass
    return None


def _band_status(actual, lo, hi, comparable):
    if lo is None and hi is None:
        return "no_band"
    if not comparable:
        return "unavailable"
    if lo is not None and actual < lo and not isclose(actual, lo, abs_tol=1e-10, rel_tol=0):
        return "below_band"
    if hi is not None and actual > hi and not isclose(actual, hi, abs_tol=1e-10, rel_tol=0):
        return "above_band"
    return "within_band"


def _dimension_report(dimension, targets, breakdown, total, exclusions, same_date):
    if any(not isfinite(amount) or amount < 0 for amount in breakdown.values()):
        raise ValueError(f"{dimension} has invalid exposure values; check the holding and catalog classifications")
    unclassified = breakdown.get(UNCLASSIFIED, 0)
    covered = sum(breakdown.get(bucket, 0) for bucket in targets)
    untargeted = [
        {"bucket": bucket, "value_base": value, "actual_pct": value / total * 100 if total else None}
        for bucket, value in sorted(breakdown.items())
        if bucket != UNCLASSIFIED and bucket not in targets and value != 0
    ]
    coverage = (
        "unavailable" if not total else "partial" if exclusions or unclassified else "complete"
    )
    rows = []
    for bucket, target in targets.items():
        value = breakdown.get(bucket, 0)
        actual = value / total * 100 if total else None
        lo, hi = target.get("min_pct"), target.get("max_pct")
        rows.append({
            "bucket": bucket,
            "value_base": value,
            "actual_pct": actual,
            "target_pct": target["weight_pct"],
            "drift_pp": actual - target["weight_pct"] if actual is not None else None,
            "min_pct": lo,
            "max_pct": hi,
            "band_status": _band_status(actual, lo, hi, coverage == "complete" and same_date),
        })
    return {
        "dimension": dimension,
        "coverage": coverage,
        "with_target_pct": covered / total * 100 if total else None,
        "without_target_pct": sum(row["actual_pct"] for row in untargeted) if total else None,
        "unclassified_value_base": unclassified,
        "unclassified_pct": unclassified / total * 100 if total else None,
        "targets": rows,
        "without_target": untargeted,
    }


def _build_report(portfolio, policy, fx_history):
    profile, settings = portfolio.get("profile"), portfolio.get("settings")
    portfolio_id = profile.get("portfolio_id") if isinstance(profile, dict) else None
    base_currency = settings.get("base_currency") if isinstance(settings, dict) else None
    holdings, catalog = portfolio.get("holdings"), portfolio.get("asset_type_catalog")
    if not isinstance(portfolio_id, str) or not portfolio_id.strip():
        raise ValueError("Portfolio profile.portfolio_id is required")
    if not isinstance(base_currency, str) or not re.fullmatch(r"[A-Z]{3}", base_currency):
        raise ValueError("Portfolio settings.base_currency must be a three-letter uppercase currency code")
    if not isinstance(holdings, list):
        raise ValueError("Portfolio holdings must be an array")
    if not isinstance(catalog, list) or any(not isinstance(entry, dict) for entry in catalog):
        raise ValueError("Portfolio asset_type_catalog must be an array of objects")
    targets = _targets_by_dimension(policy)
    identity = policy["identity"]
    if identity["portfolio_id"] != portfolio_id:
        raise ValueError("Policy identity.portfolio_id must match portfolio profile.portfolio_id")
    if identity["policy_base_currency"] != base_currency:
        raise ValueError("Policy identity.policy_base_currency must match portfolio settings.base_currency")

    dates = [_observation_time(holding) for holding in holdings]
    dated = sorted({value for value in dates if value is not None})
    date_groups = defaultdict(list)
    for index, observation in enumerate(dates):
        date_groups[observation.date().isoformat() if observation else None].append(index)
    undated_count = len(date_groups.get(None, []))
    dated_group_count = len(date_groups) - (None in date_groups)
    same_date = dated_group_count == 1 and undated_count == 0
    warnings = []
    if dated_group_count > 1:
        warnings.append("Saved holding observations span multiple UTC dates. Band comparisons are unavailable.")
    elif len(dated) > 1:
        warnings.append("Saved holding observations have different timestamps.")
    if undated_count:
        warnings.append(f"{undated_count} holding entries lack a usable observation timestamp.")
    if policy.get("glide_path", {}).get("nodes"):
        warnings.append("This comparison uses the static targets in strategic_allocation. Glide path overrides are outside its scope.")

    catalog_classes = {entry.get("id"): entry.get("asset_class") for entry in catalog
                       if isinstance(entry.get("id"), str)}
    breakdowns = {dimension: defaultdict(float) for dimension in DIMENSIONS}
    exposure_dimensions = {
        "region": "by_region", "currency": "by_currency", "duration": "by_duration",
        "liquidity_tier": "by_liquidity_tier",
    }
    evidence, exclusions, fx_locks = {}, {}, {}
    history_rows = load_jsonl(fx_history) if dated else []
    total = 0.0
    if len(date_groups) != 1:
        check_financial_contract(portfolio)
    for day, indices in date_groups.items():
        group = {**portfolio, "holdings": [holdings[index] for index in indices]}
        if len(date_groups) > 1:
            # A subset of holdings cannot be reconciled to the full activity ledger.
            group["activities"] = []
        fx_rates = None
        if day is not None:
            fx_lock, fx_warnings = ensure_snapshot_fx_lock(
                group, fx_history_path=fx_history, history_rows=history_rows,
                snapshot_timestamp=max(dates[index] for index in indices).isoformat(),
            )
            fx_locks[day] = fx_lock
            fx_rates = fx_lock["rates_to_base"]
            warnings.extend(fx_warnings)
        aggregate = aggregate_portfolio(group, fx_rates_to_base=fx_rates)
        warnings.extend(aggregate.warnings)
        total += aggregate.total_value_base
        for dimension, attribute in exposure_dimensions.items():
            for bucket, amount in getattr(aggregate, attribute).items():
                breakdowns[dimension][bucket] += amount

        valid_indices = []
        for index in indices:
            if isinstance(holdings[index], dict):
                valid_indices.append(index)
            else:
                exclusions[index] = {"holding_index": index, "excluded_reason": "malformed_holding"}
        for index, record in zip(valid_indices, aggregate.trust_records, strict=True):
            details = {
                **record.to_dict(), "holding_index": index,
                "as_of": dates[index].isoformat() if dates[index] else None,
            }
            amount = record.base_amount
            if amount is None:
                exclusions[index] = details
                continue
            if not isfinite(amount) or amount < 0:
                raise ValueError(f"Holding {record.holding_id!r} requires a finite, nonnegative base value")
            asset_type = record.asset_type_id
            asset_class = catalog_classes.get(asset_type)
            classified_class = (
                asset_class if isinstance(asset_class, str) and asset_class.strip() else UNCLASSIFIED
            )
            details["asset_class"] = classified_class
            evidence[index] = details
            breakdowns["asset_class"][classified_class] += amount
            breakdowns["asset_type_id"][
                asset_type if asset_type and asset_type in catalog_classes else UNCLASSIFIED
            ] += amount

    if not isfinite(total):
        raise ValueError("Portfolio valued holdings total must be finite")
    if exclusions:
        warnings.append(f"{len(exclusions)} holding entries were excluded from the valued total.")
    if not total:
        warnings.append("Allocation percentages require a positive valued holdings total.")
    return {
        "report_version": "1.0",
        "portfolio_id": portfolio_id,
        "policy_id": identity.get("policy_id"),
        "policy_schema_version": policy["schema_version"],
        "base_currency": base_currency,
        "valued_holdings_total_base": total,
        "valued_holdings_count": len(holdings) - len(exclusions),
        "holdings_count": len(holdings),
        "excluded_holdings": [exclusions[index] for index in sorted(exclusions)],
        "holding_valuations": [evidence[index] for index in sorted(evidence)],
        "observation_window": {
            "earliest": dated[0].isoformat() if dated else None,
            "latest": dated[-1].isoformat() if dated else None,
            "undated_holdings_count": undated_count,
            "same_utc_date": same_date,
        },
        "fx_lock": next(iter(fx_locks.values())) if len(fx_locks) == 1 else None,
        "fx_locks_by_date": dict(sorted(fx_locks.items())),
        "dimensions": [
            _dimension_report(dimension, entries, breakdowns[dimension], total, exclusions, same_date)
            for dimension, entries in targets.items()
        ],
        "warnings": warnings,
    }


def _number(value, suffix="", *, signed=False):
    if value is None:
        return "—"
    return (f"{value:+,.2f}" if signed else f"{value:,.2f}") + suffix


def _dimension_html(section, currency):
    name = escape(section["dimension"])
    rows = []
    statuses = {
        "no_band": "No band", "unavailable": "Unavailable",
        "below_band": "Below band", "above_band": "Above band", "within_band": "Within band",
    }
    for row in section["targets"]:
        rows.append(
            f"<tr><th scope='row'>{escape(row['bucket'])}</th>"
            f"<td>{_number(row['value_base'])}</td>"
            f"<td>{_number(row['actual_pct'], '%')}</td>"
            f"<td>{_number(row['target_pct'], '%')}</td>"
            f"<td>{_number(row['drift_pp'], ' pp', signed=True)}</td>"
            f"<td>{_number(row['min_pct'], '%')}</td>"
            f"<td>{_number(row['max_pct'], '%')}</td>"
            f"<td>{statuses[row['band_status']]}</td></tr>"
        )
    untargeted = "".join(
        f"<li>{escape(row['bucket'])} · {_number(row['value_base'])} {currency} "
        f"({_number(row['actual_pct'], '%')})</li>" for row in section["without_target"]
    )
    untargeted_html = f"<h3>Buckets without targets</h3><ul>{untargeted}</ul>" if untargeted else ""
    return (
        f"<section><h2 id='{name}'>{name}</h2>"
        f"<p>Coverage <strong>{escape(section['coverage'])}</strong> · "
        f"{_number(section['with_target_pct'], '%')} with targets · "
        f"{_number(section['without_target_pct'], '%')} classified without targets · "
        f"{_number(section['unclassified_pct'], '%')} unclassified "
        f"({_number(section['unclassified_value_base'])} {currency})</p>"
        f"<div class='table' role='region' aria-labelledby='{name}' tabindex='0'><table>"
        f"<thead><tr><th scope='col'>Bucket</th><th scope='col'>Value ({currency})</th>"
        "<th scope='col'>Observed</th><th scope='col'>Target</th><th scope='col'>Drift</th>"
        "<th scope='col'>Minimum</th><th scope='col'>Maximum</th><th scope='col'>Band status</th>"
        f"</tr></thead><tbody>{''.join(rows)}</tbody></table></div>{untargeted_html}</section>"
    )


def _render_html(report):
    currency = escape(report["base_currency"])
    window = report["observation_window"]
    dates = escape(window["earliest"] or "Unavailable")
    if window["earliest"] != window["latest"]:
        dates += f" to {escape(window['latest'])}"
    sections = "".join(_dimension_html(section, currency) for section in report["dimensions"])
    warnings = "".join(f"<li>{escape(message)}</li>" for message in report["warnings"])
    exclusions = "".join(
        f"<li>{escape(str(row.get('holding_id', row.get('holding_index'))))} · "
        f"{escape(row['excluded_reason'])}</li>"
        for row in report["excluded_holdings"]
    )
    details = f"<h2>Data warnings</h2><ul>{warnings}</ul>" if warnings else ""
    if exclusions:
        details += f"<h2>Excluded holdings</h2><ul>{exclusions}</ul>"
    policy_id = report["policy_id"]
    policy_label = f" · Policy <strong>{escape(policy_id)}</strong>" if policy_id else ""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Portfolio allocation drift</title>
<style>
:root {{ color-scheme: light dark }}
body {{ font: 1rem/1.55 system-ui, sans-serif; max-width: 72rem; margin: auto; padding: 1.25rem; }}
.table {{ overflow-x: auto }} table {{ width: 100%; border-collapse: collapse; font-variant-numeric: tabular-nums }}
th, td {{ padding: 0.5rem; border-bottom: 1px solid GrayText; text-align: left; white-space: nowrap }}
td {{ text-align: right }} section {{ margin-block: 2rem }}
</style></head><body><main>
<h1>Portfolio allocation drift</h1>
<p>Portfolio <strong>{escape(report["portfolio_id"])}</strong>{policy_label}</p>
<p>Observed holdings {_number(report["valued_holdings_total_base"])} {currency} ·
{report["valued_holdings_count"]} of {report["holdings_count"]} holdings valued.</p>
<p>Holding observation window {dates} (UTC).</p>
<p>Each observed percentage uses the full valued holdings total, including valued positions
without classifications or targets. Bands require complete valuation and classification coverage
and holding observations from one UTC date. The comparison uses static policy targets.</p>
<p><a href="{JSON_NAME}">Download report data (JSON)</a></p>
{details}
{sections}
</main></body></html>
"""


def _save_html(path, rendered):
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as temp:
        temporary_path = Path(temp.name)
        try:
            temp.write(rendered)
            temp.close()
            temporary_path.replace(path)
        finally:
            temporary_path.unlink(missing_ok=True)


class Plugin:
    @hookimpl
    def output(self, ctx, request):
        options = request.options
        for key in ("since", "until", "historical_valuations", "historical_fx", "flow_valuations", "profit_basis"):
            if options.get(key) is not None:
                raise ValueError(f"Allocation drift compares saved holdings; --{key.replace('_', '-')} is unsupported")
        portfolio_path = Path(request.portfolio_path)
        policy_path = Path(options.get("policy") or portfolio_path.with_name("policy.json"))
        fx_path = Path(options.get("fx_history") or portfolio_path.with_name("fx_rates.jsonl"))
        output_dir = Path(request.output_dir)
        html_path, json_path = output_dir / HTML_NAME, output_dir / JSON_NAME
        dashboards = [html_path]
        if options.get("dashboard_path"):
            dashboards.append(Path(options["dashboard_path"]))
        reject_report_collisions(
            [*dashboards, json_path],
            [portfolio_path, policy_path, Path(request.snapshots_path), fx_path],
        )
        reject_report_collisions(dashboards, [json_path])
        portfolio = _read_object(portfolio_path, "portfolio")
        policy = _read_object(policy_path, "policy")
        report = _build_report(portfolio, policy, fx_path)
        rendered = _render_html(report)
        save_json(json_path, report)
        _save_html(html_path, rendered)
        return {
            "plugin": PLUGIN_NAME,
            "artifacts": [
                {"type": "html_dashboard", "path": str(html_path)},
                {"type": "json", "path": str(json_path)},
            ],
            "warnings": report["warnings"],
        }
