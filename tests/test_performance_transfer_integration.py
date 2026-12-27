"""Internal-transfer invariants across report, calendar and CLI FX discovery."""
from argparse import Namespace
import contextlib
import copy
import io
import json
from pathlib import Path
import tempfile
import unittest

from klenodi.cli import cmd_performance, main
from klenodi.performance_periods import compute_calendar_performance
from klenodi.performance_report import recorded_contributions
from tests.test_internal_transfers import pair, snapshots
from tests.test_market_events import portfolio
from tests.test_performance_report import report_plugin


class TransferIntegrationTests(unittest.TestCase):
    def test_cli_and_report_share_corrected_flows_and_period_transfer_boundaries(self):
        data = portfolio()
        data['settings']['base_currency'] = 'BRL'
        data['holdings'] = []
        transfers = pair()
        for transfer in transfers:
            transfer['effective_at'] = '2026-02-01T00:00:00Z'
            transfer['money']['currency'] = 'GBP'
        original = {'id': 'original', 'event_type': 'contribution', 'status': 'posted', 'account_id': 'b',
                    'effective_at': '2026-01-15T00:00:00Z',
                    'money': {'amount': 10, 'currency': 'EUR'}}
        corrected = {**original, 'id': 'corrected', 'effective_at': '2026-02-15T00:00:00Z',
                     'money': {'amount': 10, 'currency': 'USD'},
                     'extensions': {'rikdom_correction': {'version': 1,
                         'supersedes_activity_id': 'original', 'reason': 'Correct settlement date and currency'}}}
        outside = {**original, 'id': 'outside', 'effective_at': '2026-03-15T00:00:00Z',
                   'money': {'amount': 10, 'currency': 'CAD'}}
        data['activities'] = [original, *transfers, corrected, outside]
        history = snapshots() + [{'timestamp': '2026-03-01T00:00:00Z', 'base_currency': 'BRL',
                                 'totals': {'portfolio_value_base': 176, 'by_account': {'a': 56, 'b': 120}}}]

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            portfolio_path = root / 'portfolio.json'
            snapshots_path = root / 'snapshots.jsonl'
            fx_path = root / 'fx.jsonl'
            portfolio_path.write_text(json.dumps(data))
            snapshots_path.write_text(''.join(json.dumps(row) + '\n' for row in history))
            fx_path.write_text(''.join(json.dumps({'as_of_date': date, 'base_currency': 'BRL',
                'quote_currency': currency, 'rate_to_base': rate, 'source': 'manual:test'}) + '\n'
                for currency, rate, date in [('USD', 5, '2026-01-01'), ('GBP', 2, '2026-04-02')]))
            before = {path: path.read_bytes() for path in root.iterdir()}
            args = Namespace(portfolio=portfolio_path, snapshots=snapshots_path, fx_history=fx_path,
                             by='portfolio', since='2026-01-01T00:00:00Z', until='2026-03-01T00:00:00Z',
                             analysis_as_of='2026-04-01T00:00:00Z')

            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(cmd_performance(args), 0)
            cli = json.loads(out.getvalue())
            report = report_plugin()._build_report_payload(
                data, history, generated_at=args.analysis_as_of, source_dir=root,
                performance_options={'fx_history': str(fx_path), 'since': args.since, 'until': args.until},
            )['sections']['performance']
            self.assertEqual(report, cli)
            self.assertEqual(cli['net_external_cashflow_base'], 50)
            self.assertEqual(cli['cashflow_count'], 1)
            months = [row['performance'] for row in cli['calendar_performance']['monthly']]
            self.assertEqual([row['net_external_cashflow_base'] for row in months], [0, 50])
            self.assertEqual([row['internal_transfers']['status'] for row in months], ['verified', 'none'])
            self.assertFalse(any('Missing FX rate' in warning for warning in cli['warnings']))

            args.by = 'account'
            args.analysis_as_of = '2026-04-02T00:00:00Z'
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(cmd_performance(args), 0)
            scoped = json.loads(out.getvalue())
            self.assertEqual([row['net_external_cashflow_base'] for row in scoped['by_account']], [-40, 90])
            self.assertEqual(scoped['calendar_performance']['status'], 'unavailable_for_scope')
            self.assertEqual(before, {path: path.read_bytes() for path in root.iterdir()})

    def test_portfolio_recorded_contributions_exclude_verified_internal_legs(self):
        rows = pair()
        external = {'id': 'external', 'event_type': 'contribution', 'status': 'posted',
                    'effective_at': '2026-01-20T00:00:00Z', 'money': {'amount': 5, 'currency': 'BRL'}}
        self.assertEqual([row['activity_id'] for row in recorded_contributions(rows + [external])], ['external'])

    def test_calendar_retains_full_ledger_conflict_evidence_before_slicing(self):
        rows = pair()
        conflict = copy.deepcopy(rows[0])
        conflict.update(event_type='contribution', effective_at='2026-02-10T00:00:00Z', metadata={})
        conflict['money']['amount'] = 5
        result = compute_calendar_performance(snapshots(), rows + [conflict], base_currency='BRL')
        january = result['monthly'][0]
        self.assertEqual(january['status'], 'unavailable')
        self.assertTrue(january['warnings'])

    def test_calendar_valid_pair_has_no_external_cashflow_and_preserves_provenance(self):
        result = compute_calendar_performance(snapshots(), pair(), base_currency='BRL')
        january = result['monthly'][0]
        self.assertEqual(january['status'], 'available')
        self.assertEqual(january['performance']['cashflow_count'], 0)
        self.assertEqual(january['performance']['internal_transfers']['status'], 'verified')
        self.assertEqual(january['performance']['twr_return_pct'], 10)

    def test_account_report_keeps_legs_and_discovers_activity_only_accounts(self):
        data = portfolio()
        data['settings']['base_currency'] = 'BRL'
        data['holdings'] = []
        data['activities'] = pair()
        payload = report_plugin()._build_report_payload(data, snapshots(), generated_at='2026-02-01T00:00:00Z')
        self.assertEqual(payload['sections']['contributions'], [])
        views = {row['value']: row['sections'] for row in payload['report_views'] if row['dimension'] == 'account_id'}
        self.assertEqual(set(views), {'a', 'b'})
        self.assertEqual([(row['activity_id'], row['amount']) for row in views['a']['contributions']], [('out', -20)])
        self.assertEqual([(row['activity_id'], row['amount']) for row in views['b']['contributions']], [('in', 20)])

    def test_cli_scoped_foreign_pair_uses_available_cached_fx(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            data = portfolio()
            data['settings']['base_currency'] = 'BRL'
            data['holdings'] = []
            data['activities'] = pair()
            for row in data['activities']:
                row['money']['currency'] = 'USD'
            (root / 'portfolio.json').write_text(json.dumps(data))
            (root / 'snapshots.jsonl').write_text(''.join(json.dumps(row) + '\n' for row in snapshots()))
            (root / 'fx.jsonl').write_text(json.dumps({'as_of_date': '2026-01-01', 'base_currency': 'BRL',
                'quote_currency': 'USD', 'rate_to_base': 5, 'source': 'manual:test'}) + '\n')
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = main(['performance', '--portfolio', str(root / 'portfolio.json'),
                    '--snapshots', str(root / 'snapshots.jsonl'), '--fx-history', str(root / 'fx.jsonl'),
                    '--data-dir', str(root / 'data'), '--by', 'account'])
            self.assertEqual((code, err.getvalue()), (0, ''))
            result = json.loads(out.getvalue())
            self.assertEqual(result['cashflow_count'], 0)
            self.assertEqual([row['net_external_cashflow_base'] for row in result['by_account']], [-100, 100])
            self.assertTrue(all(row['twr_pct'] is not None for row in result['by_account']))
