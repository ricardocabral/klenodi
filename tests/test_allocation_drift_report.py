from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import io
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from klenodi.cli import main
from klenodi.plugin_engine.pipeline import run_output_pipeline
from klenodi.storage import load_json, save_json


ROOT = Path(__file__).resolve().parents[1]
PLUGINS = ROOT / "plugins"
SAMPLE = PLUGINS / "allocation-drift-report" / "fixtures" / "observed"
B3_SAMPLE = PLUGINS / "allocation-drift-report" / "examples" / "b3"


class AllocationDriftReportTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.output = self.root / "report"
        self.portfolio = self.root / "portfolio.json"
        self.policy = self.root / "policy.json"
        self.fx = self.root / "fx.jsonl"
        self.snapshots = self.root / "snapshots.jsonl"
        self.portfolio.write_bytes((SAMPLE / "portfolio.json").read_bytes())
        self.policy.write_bytes((SAMPLE / "policy.json").read_bytes())
        self.fx.write_bytes((SAMPLE / "fx_rates.jsonl").read_bytes())
        self.snapshots.write_text("", encoding="utf-8")

    def _generate(self):
        run_output_pipeline(
            "allocation-drift-report", str(PLUGINS), str(self.portfolio),
            str(self.snapshots), str(self.output), {"fx_history": str(self.fx)},
        )
        return load_json(self.output / "allocation-drift.json")

    def _cli(self, args):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            status = main(args)
        self.assertEqual(status, 0, stderr.getvalue())
        return stdout.getvalue()

    def _viz(self, policy):
        output = self._cli([
            "viz", "--plugin", "allocation-drift-report", "--plugins-dir", str(PLUGINS),
            "--portfolio", str(self.portfolio), "--policy", str(policy),
            "--fx-history", str(self.fx), "--snapshots", str(self.snapshots),
            "--out", str(self.output / "allocation-drift.html"),
        ])
        self.assertNotIn("Deep-dive report", output)
        return load_json(self.output / "allocation-drift.json")

    def test_observed_allocations_cli_and_offline_artifacts(self):
        before = {path: path.read_bytes() for path in (
            self.portfolio, self.policy, self.fx, self.snapshots,
        )}
        self.output.mkdir()
        (self.output / "portfolio-report.html").write_text("previous report")
        report = self._viz(self.policy)
        self.assertEqual(report["valued_holdings_total_base"], 1000)
        self.assertEqual(report["valued_holdings_count"], 3)
        self.assertEqual(report["fx_lock"]["rate_dates"], {"EUR": "2026-04-30"})
        classes, region = report["dimensions"]
        self.assertEqual(classes["coverage"], "complete")
        self.assertEqual(classes["without_target"], [
            {"bucket": "cash_equivalents", "value_base": 100, "actual_pct": 10},
        ])
        self.assertEqual(classes["with_target_pct"], 90)
        self.assertEqual(
            [(row["actual_pct"], row["drift_pp"], row["band_status"]) for row in classes["targets"]],
            [(70, 10, "above_band"), (20, -20, "below_band")],
        )
        self.assertEqual(region["unclassified_pct"], 10)
        self.assertEqual(region["coverage"], "partial")
        self.assertEqual(
            [(row["actual_pct"], row["band_status"]) for row in region["targets"]],
            [(90, "unavailable"), (0, "unavailable")],
        )
        html = (self.output / "allocation-drift.html").read_text(encoding="utf-8")
        for content in ('href="allocation-drift.json"', "+10.00 pp", "70.00%", "Below band"):
            self.assertIn(content, html)
        self.assertNotIn("https://", html)
        first_artifacts = {path.name: path.read_bytes() for path in self.output.iterdir()}
        self._viz(self.policy)
        self.assertEqual(first_artifacts, {path.name: path.read_bytes() for path in self.output.iterdir()})
        self.assertEqual(before, {path: path.read_bytes() for path in before})

    def test_custom_portfolio_uses_adjacent_fx_without_seeding_workspace(self):
        workspace = self.root / "other"
        shutil.copyfile(self.fx, self.root / "fx_rates.jsonl")
        self._cli([
            "viz", "--plugin", "allocation-drift-report", "--plugins-dir", str(PLUGINS),
            "--portfolio", str(self.portfolio), "--data-dir", str(workspace),
            "--out", str(self.output / "custom.html"),
        ])
        report = load_json(self.output / "allocation-drift.json")
        self.assertEqual(report["valued_holdings_total_base"], 1000)
        self.assertFalse(workspace.exists())

    def test_statement_update_keeps_each_foreign_holding_on_its_observation_date(self):
        portfolio = load_json(self.portfolio)
        portfolio["holdings"][0]["market_value"] = {"amount": 700, "currency": "EUR"}
        save_json(self.portfolio, portfolio)
        self.assertEqual(self._viz(self.policy)["valued_holdings_total_base"], 1175)

        # Only the stock broker refreshes. Cash remains valued at its April rate.
        portfolio["holdings"][0]["as_of"] = "2026-04-30T21:30:00-03:00"
        save_json(self.portfolio, portfolio)
        updated = self._viz(self.policy)
        self.assertEqual(updated["valued_holdings_total_base"], 6600)
        self.assertIsNone(updated["fx_lock"])
        self.assertEqual(
            {day: lock["rates_to_base"] for day, lock in updated["fx_locks_by_date"].items()},
            {"2026-04-30": {"EUR": 1.25}, "2026-05-01": {"EUR": 9}},
        )
        cash = updated["holding_valuations"][2]
        self.assertEqual((cash["holding_id"], cash["fx_rate"], cash["base_amount"]),
                         ("demo-cash", 1.25, 100))
        stocks = updated["dimensions"][0]["targets"][0]
        self.assertAlmostEqual(stocks["drift_pp"], 6300 / 6600 * 100 - 60)
        self.assertEqual(stocks["band_status"], "unavailable")

        for holding in portfolio["holdings"][1:]:
            holding["as_of"] = "2026-05-01T12:00:00Z"
        save_json(self.portfolio, portfolio)
        aligned = self._viz(self.policy)
        self.assertEqual(aligned["valued_holdings_total_base"], 7220)
        self.assertTrue(aligned["observation_window"]["same_utc_date"])
        classes, region = aligned["dimensions"]
        self.assertEqual(classes["targets"][0]["band_status"], "above_band")
        self.assertEqual(region["targets"][0]["band_status"], "unavailable")

    def test_undated_foreign_holding_cannot_borrow_another_holdings_date(self):
        portfolio = load_json(self.portfolio)
        cash = portfolio["holdings"][2]
        del cash["as_of"]
        save_json(self.portfolio, portfolio)
        report = self._generate()
        self.assertEqual(report["valued_holdings_total_base"], 900)
        self.assertEqual(report["excluded_holdings"][0]["excluded_reason"], "fx_missing")
        cash["metadata"] = {"fx_rate_to_base": 1.5}
        save_json(self.portfolio, portfolio)
        report = self._generate()
        self.assertEqual(report["valued_holdings_total_base"], 1020)
        self.assertEqual(report["holding_valuations"][2]["fx_source"], "metadata.fx_rate_to_base")
        self.assertEqual(report["dimensions"][0]["targets"][0]["band_status"], "unavailable")

    def test_mixed_observation_dates_keep_the_full_activity_ledger(self):
        from tests.test_quantity_coverage import portfolio as covered_portfolio

        portfolio = load_json(self.portfolio)
        covered = covered_portfolio()
        stock = covered["holdings"][0]
        stock.update(market_value={"currency": "USD", "amount": 700}, asset_type_id="demo_stock")
        portfolio["holdings"][0] = stock
        portfolio["extensions"] = covered["extensions"]
        portfolio["activities"] = covered["activities"] + [{
            "id": "cash-in", "asset_type_id": "demo_cash", "event_type": "transfer_in",
            "status": "posted", "money": {"amount": 60, "currency": "USD"},
            "effective_at": "2026-01-15T00:00:00Z",
        }]
        save_json(self.portfolio, portfolio)
        report = self._generate()
        self.assertTrue(any("Cash drift" in warning for warning in report["warnings"]))
        self.assertFalse(any("Quantity drift" in warning for warning in report["warnings"]))
        self.assertNotIn("RECON_QTY_LEDGER_MISMATCH", report["holding_valuations"][0].get("findings", []))
        stock["quantity"] = 3
        save_json(self.portfolio, portfolio)
        self.assertIn("RECON_QTY_LEDGER_MISMATCH", self._generate()["holding_valuations"][0]["findings"])

    def test_missing_fx_marks_all_dimensions_partial(self):
        self.fx.write_text("", encoding="utf-8")
        report = self._generate()
        self.assertEqual(report["valued_holdings_total_base"], 900)
        self.assertEqual(report["valued_holdings_count"], 2)
        self.assertEqual(report["excluded_holdings"][0]["holding_id"], "demo-cash")
        self.assertEqual(report["excluded_holdings"][0]["excluded_reason"], "fx_missing")
        classes, region = report["dimensions"]
        self.assertEqual(classes["coverage"], "partial")
        self.assertEqual(region["coverage"], "partial")
        self.assertEqual(
            [row["band_status"] for section in (classes, region) for row in section["targets"]],
            ["unavailable"] * 4,
        )
        self.assertAlmostEqual(classes["targets"][0]["actual_pct"], 700 / 900 * 100)

    def test_absent_classification_is_distinct_from_explicit_other(self):
        portfolio = load_json(self.portfolio)
        portfolio["asset_type_catalog"][1]["asset_class"] = "other"
        portfolio["asset_type_catalog"].pop(2)
        save_json(self.portfolio, portfolio)
        classes = self._generate()["dimensions"][0]
        self.assertEqual(classes["without_target"], [
            {"bucket": "other", "value_base": 200, "actual_pct": 20},
        ])
        self.assertEqual(classes["unclassified_value_base"], 100)
        self.assertEqual(classes["coverage"], "partial")

    def test_empty_portfolio_has_no_actual_or_drift_percentages(self):
        portfolio = load_json(self.portfolio)
        portfolio["holdings"] = []
        save_json(self.portfolio, portfolio)
        classes = self._generate()["dimensions"][0]
        self.assertEqual(classes["coverage"], "unavailable")
        self.assertEqual(classes["targets"][0]["actual_pct"], None)
        self.assertEqual(classes["targets"][0]["drift_pp"], None)
        self.assertEqual(classes["targets"][0]["band_status"], "unavailable")

    def test_target_bucket_at_boundary_and_target_without_band(self):
        policy = load_json(self.policy)
        policy["strategic_allocation"] = {
            "dimensions": ["asset_type_id"],
            "enforce_sum_to_100": False,
            "targets": [
                {"dimension": "asset_type_id", "bucket": "demo_stock", "weight_pct": 60, "max_pct": 70},
                {"dimension": "asset_type_id", "bucket": "demo_cash", "weight_pct": 10},
            ],
        }
        save_json(self.policy, policy)
        types = self._generate()["dimensions"][0]
        self.assertEqual([row["band_status"] for row in types["targets"]], ["within_band", "no_band"])
        self.assertEqual(types["without_target_pct"], 20)

    def test_rejects_invalid_or_wrong_policy_before_writing(self):
        for mutation, pattern in (
            (lambda p: p["identity"].update(portfolio_id="different"), "portfolio_id must match"),
            (lambda p: p["identity"].update(policy_base_currency="EUR"), "policy_base_currency must match"),
            (lambda p: p["strategic_allocation"]["dimensions"].append("sector"), "Unsupported.*sector"),
            (lambda p: p["strategic_allocation"]["targets"].pop(), "region targets sum"),
            (lambda p: p["strategic_allocation"]["targets"].append(
                p["strategic_allocation"]["targets"][0]), "Duplicate allocation target"),
        ):
            with self.subTest(pattern=pattern):
                policy = load_json(SAMPLE / "policy.json")
                mutation(policy)
                save_json(self.policy, policy)
                with self.assertRaisesRegex(ValueError, pattern):
                    self._generate()
                self.assertFalse(self.output.exists())

    def test_artifacts_cannot_alias_inputs(self):
        self.output.mkdir()
        artifact = self.output / "allocation-drift.html"
        artifact.symlink_to(self.policy)
        with self.assertRaisesRegex(ValueError, "would overwrite input"):
            self._generate()
        self.assertEqual(self.policy.read_bytes(), (SAMPLE / "policy.json").read_bytes())
        self.assertFalse((self.output / "allocation-drift.json").exists())

    def test_imported_positions_from_two_brokers_feed_allocation(self):
        self.portfolio.write_bytes((B3_SAMPLE / "portfolio.json").read_bytes())
        self.fx.write_text("", encoding="utf-8")
        self._cli([
            "import-statement", "--portfolio", str(self.portfolio),
            "--import-log", str(self.root / "imports.jsonl"), "--out-root", str(self.root / "import"),
            "--plugins-dir", str(PLUGINS), "--plugin", "b3-consolidado-mensal", "--reconcile", "--write",
            "--input", str(ROOT / "data-sample" / "b3-consolidation" / "positions.xlsx"),
        ])
        report = self._viz(B3_SAMPLE / "policy.json")
        self.assertEqual(report["valued_holdings_total_base"], 300)
        self.assertEqual(report["holdings_count"], 3)
        self.assertEqual(report["observation_window"]["undated_holdings_count"], 2)
        classes = report["dimensions"][0]
        stocks, debt = classes["targets"]
        self.assertAlmostEqual(stocks["value_base"], 199.64)
        self.assertAlmostEqual(stocks["actual_pct"], 66.54666666667)
        self.assertEqual(stocks["band_status"], "unavailable")
        self.assertEqual(debt["band_status"], "unavailable")
        self.assertEqual(classes["unclassified_pct"], 0)
