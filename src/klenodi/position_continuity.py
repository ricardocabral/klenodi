"""Advisory position findings for one normalized statement import."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Any

from .canonical_key import holding_canonical_key


def _text(value: Any) -> str | None:
    return value if isinstance(value, str) and value.strip() else None


def _scope(holding: dict[str, Any], provider: str | None = None) -> tuple[str | None, str | None]:
    provenance = holding.get('provenance')
    source = _text(provenance.get('source_system')) if isinstance(provenance, dict) else None
    return source or provider, _text(holding.get('account_id'))


def _observation(holding: dict[str, Any]) -> tuple[datetime, str] | None:
    value = _text(holding.get('as_of'))
    if value is None:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError:
        return None
    return (parsed, value) if parsed.tzinfo is not None else None


def build_position_continuity(
    stored: list[dict[str, Any]],
    observations: list[tuple[dict[str, Any], dict[str, Any] | None]],
    *,
    provider: str | None,
) -> dict[str, Any]:
    """Compare asserted identities and observation dates against the merge targets.

    Presence only establishes that the statement supplied a row for a scope.
    An unlisted position is retained, and coverage is unknown.
    """
    by_key: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for row in stored + [entry for entry, target in observations if target is None]:
        key = holding_canonical_key(row)
        ident = _text(row.get('id'))
        if key and ident:
            by_key[key][ident] = row

    findings = []
    latest: dict[tuple[str | None, str | None], tuple[datetime, str] | None] = {}
    observed_ids, possible_aliases, unscoped_ids = set(), set(), set()
    for entry, target in observations:
        ident = str(entry['id']).strip()
        source, account = _scope(entry, _text(provider))
        observed = _observation(entry)
        if source and account:
            scope = source, account
            previous = latest.setdefault(scope, observed)
            if observed and (previous is None or observed > previous):
                latest[scope] = observed
        else:
            unscoped_ids.add(ident)
        context = {
            'holding_id': ident, 'account_id': account, 'source_system': source,
            'statement_as_of': observed[1] if observed else None,
        }
        if target is not None:
            observed_ids.add(str(target['id']).strip())
            previous_observation = _observation(target)
            previous_account = _scope(target)[1]
            context.update(stored_holding_id=target['id'],
                           holding_as_of=previous_observation[1] if previous_observation else None)
            previous_key, incoming_key = holding_canonical_key(target), holding_canonical_key(entry)
            if previous_key and incoming_key and previous_key != incoming_key:
                findings.append(context | {
                    'code': 'position_instrument_changed', 'previous_canonical_key': previous_key,
                    'canonical_key': incoming_key,
                    'message': 'The same holding ID now asserts a different instrument key. Review its identity.',
                })
            if previous_account and account and previous_account != account:
                findings.append(context | {
                    'code': 'position_account_changed', 'previous_account_id': previous_account,
                    'message': 'The incoming row reuses a holding ID with a different account. Review the account binding.',
                })
            if previous_observation and observed is None:
                findings.append(context | {
                    'code': 'position_date_unknown',
                    'message': 'The incoming row has no comparable observation timestamp for this dated position. Verify its valuation date.',
                })
            elif previous_observation and observed:
                if observed[0] < previous_observation[0]:
                    findings.append(context | {
                        'code': 'position_older_observation',
                        'message': 'The incoming observation is older than the stored observation. The newer position is retained.',
                    })
                elif observed[0] == previous_observation[0]:
                    changed = [field for field in ('quantity', 'market_value')
                               if field in entry and field in target and entry[field] != target[field]]
                    if changed:
                        findings.append(context | {
                            'code': 'position_same_date_conflict', 'changed_fields': changed,
                            'message': 'The incoming and stored rows report different position facts at the same observation time. Review the overlapping evidence.',
                        })
            continue

        key = holding_canonical_key(entry)
        candidates = {}
        for candidate_id, candidate in by_key.get(key, {}).items():
            candidate_account = _scope(candidate)[1]
            if candidate_id != ident and (not account or not candidate_account or candidate_account == account):
                candidates[candidate_id] = candidate_account
        if candidates:
            possible_aliases.update(candidates)
            ambiguous = len(candidates) > 1 or not account or None in candidates.values()
            findings.append(context | {
                'code': 'position_identity_ambiguous' if ambiguous else 'position_identity_overlap',
                'canonical_key': key, 'candidate_holding_ids': sorted(candidates),
                'message': 'The incoming row shares an instrument key with other positions and has no match in the prior portfolio. Review position identity before treating the rows as distinct.',
            })

    for row in stored:
        ident = _text(row.get('id'))
        scope = _scope(row)
        if not ident or ident in observed_ids or ident in possible_aliases or scope not in latest:
            continue
        observed, previous = latest[scope], _observation(row)
        if observed and previous and observed[0] <= previous[0]:
            continue
        findings.append({
            'code': 'position_not_listed', 'holding_id': ident, 'account_id': scope[1],
            'source_system': scope[0], 'holding_as_of': previous[1] if previous else None,
            'statement_as_of': observed[1] if observed else None,
            'message': 'The statement did not list this stored position in the observed source and account. The holding is retained, with coverage unknown.',
        })
    return {
        'version': 1,
        'scopes': [
            {'source_system': source, 'account_id': account,
             'statement_as_of': latest[source, account][1] if latest[source, account] else None,
             'coverage': 'unknown'}
            for source, account in sorted(latest)
        ],
        'unscoped_holding_ids': sorted(unscoped_ids),
        'findings': sorted(findings, key=lambda row: (row['code'], row['holding_id'])),
    }
