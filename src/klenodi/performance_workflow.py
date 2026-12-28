"""Orchestrate one performance payload for CLI and report callers."""
from __future__ import annotations

from datetime import datetime
from functools import cache
from pathlib import Path
from typing import Any

from .benchmarks import make_dir_loader
from .fx import ensure_snapshot_fx_lock
from .performance import (
    compute_performance,
    compute_performance_by_account,
    compute_performance_by_strategic_bucket,
    external_cashflow_currencies,
    performance_period_bounds,
)
from .performance_periods import compute_calendar_performance
from .performance_report import performance_to_dict, scoped_performance_to_dict


def build_performance_payload(
    portfolio: dict[str, Any],
    snapshots: list[dict[str, Any]],
    inputs: dict[str, Any],
    *,
    base_currency: str,
    as_of: str,
    fx_history_path: str | Path | None,
    since: str | datetime | None = None,
    until: str | datetime | None = None,
    policy: dict[str, Any] | None = None,
    benchmarks_dir: str | Path,
    scope: str | None = "portfolio",
) -> dict[str, Any]:
    """Calculate from loaded sidecars and one read-only view of cached FX."""
    historical_fx = inputs['historical_fx']
    flow_valuations = inputs['flow_valuations']
    replay = inputs['valuation_replay']
    if replay is not None:
        snapshots = replay['snapshots']
    # Each calculator resolves corrections and transfer claims against the
    # complete ledger before selecting the flows in its own valuation window.
    activities = portfolio.get('activities') or []

    rates = None
    fx_warnings = []
    if historical_fx is None:
        if fx_history_path is None:
            raise ValueError('An FX history path is required for legacy performance')
        start, end = performance_period_bounds(snapshots, since=since, until=until)
        lock, fx_warnings = ensure_snapshot_fx_lock(
            portfolio,
            fx_history_path=fx_history_path,
            snapshot_timestamp=as_of,
            auto_ingest=False,
            extra_quote_currencies=external_cashflow_currencies(
                activities, base_currency, period_start=start, period_end=end,
                include_internal_transfers=scope in ('account', 'strategic_bucket'),
            ),
        )
        rates = lock.get('rates_to_base')

    benchmark_loader = cache(make_dir_loader(benchmarks_dir)) if policy is not None else None
    valuation_options = {
        'base_currency': base_currency,
        'since': since,
        'until': until,
        'fx_rates_to_base': rates,
        'historical_fx': historical_fx,
    }
    portfolio_options = {
        **valuation_options,
        'policy': policy,
        'benchmark_loader': benchmark_loader,
        'flow_valuations': flow_valuations,
    }
    result = compute_performance(snapshots, activities, **portfolio_options)
    result.warnings.extend(fx_warnings)
    payload = performance_to_dict(
        result, portfolio=portfolio, profit_basis=inputs['profit_basis'],
        historical_fx=historical_fx, valuation_replay=replay,
    )

    if scope == 'portfolio':
        payload['calendar_performance'] = compute_calendar_performance(
            snapshots, activities, valuation_replay=replay, **portfolio_options,
        )
        return payload

    payload['calendar_performance'] = {
        'status': 'unavailable_for_scope', 'scope': scope, 'monthly': [], 'yearly': [],
        'warnings': ['Calendar performance supports portfolio scope only'],
    }
    if scope == 'account':
        rows, warnings = compute_performance_by_account(snapshots, activities, **valuation_options)
        payload['by_account'] = [scoped_performance_to_dict(row) for row in rows]
        payload['warnings'].extend(warnings)
    elif scope == 'strategic_bucket':
        if policy is None:
            payload['warnings'].append('--by strategic_bucket requires --policy')
        else:
            buckets, warnings = compute_performance_by_strategic_bucket(
                snapshots, activities, portfolio=portfolio, policy=policy, **valuation_options,
            )
            payload['by_strategic_bucket'] = [scoped_performance_to_dict(row) for row in buckets]
            payload['warnings'].extend(warnings)
    return payload
