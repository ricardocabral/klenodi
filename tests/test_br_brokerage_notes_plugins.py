from contextlib import redirect_stderr, redirect_stdout
import hashlib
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
BROKERS = {
    "xp": ("2026-03-26", (56.16, 56.16, 259.77), 0.14, 146.75, "C", "2026-03-30"),
    "nubank": ("2026-04-14", (497.33,), 0.16, 497.52, "D", "2026-04-16"),
    "inter": ("2026-05-07", (451.08, 112.36), 0.22, 339.02, "D", "2026-05-11"),
    "rico": ("2026-06-23", (388, 651.06), 0.20, 261.87, "C", "2026-06-25"),
}


def fixture(broker, filename):
    return PLUGINS / f"{broker}-brokerage-notes" / "fixtures" / "spot-note" / filename


def import_note(broker, path):
    return run_import_pipeline(f"{broker}-brokerage-notes", str(PLUGINS), str(path))


def cli_result(arguments):
    with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()):
        status = main(arguments)
    return status, json.loads(stdout.getvalue())


class BrazilianBrokerageNotesTests(unittest.TestCase):
    def test_records_trades_and_financial_evidence_without_account_details(self):
        for broker, (date, gross, fee, net, direction, settlement) in BROKERS.items():
            with self.subTest(broker=broker):
                source = fixture(broker, "input.txt")
                result = import_note(broker, source)
                observation, = result["statement_observations"]
                trades, finance = [section["rows"] for section in observation["sections"]]
                self.assertEqual(observation["period_start"], date)
                self.assertEqual(observation["period_end"], date)
                self.assertEqual(tuple(row["gross_value"]["amount"] for row in trades), gross)
                self.assertEqual(len({row["source_ref"] for row in trades}), len(gross))
                finance_by_field = {row["field"]: row for row in finance}
                self.assertEqual(finance_by_field["settlement_fee"]["money"], {"amount": fee, "currency": "BRL"})
                self.assertEqual(finance_by_field["note_net_settlement"]["money"], {"amount": net, "currency": "BRL"})
                self.assertEqual(finance_by_field["note_net_settlement"]["debit_credit"], direction)
                self.assertEqual(finance_by_field["note_net_settlement"]["reported_settlement_date"], settlement)
                self.assertEqual(observation["source"]["sha256"], hashlib.sha256(source.read_bytes()).hexdigest())
                self.assertEqual(observation["source"]["page_count"], 1)
                self.assertEqual(observation["source"]["path"], "[redacted]")
                self.assertNotIn("activities", result)
                holder_id = next(line.split()[0] for line in source.read_text().splitlines() if "EXEMPLO SEM TITULAR" in line)
                self.assertNotIn(holder_id, json.dumps(result))
                self.assertNotIn("TITULAR", json.dumps(result))

                if broker == "xp":
                    tax = finance_by_field["withheld_income_tax"]
                    self.assertEqual(tax["reported_tax_base"], {"amount": 259.77, "currency": "BRL"})
                    self.assertEqual(tax["money"], {"amount": 0.01, "currency": "BRL"})
                if broker == "nubank":
                    self.assertEqual(trades[0]["market"], "fractional")
                    self.assertEqual(trades[0]["quantity"], 41)
                if broker == "rico":
                    self.assertEqual(trades[0]["unit_price"], {"amount": 3.104, "currency": "BRL"})
                    self.assertEqual(trades[1]["remarks"], "D#")

    def test_rejects_notes_for_other_brokers(self):
        for broker in BROKERS:
            for other_broker in BROKERS:
                if other_broker == broker:
                    continue
                with self.subTest(broker=broker, document=other_broker):
                    with self.assertRaisesRegex(ValueError, "Broker header does not identify"):
                        import_note(broker, fixture(other_broker, "input.txt"))

    def test_rejects_inconsistent_or_unrecognized_rows_without_partial_import(self):
        original = fixture("xp", "input.txt").read_text()
        variants = {
            "XP INVESTIMENTOS": ("XP INVESTIMENTOS\nRICO CORRETORA", "Broker header does not identify"),
            "1-BOVESPA": ("8-BMF", "Unsupported Bovespa execution"),
            "56,16": ("56,17", "Unreconciled Bovespa execution"),
            "112,32": ("112,33", "spot executions do not match"),
            "147,45": ("147,46", "gross trade balance does not match"),
            "146,75": ("---", "Missing net settlement amount"),
            "Taxa Operacional": ("Taxa desconhecida", "Unsupported financial line"),
            "Taxa de Registro": ("Estorno de corretagem", "Unsupported financial line"),
            "D - Day Trade": (" " * 80 + "Tarifa extra  2,00 D\nD - Day Trade", "Unsupported financial line"),
            "30/03/2026": ("25/03/2026", "settlement date precedes"),
        }
        with TemporaryDirectory() as workdir:
            path = Path(workdir) / "note.txt"
            for previous, (changed, error) in variants.items():
                with self.subTest(previous=previous):
                    self.assertIn(previous, original)
                    path.write_text(original.replace(previous, changed, 1), encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, error):
                        import_note("xp", path)

    @unittest.skipUnless(shutil.which("pdftotext"), "PDF extraction requires Poppler")
    def test_pdf_preview_write_replay_and_changed_bytes_for_each_broker(self):
        for broker in BROKERS:
            with self.subTest(broker=broker), TemporaryDirectory() as workdir:
                portfolio = Path(workdir) / "portfolio.json"
                shutil.copyfile(ROOT / "data-sample" / "portfolio.json", portfolio)
                before = portfolio.read_bytes()
                pdf = fixture(broker, "synthetic-note.pdf")
                arguments = [
                    "import-statement", "--data-dir", workdir, "--plugins-dir", str(PLUGINS),
                    "--plugin", f"{broker}-brokerage-notes", "--input", str(pdf),
                ]
                status, preview = cli_result([*arguments, "--dry-run"])
                self.assertEqual(status, 0)
                self.assertEqual(preview["dry_run_diff"]["summary"]["statement_observations"], {
                    "create": 1, "update": 0, "noop": 0,
                })
                self.assertEqual(portfolio.read_bytes(), before)

                status, write = cli_result([*arguments, "--write"])
                self.assertEqual(status, 0)
                self.assertEqual(write["statement_observations"]["inserted"], 1)
                saved = json.loads(portfolio.read_text())
                evidence, = saved["statement_observations"]
                self.assertEqual(evidence["source"]["sha256"], hashlib.sha256(pdf.read_bytes()).hexdigest())
                self.assertEqual(len(evidence["sections"][0]["rows"]), len(BROKERS[broker][1]))
                self.assertEqual(saved["holdings"], json.loads(before)["holdings"])
                self.assertEqual(saved.get("activities", []), json.loads(before).get("activities", []))

                status, replay = cli_result([*arguments, "--write"])
                self.assertEqual(status, 0)
                self.assertEqual(replay["statement_observations"]["skipped"], 1)
                after = portfolio.read_bytes()

                text_file = fixture(broker, "input.txt")
                status, conflict = cli_result([*arguments[:-1], str(text_file), "--write"])
                self.assertEqual(status, 1)
                issue, = conflict["preflight"]["issues"]
                self.assertEqual(issue["code"], "INVALID_STATEMENT_OBSERVATION")
                self.assertIn("Conflicting statement observation", issue["message"])
                self.assertEqual(portfolio.read_bytes(), after)
