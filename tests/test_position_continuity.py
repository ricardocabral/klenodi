"""Compare an incoming statement to prior positions with explicit account evidence."""
from __future__ import annotations

import copy
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from klenodi.cli import main
from klenodi.plugins import build_import_diff


def holding(identity, account, observation='2026-01-31T18:00:00Z', key=None):
    row = {'id': identity, 'asset_type_id': 'fund', 'label': 'Synthetic fund',
           'market_value': {'amount': 100, 'currency': 'BRL'},
           'provenance': {'source_system': 'synthetic-broker'}}
    if account is not None:
        row['account_id'] = account
    if observation is not None:
        row['as_of'] = observation
    if key is not None:
        row['metadata'] = {'canonical_key': key}
    return row


class PositionContinuityTests(unittest.TestCase):
    def test_update_discloses_retained_omission_without_merging_other_accounts(self):
        positions = [
            holding('updated', 'account-a'),
            holding('missing', 'account-a'),
            holding('other-account', 'account-b'),
            holding('other-source', 'account-a'),
        ]
        positions[-1]['provenance']['source_system'] = 'independent-source'
        refreshed = holding('updated', 'account-a', '2026-02-28T18:00:00Z')
        refreshed['market_value']['amount'] = 130
        imported = {'provider': 'synthetic-broker', 'generated_at': '2026-02-28T20:00:00Z',
                    'holdings': [refreshed]}
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            portfolio_path = root / 'portfolio.json'
            portfolio_path.write_text(json.dumps({'holdings': positions}))
            initial = portfolio_path.read_bytes()
            statement_path = root / 'statement.json'
            statement_path.write_text(json.dumps(imported))
            args = ['import-statement', '--plugin', 'normalized-statement-json',
                    '--portfolio', str(portfolio_path), '--input', str(statement_path),
                    '--import-log', str(root / 'import_log.jsonl')]
            reports = []
            for mode in ('--dry-run', '--write'):
                stdout, stderr = io.StringIO(), io.StringIO()
                with redirect_stdout(stdout), redirect_stderr(stderr):
                    code = main([*args, mode])
                self.assertEqual((code, stderr.getvalue()), (0, ''))
                reports.append(json.loads(stdout.getvalue())['dry_run_diff']['position_continuity'])
                if mode == '--dry-run':
                    self.assertEqual(portfolio_path.read_bytes(), initial)
                    self.assertFalse((root / 'import_log.jsonl').exists())
            self.assertEqual(reports[0], reports[1])
            written = json.loads(portfolio_path.read_text())['holdings']

        self.assertEqual([(f['code'], f['holding_id'], f['account_id']) for f in reports[0]['findings']],
                         [('position_not_listed', 'missing', 'account-a')])
        self.assertEqual(reports[0]['findings'][0]['statement_as_of'], '2026-02-28T18:00:00Z')
        self.assertEqual([row['id'] for row in written], [row['id'] for row in positions])
        self.assertEqual([row['market_value']['amount'] for row in written], [130, 100, 100, 100])

    def test_ambiguous_key_disclosed_even_when_collapse_requested(self):
        holdings = [holding('lot-a', 'account-a', key='instrument'),
                    holding('lot-b', 'account-a', key='instrument'),
                    holding('other-account', 'account-b', key='instrument')]
        incoming = holding('new-id', 'account-a', '2026-02-28T18:00:00Z', 'instrument')
        report = build_import_diff({'holdings': holdings}, {'holdings': [incoming]}, collapse_canonical=True)
        self.assertEqual(report['summary']['holdings']['create'], 1)
        self.assertEqual([(f['code'], f['holding_id'], f['candidate_holding_ids'])
                          for f in report['position_continuity']['findings']],
                         [('position_identity_ambiguous', 'new-id', ['lot-a', 'lot-b'])])

    def test_older_statement_does_not_flag_an_omission_as_current(self):
        holdings = [holding('refreshed', 'account-a'), holding('other', 'account-a')]
        older = holding('refreshed', 'account-a', '2025-12-31T18:00:00Z')
        report = build_import_diff({'holdings': holdings}, {'holdings': [older]})
        self.assertEqual(report['summary']['holdings']['noop'], 1)
        self.assertEqual([(f['code'], f['holding_id']) for f in report['position_continuity']['findings']],
                         [('position_older_observation', 'refreshed')])

    def test_verified_alias_is_not_reported_missing_and_undated_scope_is_explicit(self):
        holdings = [holding('stable', 'account-a', key='instrument'),
                    holding('other', 'account-a')]
        alias = holding('alias', 'account-a', None, 'instrument')
        before = copy.deepcopy((holdings, alias))
        report = build_import_diff({'holdings': holdings}, {'holdings': [alias]}, collapse_canonical=True)
        self.assertEqual((holdings, alias), before)
        findings = [(f['code'], f['holding_id']) for f in report['position_continuity']['findings']]
        self.assertEqual(findings, [('position_date_unknown', 'alias'), ('position_not_listed', 'other')])
        self.assertIsNone(report['position_continuity']['findings'][1]['statement_as_of'])

    def test_same_observation_timestamp_flags_disagreement_and_unscoped_rows(self):
        existing = holding('stable', 'account-a')
        existing['quantity'] = 8
        revised = copy.deepcopy(existing)
        revised.update(as_of='2026-01-31T15:00:00-03:00', quantity=9)
        unbound = holding('unbound', None)
        report = build_import_diff({'holdings': [existing]}, {'holdings': [revised, unbound]})
        continuity = report['position_continuity']
        self.assertEqual(continuity['unscoped_holding_ids'], ['unbound'])
        self.assertEqual(continuity['scopes'], [{'source_system': 'synthetic-broker', 'account_id': 'account-a',
                                                'statement_as_of': '2026-01-31T15:00:00-03:00',
                                                'coverage': 'unknown'}])
        self.assertEqual([(f['code'], f['holding_id'], f['changed_fields']) for f in continuity['findings']],
                         [('position_same_date_conflict', 'stable', ['quantity'])])
        self.assertEqual(report['summary']['holdings'], {'create': 1, 'update': 1, 'noop': 0})

    def test_distinct_account_keys_are_separate_and_missing_account_is_ambiguous(self):
        previous = holding('account-a-position', 'account-a', key='instrument')
        for account, expected in [('account-a', ['position_identity_overlap']),
                                  ('account-b', []),
                                  (None, ['position_identity_ambiguous'])]:
            with self.subTest(account=account):
                imported = {'holdings': [holding('new-id', account, key='instrument')]}
                report = build_import_diff({'holdings': [previous]}, imported)
                self.assertEqual([f['code'] for f in report['position_continuity']['findings']], expected)

    def test_changed_instrument_key_on_stable_id_requires_review(self):
        old = holding('stable', 'account-a', key='fund-a')
        new = holding('stable', 'account-a', '2026-02-28T18:00:00Z', 'fund-b')
        report = build_import_diff({'holdings': [old]}, {'holdings': [new]})
        finding, = report['position_continuity']['findings']
        self.assertEqual(finding['code'], 'position_instrument_changed')
        self.assertEqual((finding['previous_canonical_key'], finding['canonical_key']), ('fund-a', 'fund-b'))

    def test_incoming_alias_is_not_a_stored_position(self):
        first = holding('first', 'account-a', key='same')
        second = holding('second', 'account-a', key='same')
        second['market_value']['amount'] = 130
        report = build_import_diff({'holdings': []}, {'holdings': [first, second]}, collapse_canonical=True)
        findings = report['position_continuity']['findings']
        self.assertEqual([f['code'] for f in findings], ['position_identity_overlap'] * 2)
        for finding in findings:
            self.assertNotIn('stored_holding_id', finding)
        self.assertEqual(report['summary']['holdings']['update'], 1)
