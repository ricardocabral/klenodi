from __future__ import annotations

import csv
import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from klenodi.cli import main
from klenodi.import_preflight import identity_conflicts
from klenodi.plugin_engine.pipeline import run_import_pipeline


FIXTURE = Path("plugins/fidelity/fixtures/activity-history/input.csv")
GENERIC_COLUMNS = [
    "Run Date", "Action", "Symbol", "Security Description", "Security Type",
    "Exchange Quantity", "Exchange Currency", "Currency", "Price", "Quantity",
    "Exchange Rate", "Commission", "Fees", "Amount", "Cash Balance", "Settlement Date",
]


def _write_rows(path: Path, columns: list[str], rows: list[list[str]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(columns)
        writer.writerows(rows)


def _import_csv(path: Path) -> dict:
    return run_import_pipeline("fidelity", "plugins", str(path))


class FidelityHistoryTests(unittest.TestCase):
    def test_generic_layout_preserves_signed_cash_and_does_not_infer_a_balance(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "history.csv"
            _write_rows(
                path, GENERIC_COLUMNS,
                [
                    [
                        "03/18/2026", "YOU SOLD EXAMPLE EQUITY", "XDEM", "Example Equity",
                        "Cash", "0", "", "USD", "10", "-2", "0", "", "0.50",
                        "$19.50", "101.45", "03/19/2026",
                    ],
                    [
                        "03/21/2026", "INTEREST EARNED", "", "Interest adjustment",
                        "Cash", "0", "", "USD", "", "", "0", "", "($0.15)",
                        "-$0.88", "100.57", "",
                    ],
                    [
                        "03/24/2026", "ELECTRONIC FUNDS TRANSFER RECEIVED (Cash)", "",
                        "Bank transfer", "Cash", "0", "", "USD", "", "0", "0",
                        "", "", "2,001.50", "2,102.07", "",
                    ],
                ],
            )
            result = _import_csv(path)

        self.assertFalse(result.get("holdings"))
        sale, interest, transfer = result["activities"]
        self.assertEqual(sale["quantity"], 2)
        self.assertEqual(sale["money"], {"amount": 20.0, "currency": "USD"})
        self.assertEqual(sale["fees"], {"amount": 0.5, "currency": "USD"})
        self.assertEqual(sale["metadata"]["reported_cash_amount"], 19.5)
        self.assertEqual(sale["metadata"]["reported_settlement_date"], "2026-03-19")
        self.assertEqual(interest["event_type"], "interest")
        self.assertEqual(interest["money"], {"amount": -0.88, "currency": "USD"})
        self.assertEqual(interest["fees"], {"amount": -0.15, "currency": "USD"})
        self.assertEqual(transfer["event_type"], "transfer_in")
        self.assertEqual(transfer["money"], {"amount": 2001.5, "currency": "USD"})
        coverage = result["metadata"]["rikdom_import_diagnostics"]["history_coverage"][0]
        self.assertEqual(coverage["status"], "unknown")
        self.assertIn("account_id_not_reported", coverage["reasons"])

    def test_reported_account_numbers_keep_identical_payments_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "history.csv"
            columns = ["Run Date", "Account Number", "Action", "Symbol", "Description", "Quantity", "Amount ($)"]
            dividend = ["DIVIDEND RECEIVED", "XDEM", "Example Equity", "", "9.25"]
            _write_rows(path, columns, [
                ["03/12/2026", "Z408570126", *dividend],
                ["03/12/2026", "Z759230816", *dividend],
            ])
            activities = _import_csv(path)["activities"]

        self.assertEqual(len({a["id"] for a in activities}), 2)
        self.assertEqual(
            {a["metadata"]["rikdom_source_identity"]["scope"] for a in activities},
            {"fidelity:history:account:Z408570126", "fidelity:history:account:Z759230816"},
        )

    def test_malformed_activity_row_fails_with_line_number(self):
        columns = ["Run Date", "Action", "Symbol", "Description", "Quantity", "Amount ($)"]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "history.csv"
            for trailing, error in (
                (["not money"], "invalid amount at line 2"),
                ([], "Malformed Fidelity History CSV at line 2"),
            ):
                with self.subTest(error=error):
                    _write_rows(path, columns, [
                        ["03/12/2026", "DIVIDEND RECEIVED", "XDEM", "Example Equity", "", *trailing]
                    ])
                    with self.assertRaisesRegex(ValueError, error):
                        _import_csv(path)

    def test_reject_malformed_fallback_signature(self):
        for invalid in ("", "  ", 5, None):
            with self.subTest(invalid=invalid):
                imported = _import_csv(FIXTURE)
                identity = imported["activities"][0]["metadata"]["rikdom_source_identity"]
                identity["unscoped_signature"] = invalid
                self.assertIn("Invalid source identity", " ".join(identity_conflicts({}, imported)))

    def test_account_scope_change_blocks_possible_duplicate_in_both_directions(self):
        columns = ["Run Date", "Action", "Symbol", "Description", "Quantity", "Amount ($)"]
        row = ["03/12/2026", "DIVIDEND RECEIVED", "XDEM", "Demo", "", "9.25"]
        for first, second in ((None, "X123"), ("X123", None), ("X123", "X321")):
            with self.subTest(first=first, second=second), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                portfolio = root / "portfolio.json"
                shutil.copy("data-sample/portfolio.json", portfolio)
                source = root / "activity.csv"
                for account in (first, second):
                    _write_rows(source, columns + (["Account Number"] if account else []),
                                [row + ([account] if account else [])])
                    before = portfolio.read_bytes()
                    with redirect_stdout(io.StringIO()) as output, redirect_stderr(io.StringIO()):
                        status = main([
                            "import-statement", "--data-dir", tmp, "--out-root", str(root / "out"),
                            "--plugins-dir", "plugins", "--plugin", "fidelity",
                            "--input", str(source), "--write",
                        ])
                    if account == first or (first and second):
                        self.assertEqual(status, 0)
                        self.assertEqual(json.loads(output.getvalue())["activities"]["inserted"], 1)
                    else:
                        self.assertEqual(status, 1)
                        self.assertIn("AMBIGUOUS_IMPORT_IDENTITY", output.getvalue())
                        self.assertEqual(portfolio.read_bytes(), before)

    def test_cli_keeps_both_dividends_and_blocks_ambiguous_overlap(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            portfolio = root / "portfolio.json"
            shutil.copy("data-sample/portfolio.json", portfolio)
            original = portfolio.read_bytes()
            with FIXTURE.open(newline="", encoding="utf-8") as stream:
                rows = list(csv.reader(stream))
            columns = rows[1]
            reordered = root / "reordered.csv"
            _write_rows(reordered, columns, list(reversed(rows[2:8])))

            def run(source: Path, flag: str = "--write") -> tuple[int, dict]:
                output, errors = io.StringIO(), io.StringIO()
                with redirect_stdout(output), redirect_stderr(errors):
                    status = main([
                        "import-statement", "--data-dir", str(root), "--out-root", str(root / "out"),
                        "--plugins-dir", "plugins", "--plugin", "fidelity",
                        "--input", str(source), flag,
                    ])
                self.assertTrue(output.getvalue(), errors.getvalue())
                return status, json.loads(output.getvalue())

            status, preview = run(FIXTURE, "--dry-run")
            self.assertEqual(status, 0)
            self.assertEqual(preview["activities"]["inserted"], 5)
            self.assertEqual(preview["holdings"]["inserted"], 0)
            self.assertEqual(portfolio.read_bytes(), original)
            diagnostics = preview["import_diagnostics"]
            self.assertEqual(diagnostics["history_coverage"][0]["status"], "partial")
            self.assertEqual(
                [event["reason"] for event in diagnostics["unsupported_events"]],
                ["option_contract_requires_review"],
            )

            status, first = run(FIXTURE)
            self.assertEqual(status, 0)
            self.assertEqual(first["activities"]["inserted"], 5)
            status, repeated = run(reordered)
            self.assertEqual(status, 0)
            self.assertEqual(repeated["activities"], {"inserted": 0, "updated": 0, "skipped": 5})
            saved = portfolio.read_bytes()
            activities = json.loads(saved)["activities"]
            fidelity = [a for a in activities if a["source_system"] == "fidelity"]
            buy = next(a for a in fidelity if a["effective_at"] == "2026-03-05T00:00:00Z")
            self.assertEqual(buy["money"], {"amount": -100.0, "currency": "USD"})
            self.assertEqual(buy["fees"], {"amount": 0.30, "currency": "USD"})
            self.assertEqual(buy["metadata"]["reported_cash_amount"], -100.30)
            dividends = [a for a in fidelity if a["event_type"] == "dividend"]
            self.assertEqual([a["money"]["amount"] for a in dividends], [9.25, 9.25])
            self.assertEqual(len({a["id"] for a in dividends}), 2)

            log = root / "import_log.jsonl"
            log_before = log.read_bytes()
            overlap = root / "overlap.csv"
            _write_rows(overlap, columns, [rows[3]])
            status, blocked = run(overlap)
            self.assertNotEqual(status, 0)
            self.assertIn(
                "AMBIGUOUS_IMPORT_IDENTITY",
                {issue["code"] for issue in blocked["preflight"]["issues"]},
            )
            self.assertEqual(portfolio.read_bytes(), saved)
            self.assertEqual(log.read_bytes(), log_before)


if __name__ == "__main__":
    unittest.main()
