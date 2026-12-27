from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

from klenodi.cli import main
from klenodi.plugin_engine.pipeline import run_import_pipeline


ROOT = Path(__file__).resolve().parents[1]
PLUGINS = ROOT / "plugins"
PLUGIN = "clear-brokerage-notes"
FIXTURE = PLUGINS / PLUGIN / "fixtures" / "spot-note"


class ClearBrokerageNotesTests(unittest.TestCase):
    def test_preserves_executions_and_note_costs_as_separate_observations(self):
        payload = run_import_pipeline(PLUGIN, str(PLUGINS), str(FIXTURE / "input.txt"))
        observation, = payload["statement_observations"]
        self.assertEqual(observation["period_start"], "2026-05-11")
        trades, costs = [section["rows"] for section in observation["sections"]]
        self.assertEqual([trade["side"] for trade in trades], ["buy", "buy", "sell"])
        self.assertNotEqual(trades[0]["source_ref"], trades[1]["source_ref"])
        self.assertEqual(trades[2]["remarks"], "D#")
        self.assertEqual(trades[2]["unit_price"], {"amount": 42.18, "currency": "BRL"})
        self.assertEqual(trades[2]["gross_value"], {"amount": 168.72, "currency": "BRL"})
        costs_by_field = {row["field"]: row for row in costs}
        self.assertEqual(costs_by_field["settlement_fee"]["money"], {"amount": 0.18, "currency": "BRL"})
        self.assertEqual(costs_by_field["note_net_settlement"]["reported_settlement_date"], "2026-05-13")
        self.assertEqual(costs_by_field["note_net_settlement"]["money"], {"amount": 198.19, "currency": "BRL"})
        self.assertNotIn("activities", payload)
        serialized = json.dumps(payload)
        self.assertNotIn("84597271", serialized)
        self.assertNotIn("EXEMPLO", serialized)
        self.assertNotIn("input.txt", serialized)

    def test_exposes_unmodeled_market_and_rejects_inconsistent_spot_totals(self):
        with TemporaryDirectory() as workdir:
            mixed_note = Path(workdir) / "mixed.txt"
            original = (FIXTURE / "input.txt").read_text(encoding="utf-8")
            mixed_note.write_text(original.replace("VISTA", "TERMO", 1), encoding="utf-8")
            payload = run_import_pipeline(PLUGIN, str(PLUGINS), str(mixed_note))
            diagnostics = payload["metadata"]["rikdom_import_diagnostics"]
            self.assertEqual(len(diagnostics["unsupported_events"]), 1)
            self.assertEqual(len(payload["statement_observations"][0]["sections"][0]["rows"]), 2)

            price_mismatch = original.replace("366,10", "366,11")
            mixed_note.write_text(price_mismatch, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "do not match the note totals"):
                run_import_pipeline(PLUGIN, str(PLUGINS), str(mixed_note))

    def test_reads_a_trade_header_with_the_remarks_marker_on_a_second_line(self):
        with TemporaryDirectory() as workdir:
            note = Path(workdir) / "wrapped-header.txt"
            original = (FIXTURE / "input.txt").read_text(encoding="utf-8")
            note.write_text(original.replace("Obs. (*)", "Obs.\n    (*)", 1), encoding="utf-8")

            payload = run_import_pipeline(PLUGIN, str(PLUGINS), str(note))

            observation, = payload["statement_observations"]
            trades, costs = [section["rows"] for section in observation["sections"]]
            self.assertEqual([trade["source_ref"] for trade in trades], [
                "page:1:line:12", "page:1:line:13", "page:1:line:14",
            ])
            self.assertEqual(trades[-1]["remarks"], "D#")
            self.assertEqual(costs[-1]["source_ref"], "page:1:line:21")

    def test_rejects_an_additional_pdf_page_in_layout_text(self):
        with TemporaryDirectory() as workdir:
            note = Path(workdir) / "multi-page.txt"
            note.write_bytes((FIXTURE / "input.txt").read_bytes() + b"\f\f")
            with self.assertRaisesRegex(ValueError, "single-page"):
                run_import_pipeline(PLUGIN, str(PLUGINS), str(note))

    @unittest.skipUnless(shutil.which("pdftotext"), "Poppler is required to exercise PDF extraction")
    def test_cli_writes_pdf_evidence_reimports_and_blocks_replacement(self):
        with TemporaryDirectory() as workdir:
            workspace = Path(workdir)
            portfolio_path = workspace / "portfolio.json"
            shutil.copyfile(ROOT / "data-sample" / "portfolio.json", portfolio_path)
            original = json.loads(portfolio_path.read_text())
            pdf = FIXTURE / "synthetic-note.pdf"
            args = [
                "import-statement", "--data-dir", str(workspace),
                "--plugins-dir", str(PLUGINS), "--plugin", PLUGIN, "--input", str(pdf),
            ]
            with redirect_stdout(StringIO()) as stdout:
                self.assertEqual(main([*args, "--dry-run"]), 0)
            preview = json.loads(stdout.getvalue())["dry_run_diff"]["summary"]
            self.assertEqual(preview["statement_observations"], {"create": 1, "update": 0, "noop": 0})
            self.assertEqual(json.loads(portfolio_path.read_text()), original)

            with redirect_stdout(StringIO()) as stdout:
                self.assertEqual(main([*args, "--write"]), 0)
            self.assertEqual(json.loads(stdout.getvalue())["statement_observations"]["inserted"], 1)
            stored = json.loads(portfolio_path.read_text())
            self.assertEqual(stored["holdings"], original["holdings"])
            self.assertEqual(stored.get("activities", []), original.get("activities", []))
            evidence, = stored["statement_observations"]
            self.assertEqual(len(evidence["sections"][0]["rows"]), 3)

            with redirect_stdout(StringIO()) as stdout:
                self.assertEqual(main([*args, "--write"]), 0)
            self.assertEqual(json.loads(stdout.getvalue())["statement_observations"]["skipped"], 1)
            before_replacement = portfolio_path.read_bytes()
            changed_input = [*args[:-1], str(FIXTURE / "input.txt")]
            with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()):
                self.assertEqual(main([*changed_input, "--write"]), 1)
            issues = json.loads(stdout.getvalue())["preflight"]["issues"]
            self.assertEqual(len(issues), 1)
            self.assertEqual(issues[0]["code"], "INVALID_STATEMENT_OBSERVATION")
            self.assertIn("Conflicting statement observation", issues[0]["message"])
            self.assertEqual(portfolio_path.read_bytes(), before_replacement)
