"""Calendar rows reuse the return engine with exact UTC bookends."""
import unittest

from klenodi.performance_periods import compute_calendar_performance


def snapshot(timestamp, value):
    return {'timestamp': timestamp, 'base_currency': 'BRL',
            'totals': {'portfolio_value_base': value}}


def contribution(timestamp, value):
    return {'id': timestamp, 'event_type': 'contribution', 'status': 'posted',
            'effective_at': timestamp, 'money': {'amount': value, 'currency': 'BRL'}}


class CalendarPerformanceTests(unittest.TestCase):
    def compute(self, snapshots, activities=None, **kwargs):
        return compute_calendar_performance(snapshots, activities or [], base_currency='BRL', **kwargs)

    def test_shared_boundary_contribution_belongs_to_ending_month_once(self):
        snaps = [snapshot('2024-01-01T00:00:00Z', 100),
                 snapshot('2024-02-01T00:00:00Z', 160),
                 snapshot('2024-03-01T00:00:00Z', 176)]
        result = self.compute(snaps, [contribution('2024-02-01T00:00:00Z', 50)])
        january, february = result['monthly']
        self.assertEqual([january['label'], february['label']], ['2024-01', '2024-02'])
        self.assertEqual(january['performance']['net_external_cashflow_base'], 50)
        self.assertEqual(february['performance']['net_external_cashflow_base'], 0)
        self.assertAlmostEqual(january['performance']['twr_return_pct'], 10)
        self.assertAlmostEqual(february['performance']['twr_return_pct'], 10)
        self.assertEqual(february['performance']['mwr_return_basis'], 'annualized_365_day')
        self.assertEqual(february['period_end'], '2024-03-01T00:00:00Z')
        self.assertEqual(february['coverage'], 'complete')

    def test_missing_midperiod_boundary_keeps_unavailable_rows(self):
        result = self.compute([snapshot('2024-01-01T00:00:00Z', 100),
                               snapshot('2024-03-01T00:00:00Z', 121)])
        self.assertEqual([r['status'] for r in result['monthly']], ['unavailable', 'unavailable'])
        self.assertIsNone(result['monthly'][0]['performance'])
        self.assertIn('2024-02-01', result['monthly'][0]['warnings'][0])
        self.assertEqual(result['yearly'][0]['coverage'], 'partial')
        self.assertAlmostEqual(result['yearly'][0]['performance']['twr_return_pct'], 21)

    def test_partial_bookends_year_rollover_and_utc_normalization(self):
        result = self.compute([snapshot('2023-12-15T03:00:00+03:00', 100),
                               snapshot('2024-01-01T00:00:00Z', 110),
                               snapshot('2024-01-15T00:00:00Z', 121)])
        self.assertEqual([r['label'] for r in result['yearly']], ['2023', '2024'])
        self.assertEqual([r['coverage'] for r in result['monthly']], ['partial', 'partial'])
        self.assertEqual(result['monthly'][0]['period_start'], '2023-12-15T00:00:00Z')
        self.assertEqual(result['monthly'][1]['period_start'], '2024-01-01T00:00:00Z')

    def test_requested_boundary_cannot_silently_use_nearest_snapshot(self):
        result = self.compute([snapshot('2024-01-15T00:00:00Z', 100),
                               snapshot('2024-02-01T00:00:00Z', 110)], since='2024-01-01')
        self.assertEqual(result['monthly'][0]['coverage'], 'complete')
        self.assertEqual(result['monthly'][0]['status'], 'unavailable')

    def test_no_history_malformed_and_duplicate_snapshots_are_unavailable(self):
        for snaps in ([], [snapshot('invalid', 10)],
                      [snapshot('2024-01-01', 100), snapshot('2024-02-01T00:00:00Z', 110)],
                      [snapshot('2024-01-01T00:00:00Z', 100), snapshot('2024-01-01T00:00:00Z', 101)]):
            with self.subTest(snaps=snaps):
                result = self.compute(snaps)
                self.assertEqual(result['status'], 'unavailable')
                self.assertTrue(result['warnings'])

    def test_unavailable_historical_replay_preserves_evidence_without_fallback(self):
        replay = {'status': 'unavailable', 'snapshots': [], 'valuations': [
            {'as_of': '2024-01-01T00:00:00Z'}, {'as_of': '2024-02-01T00:00:00Z'}],
            'diagnostics': ['stale price']}
        result = self.compute([snapshot('2024-01-01T00:00:00Z', 100),
                               snapshot('2024-02-01T00:00:00Z', 110)], valuation_replay=replay)
        row = result['monthly'][0]
        self.assertEqual(row['status'], 'unavailable')
        self.assertEqual(result['valuation_replay'], replay)
        self.assertIsNone(row['performance'])

    def test_stale_historical_price_only_blocks_rows_that_need_it(self):
        import io
        import json
        from contextlib import redirect_stderr, redirect_stdout
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from klenodi.cli import main
        from tests.test_historical_valuation import market_document, replay_document

        january, february, march = (f'2026-0{month}-01T00:00:00Z' for month in (1, 2, 3))
        market = market_document()
        for series in market['series']:
            for row, when in zip(series['observations'], (january, february)):
                row.update(effective_at=when, retrieved_at=when)
        fx_series = market['series'][1]
        original = fx_series['observations'][1]
        fx_series['observations'].append({
            **original, 'id': 'corrected-february-fx', 'retrieved_at': '2026-02-02T00:00:00Z',
            'value': 5.5, 'supersedes': original['id'],
        })
        config = replay_document()
        config['return_convention'] = {
            'version': 1, 'kind': 'total_return', 'source': 'reviewed synthetic NAV',
        }
        config['snapshots'] = [
            {**row, 'as_of': when} for row, when in zip(
                [*config['snapshots'], config['snapshots'][1]], (january, february, march))
        ]
        policy = {
            'benchmarks': [{'id': 'index', 'kind': 'index', 'currency': 'USD'}],
            'strategic_allocation': {'targets': [{'benchmark_id': 'index'}]},
        }
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory / 'market.json').write_text(json.dumps(market), encoding='utf-8')
            replay_path = directory / 'replay.json'
            replay_path.write_text(json.dumps(config), encoding='utf-8')
            fx_path = directory / 'fx.json'
            fx_path.write_text(json.dumps({
                'contract_version': '1.0', 'market_series_file': 'market.json',
                'series_by_currency': {'USD': 'usd-brl'}, 'max_age_seconds': 86400,
                'retrieved_before': None,
            }), encoding='utf-8')
            (directory / 'index.jsonl').write_text(''.join(json.dumps({
                'as_of': when, 'level': value, 'currency': 'USD',
                'return_convention': 'total_return', 'source': 'synthetic index',
            }) + '\n' for when, value in ((january, 100), (february, 110))), encoding='utf-8')
            portfolio = json.loads(Path('data-sample/performance-fx/portfolio.json').read_text())
            portfolio['activities'] = []
            (directory / 'portfolio.json').write_text(json.dumps(portfolio), encoding='utf-8')
            (directory / 'policy.json').write_text(json.dumps(policy), encoding='utf-8')
            (directory / 'snapshots.jsonl').write_text(json.dumps(snapshot(march, 999)) + '\n',
                                                      encoding='utf-8')
            stdout, stderr = io.StringIO(), io.StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                status = main([
                    'performance', '--data-dir', str(directory),
                    '--historical-valuations', str(replay_path),
                    '--historical-fx', str(fx_path), '--policy', str(directory / 'policy.json'),
                    '--benchmarks-dir', str(directory),
                ])
        self.assertEqual(status, 0, stderr.getvalue())
        output = json.loads(stdout.getvalue())
        self.assertIsNone(output['twr_return_pct'])
        replay = output['valuation_replay']
        self.assertEqual(replay['status'], 'unavailable')
        self.assertEqual(replay['snapshots'], [])
        self.assertEqual([row['timestamp'] for row in replay['complete_snapshots']],
                         [january, february])
        result = output['calendar_performance']
        self.assertEqual(result['status'], 'partial')
        first, second = result['monthly']
        self.assertEqual(first['status'], 'available')
        self.assertEqual(first['performance']['valuation_status'], 'complete')
        benchmark = first['performance']['benchmarks'][0]
        self.assertEqual(benchmark['twr_pct'], 21)
        self.assertEqual(benchmark['comparison_status'], 'comparable')
        self.assertEqual(benchmark['fx_evidence'][1]['evidence']['observation']['id'],
                         'corrected-february-fx')
        self.assertEqual(second['status'], 'unavailable')
        self.assertIsNone(second['performance'])
        self.assertIn('maximum_age_exceeded', ' '.join(second['warnings']))
        self.assertEqual(result['yearly'][0]['status'], 'unavailable')

    def test_invalid_financial_snapshot_is_not_an_available_row(self):
        result = self.compute([snapshot('2024-01-01T00:00:00Z', None),
                               snapshot('2024-02-01T00:00:00Z', 110)])
        self.assertEqual(result['monthly'][0]['status'], 'unavailable')
        self.assertIsNone(result['monthly'][0]['performance']['twr_return_pct'])

    def test_dated_fx_and_stale_evidence_propagate_per_row(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from klenodi.historical_fx import HistoricalFx
        from klenodi.market_series import load_market_series
        from tests.test_historical_fx import fx_document
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'series.json'
            path.write_text(json.dumps(fx_document()))
            fx = HistoricalFx(load_market_series(path), base_currency='BRL',
                              series_by_currency={'USD': 'usd-brl'}, max_age_seconds=86400)
        snaps = [snapshot('2026-01-01T00:00:00Z', 100), snapshot('2026-02-01T00:00:00Z', 176)]
        flow = contribution('2026-01-06T00:00:00Z', 10)
        flow['money']['currency'] = 'USD'
        row = self.compute(snaps, [flow], historical_fx=fx)['monthly'][0]
        self.assertEqual(row['performance']['net_external_cashflow_base'], 60)
        self.assertIn('synthetic', str(row['performance']['fx_evidence']))
        flow['effective_at'] = '2026-01-08T00:00:00Z'
        stale = self.compute(snaps, [flow], historical_fx=fx)['monthly'][0]
        self.assertEqual(stale['status'], 'unavailable')
        self.assertIsNone(stale['performance']['net_external_cashflow_base'])

    def test_complete_replay_and_benchmark_provenance_are_retained(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from klenodi.benchmarks import make_dir_loader
        snaps = [snapshot('2026-01-01T00:00:00Z', 100), snapshot('2026-02-01T00:00:00Z', 110)]
        replay = {'status': 'complete', 'snapshots': snaps, 'valuations': [], 'diagnostics': []}
        policy = {'benchmarks': [{'id': 'index', 'label': 'Synthetic index', 'kind': 'index', 'currency': 'BRL'}],
                  'strategic_allocation': {'targets': [{'benchmark_id': 'index', 'weight_pct': 100}]}}
        with TemporaryDirectory() as tmp:
            Path(tmp, 'index.jsonl').write_text(''.join(json.dumps({'as_of': s['timestamp'],
                'level': value, 'currency': 'BRL', 'return_convention': 'total_return',
                'source': 'manual:synthetic'}) + '\n' for s, value in zip(snaps, (100, 105))))
            from klenodi.historical_fx import load_historical_fx
            fx = load_historical_fx('data-sample/performance-fx/historical-fx.json', base_currency='BRL')
            row = self.compute([], valuation_replay=replay, policy=policy, historical_fx=fx,
                               benchmark_loader=make_dir_loader(tmp))['monthly'][0]
        self.assertEqual(row['performance']['valuation_status'], 'complete')
        benchmark = row['performance']['benchmarks'][0]
        self.assertAlmostEqual(benchmark['twr_pct'], 5)
        self.assertIn('manual:synthetic', str(benchmark))

    def test_flow_valuation_evidence_at_shared_opening_is_not_counted_again(self):
        snaps = [snapshot('2024-01-01T00:00:00Z', 100),
                 snapshot('2024-02-01T00:00:00Z', 160),
                 snapshot('2024-03-01T00:00:00Z', 176)]
        evidence = {'version': 1, 'scope': 'portfolio', 'base_currency': 'BRL',
                    'rounding_tolerance_base': .01, 'valuations': [{
                        'timestamp': '2024-02-01T00:00:00Z', 'base_currency': 'BRL',
                        'pre_flow_value_base': 110, 'post_flow_value_base': 160,
                        'source': 'Synthetic reviewed boundary'}]}
        rows = self.compute(snaps, [contribution('2024-02-01T00:00:00Z', 50)],
                            flow_valuations=evidence)['monthly']
        self.assertEqual(rows[0]['performance']['twr_method'], 'linked_subperiod')
        self.assertEqual(rows[1]['performance']['twr_method'], 'bookend_ratio')
        self.assertAlmostEqual(rows[1]['performance']['twr_return_pct'], 10)

    def test_correction_outside_month_is_resolved_before_window_selection(self):
        old = contribution('2024-01-15T00:00:00Z', 50)
        old['id'] = 'old'
        corrected = contribution('2024-02-15T00:00:00Z', 50)
        corrected['id'] = 'new'
        corrected['extensions'] = {'rikdom_correction': {
            'version': 1, 'supersedes_activity_id': 'old', 'reason': 'Wrong date'}}
        rows = self.compute([snapshot('2024-01-01T00:00:00Z', 100),
                             snapshot('2024-02-01T00:00:00Z', 110),
                             snapshot('2024-03-01T00:00:00Z', 176)], [old, corrected])['monthly']
        self.assertEqual([r['performance']['net_external_cashflow_base'] for r in rows], [0, 50])

    def test_full_year_is_recomputed_instead_of_adding_months_or_xirrs(self):
        snaps = [snapshot('2024-01-01T00:00:00Z', 100),
                 snapshot('2024-02-01T00:00:00Z', 110),
                 snapshot('2025-01-01T00:00:00Z', 121)]
        year = self.compute(snaps)['yearly'][0]
        self.assertEqual(year['coverage'], 'complete')
        self.assertAlmostEqual(year['performance']['twr_return_pct'], 21)
        self.assertEqual(year['period_end'], '2025-01-01T00:00:00Z')

    def test_bad_timezone_offset_is_rejected(self):
        result = self.compute([snapshot('2024-01-01T00:00:00+03:99', 100),
                               snapshot('2024-02-01T00:00:00Z', 110)])
        self.assertEqual(result['status'], 'unavailable')
