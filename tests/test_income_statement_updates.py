"""Explicit payment links remain auditable across statement and ledger updates."""
import copy
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from klenodi.cli import main
from klenodi.income import build_income_report

from tests.test_income_planning_cli import sample_plan, sample_portfolio, source


class IncomeStatementUpdatesTests(unittest.TestCase):
    def test_multiple_broker_receipts_include_tax_and_remaining_difference(self):
        portfolio, plan = sample_portfolio(), sample_plan()
        first = portfolio['activities'][0]
        first.update(account_id='account-a', money={'amount': 20, 'currency': 'USD'},
                     withholding_tax={'amount': 3, 'currency': 'USD'})
        before = build_income_report(portfolio, income_plan=plan)['planning']['reconciliation'][0]
        self.assertEqual((before['status'], before['received_amount'], before['received_minus_expected']),
                         ('partial', 20, -30))

        second = copy.deepcopy(first)
        second.update(id='payment-2', account_id='account-b', source_system='broker-b', provenance={},
                      money={'amount': 25, 'currency': 'USD'},
                      withholding_tax={'amount': 5, 'currency': 'USD'},
                      metadata={'rikdom_income': {'version': 1, 'amount_basis': 'net'}})
        portfolio['activities'].append(second)
        plan['payment_links'].append({'activity_id': 'payment-2', 'announcement_id': 'ann-1', 'source': source()})
        after = build_income_report(portfolio, income_plan=plan)['planning']['reconciliation'][0]
        self.assertEqual((after['status'], after['received_amount'], after['received_minus_expected']),
                         ('matched', 50, 0))
        self.assertEqual(
            [(p['account_id'], p['source_system'], p['gross'], p['withholding'], p['net'])
             for p in after['payment_details']],
            [('account-a', 'sample-broker', 20, 3, 17), ('account-b', 'broker-b', 30, 5, 25)],
        )

    def test_unreported_withholding_leaves_net_comparison_unknown(self):
        portfolio, plan = sample_portfolio(), sample_plan()
        payment = portfolio['activities'][0]
        del payment['withholding_tax']
        plan['announcements'][0]['amount_basis'] = 'net'
        row = build_income_report(portfolio, income_plan=plan)['planning']['reconciliation'][0]
        self.assertEqual((row['status'], row['reason_code'], row['received_amount']),
                         ('unavailable', 'linked_payment_basis_unavailable', None))
        self.assertEqual(row['payment_details'][0]['gross'], 50)
        self.assertIsNone(row['payment_details'][0]['withholding'])

    def test_scope_correction_keeps_other_linked_subtotal_and_cli_report(self):
        portfolio, plan = sample_portfolio(), sample_plan()
        original = portfolio['activities'][0]
        original['source_system'] = original.pop('provenance')['source_system']
        original.update(account_id='account-a', money={'amount': 30, 'currency': 'USD'})
        second = copy.deepcopy(original)
        second.update(id='payment-2', money={'amount': 20, 'currency': 'USD'})
        portfolio['activities'].append(second)
        plan['announcements'][0]['scope']['account_id'] = 'account-a'
        plan['payment_links'].append({'activity_id': 'payment-2', 'announcement_id': 'ann-1', 'source': source()})
        self.assertEqual(build_income_report(portfolio, income_plan=plan)['planning']['reconciliation'][0]['status'],
                         'matched')
        corrected = copy.deepcopy(original)
        corrected.update(id='corrected', account_id='account-b')
        portfolio['extensions'] = {'rikdom_income_plan': plan}
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            canonical = root / 'portfolio.json'
            canonical.write_text(json.dumps(portfolio))
            replacement = root / 'correction.json'
            replacement.write_text(json.dumps(corrected))
            stdout, stderr = io.StringIO(), io.StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                code = main(['activity', 'correct', 'payment-1', '--portfolio', str(canonical),
                             '--input', str(replacement), '--reason', 'Receipt belongs to the other account',
                             '--import-log', str(root / 'import_log.jsonl'), '--write'])
            self.assertEqual((code, stderr.getvalue()), (0, ''))
            self.assertEqual(
                [event['id'] for event in json.loads(canonical.read_text())['activities']],
                ['payment-1', 'payment-2', 'corrected'],
            )
            before = canonical.read_bytes()
            stdout, stderr = io.StringIO(), io.StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                code = main(['income', '--portfolio', str(canonical), '--out-dir', str(root / 'out')])
            self.assertEqual((code, stderr.getvalue()), (0, ''))
            self.assertEqual(canonical.read_bytes(), before)
            markdown = (root / 'out' / 'income.md').read_text()
            self.assertIn('review', markdown)
            self.assertIn('corrected', markdown)

        report = json.loads(stdout.getvalue())
        self.assertEqual(report['monthly'][0]['gross']['total'], 50)
        row = report['planning']['reconciliation'][0]
        self.assertEqual((row['status'], row['reason_code'], row['known_received_subtotal'],
                          row['received_amount'], row['activity_ids']),
                         ('unavailable', 'linked_payment_correction_incompatible', 20, None, ['payment-2']))
        self.assertIsNone(row['received_minus_expected'])
        self.assertEqual([(p['activity_id'], p['status']) for p in row['payment_details']],
                         [('corrected', 'review_required'), ('payment-2', 'included')])
        self.assertEqual(row['payment_details'][0]['linked_activity_ids'], ['payment-1'])

        # An additional link to the effective ID retains both reviews and counts one receipt.
        plan['payment_links'].append({'activity_id': 'corrected', 'announcement_id': 'ann-1', 'source': source()})
        duplicate = build_income_report(json.loads(before), income_plan=plan)['planning']['reconciliation'][0]
        self.assertEqual(duplicate['known_received_subtotal'], 20)
        self.assertEqual(duplicate['payment_details'][0]['linked_activity_ids'], ['corrected', 'payment-1'])
        self.assertEqual(len(duplicate['payment_details']), 2)

    def test_correction_needs_review_even_when_payment_moves_outside_dates(self):
        portfolio, plan = sample_portfolio(), sample_plan()
        original = portfolio['activities'][0]
        original['account_id'] = 'a'
        plan['announcements'][0]['scope']['account_id'] = 'a'
        portfolio['activities'].append({
            **original, 'id': 'later', 'account_id': 'b', 'effective_at': '2026-05-01T00:00:00Z',
            'extensions': {'rikdom_correction': {'version': 1, 'supersedes_activity_id': 'payment-1',
                                                  'reason': 'Wrong account and date'}},
        })
        report = build_income_report(portfolio, income_plan=plan, end='2026-04-30')
        row = report['planning']['reconciliation'][0]
        self.assertEqual(row['reason_code'], 'linked_payment_correction_incompatible')
        self.assertIsNone(row['received_amount'])
        self.assertIsNone(row['payment_details'][0]['gross'])
        self.assertEqual(row['payment_details'][0]['date'], '2026-05-01')
