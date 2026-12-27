from __future__ import annotations

import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from klenodi.plugin_engine.pipeline import run_import_pipeline

_PLUGIN = "robinhood-csv"
_FIXTURE = Path("plugins") / _PLUGIN / "fixtures" / "activity" / "input.csv"


def _parse(path: Path) -> dict:
    return run_import_pipeline(_PLUGIN, "plugins", str(path))


def _write_csv(path: Path, rows: list[list[str]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        csv.writer(stream).writerows(rows)


class RobinhoodCSVPluginTests(unittest.TestCase):
    def test_preserves_observed_amounts_dates_and_unsupported_events(self) -> None:
        payload = _parse(_FIXTURE)
        activities = payload["activities"]
        buys = [event for event in activities if event["event_type"] == "buy"]
        self.assertEqual(len(buys), 2)
        self.assertEqual(len({buy["id"] for buy in buys}), 2)
        self.assertEqual(buys[0]["quantity"], 1.25)
        self.assertEqual(buys[0]["money"], {"amount": -38.60, "currency": "USD"})
        self.assertEqual(buys[0]["effective_at"], "2026-11-20T00:00:00Z")
        self.assertEqual(buys[0]["metadata"]["reported_settle_date"], "2026-11-23")
        self.assertNotIn("settled_at", buys[0])
        sale = next(event for event in activities if event["event_type"] == "sell")
        self.assertEqual(sale["money"]["amount"], 46.72)
        self.assertNotIn("fees", sale)
        dividend = next(
            event for event in activities if event["event_type"] == "dividend"
        )
        self.assertEqual(
            dividend["metadata"]["rikdom_income"]["amount_basis"], "unknown"
        )
        self.assertEqual(dividend["money"]["amount"], 2.57)
        self.assertNotIn("holdings", payload)
        diagnostics = payload["metadata"]["rikdom_import_diagnostics"]
        self.assertEqual(diagnostics["history_coverage"][0]["status"], "partial")
        self.assertEqual(
            [event["source_event"] for event in diagnostics["unsupported_events"]],
            ["ACH"],
        )
        self.assertNotIn("Synthetic class-A shares", json.dumps(payload))

    def test_accounts_and_suppressed_rows_in_extended_layout(self) -> None:
        with _FIXTURE.open(encoding="utf-8", newline="") as stream:
            columns, sale, interest, *_ = list(csv.reader(stream))
        columns.extend(["Account Type", "Suppressed"])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "extended.csv"
            _write_csv(
                path,
                [
                    columns,
                    sale + ["Individual", "true"],
                    interest + ["", "false"],
                ],
            )
            payload = _parse(path)
            self.assertEqual(
                [event["event_type"] for event in payload["activities"]], ["interest"]
            )
            diagnostics = payload["metadata"]["rikdom_import_diagnostics"]
            self.assertEqual(
                diagnostics["unsupported_events"][0]["source_event"], "SELL"
            )

            _write_csv(
                path,
                [
                    columns,
                    sale + ["Individual", "false"],
                    interest + ["Roth IRA", "false"],
                ],
            )
            with self.assertRaisesRegex(ValueError, "individual brokerage"):
                _parse(path)

    def test_rejects_single_account_report_outside_individual_brokerage(self) -> None:
        with _FIXTURE.open(encoding="utf-8", newline="") as stream:
            columns, sale, interest, *_ = list(csv.reader(stream))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "outside-brokerage.csv"
            for account_type in ("Roth IRA", "Traditional IRA", "Unrecognized"):
                with self.subTest(account_type=account_type):
                    _write_csv(
                        path,
                        [
                            columns + ["Account Type"],
                            sale + [account_type],
                            interest + [account_type],
                        ],
                    )
                    with self.assertRaisesRegex(ValueError, "individual brokerage"):
                        _parse(path)

    def test_buy_and_sell_option_markers_require_review(self) -> None:
        with _FIXTURE.open(encoding="utf-8", newline="") as stream:
            columns = next(csv.reader(stream))
        dates = ["11/25/2026", "11/25/2026", "11/27/2026"]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "trades.csv"
            _write_csv(
                path,
                [
                    columns,
                    dates
                    + ["ZZXT", "ZZXT 1/9/2027 Call $30.00", "Sell", "1", "$1", "$100"],
                    dates
                    + [
                        "ZZXT",
                        "ZZXT 11/26/2026 Put $31.00",
                        "Buy",
                        "1",
                        "$1",
                        "($100)",
                    ],
                    dates + ["ZZXT270109C00030000", "", "Sell", "1", "$1", "$100"],
                    dates
                    + [
                        "ZZXT",
                        "Synthetic Covered Call ETF",
                        "Buy",
                        "1",
                        "$30",
                        "($30)",
                    ],
                    dates
                    + ["ZZXT", "Synthetic PutWrite ETF", "Sell", "1", "$31", "$31"],
                ],
            )
            payload = _parse(path)

        self.assertCountEqual(
            [
                (row["event_type"], row["money"]["amount"])
                for row in payload["activities"]
            ],
            [("buy", -30), ("sell", 31)],
        )
        diagnostics = payload["metadata"]["rikdom_import_diagnostics"]
        self.assertEqual(diagnostics["history_coverage"][0]["status"], "partial")
        self.assertCountEqual(
            [row["source_event"] for row in diagnostics["unsupported_events"]],
            ["SELL", "BUY", "SELL"],
        )
        for event in diagnostics["unsupported_events"]:
            self.assertTrue(event["affects_cash"])
            self.assertTrue(event["affects_quantity"])
        self.assertNotIn("ZZXT 1/9/2027 Call $30.00", json.dumps(payload))

    def test_same_day_trades_keep_distinct_occurrences_when_reordered(self) -> None:
        with _FIXTURE.open(encoding="utf-8", newline="") as stream:
            columns, sale, *_ = list(csv.reader(stream))
        another_sale = sale.copy()
        another_sale[columns.index("Quantity")] = "2"
        another_sale[columns.index("Amount")] = "$74.80"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "same-day.csv"
            _write_csv(path, [columns, sale, another_sale])
            payload = _parse(path)
            trades = payload["activities"]
            self.assertEqual(len({trade["id"] for trade in trades}), 2)
            self.assertEqual({trade["quantity"] for trade in trades}, {1.25, 2.0})

            _write_csv(path, [columns, another_sale, sale])
            self.assertEqual(_parse(path), payload)

    def test_cli_preview_reimports_and_blocks_overlap(self) -> None:
        with _FIXTURE.open(encoding="utf-8", newline="") as stream:
            columns, *rows, footer = list(csv.reader(stream))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            portfolio = root / "portfolio.json"
            portfolio.write_bytes(Path("tests/fixtures/portfolio.json").read_bytes())
            original = portfolio.read_bytes()

            def run(path: Path, mode: str) -> tuple[int, dict]:
                result = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "klenodi",
                        "import-statement",
                        "--portfolio",
                        str(portfolio),
                        "--plugin",
                        _PLUGIN,
                        "--input",
                        str(path),
                        "--plugins-dir",
                        "plugins",
                        mode,
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertTrue(result.stdout, result.stderr)
                return result.returncode, json.loads(result.stdout)

            code, preview = run(_FIXTURE, "--dry-run")
            self.assertEqual(code, 0)
            self.assertEqual(preview["activities"]["inserted"], 5)
            self.assertEqual(portfolio.read_bytes(), original)

            code, first = run(_FIXTURE, "--write")
            self.assertEqual(code, 0)
            self.assertEqual(first["activities"]["inserted"], 5)
            written = portfolio.read_bytes()

            reordered = root / "reordered.csv"
            _write_csv(reordered, [columns, *reversed(rows), footer])
            self.assertEqual(_parse(reordered), _parse(_FIXTURE))
            code, repeated = run(reordered, "--write")
            self.assertEqual(code, 0)
            self.assertEqual(
                repeated["activities"], {"inserted": 0, "updated": 0, "skipped": 5}
            )
            self.assertEqual(portfolio.read_bytes(), written)

            amended_amount = rows[0].copy()
            amended_amount[columns.index("Amount")] = "$46.71"
            amended_quantity = rows[0].copy()
            amended_quantity[columns.index("Quantity")] = "1.26"
            for name, overlap in (
                ("overlap", rows[:2]),
                ("amended-amount", [amended_amount]),
                ("amended-quantity", [amended_quantity]),
            ):
                with self.subTest(name=name):
                    path = root / f"{name}.csv"
                    _write_csv(path, [columns, *overlap, footer])
                    code, blocked = run(path, "--write")
                    self.assertEqual(code, 1)
                    self.assertIn(
                        "AMBIGUOUS_IMPORT_IDENTITY",
                        {issue["code"] for issue in blocked["preflight"]["issues"]},
                    )
                    self.assertEqual(portfolio.read_bytes(), written)


if __name__ == "__main__":
    unittest.main()
