from __future__ import annotations

import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from klenodi.instrument_performance import compute_instrument_performance
from klenodi.plugin_engine.pipeline import run_import_pipeline

_PLUGIN = "sharesight-trades-csv"
_FIXTURE = Path("plugins") / _PLUGIN / "fixtures" / "trades" / "input.csv"


def _parse(path: Path) -> dict:
    return run_import_pipeline(_PLUGIN, "plugins", str(path))


def _run(path: Path, portfolio: Path, mode: str) -> tuple[int, dict]:
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "klenodi",
            "import-statement",
            "--portfolio",
            str(portfolio),
            "--out-root",
            str(portfolio.parent / "out"),
            "--plugins-dir",
            "plugins",
            "--plugin",
            _PLUGIN,
            "--input",
            str(path),
            mode,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if not result.stdout:
        raise AssertionError(result.stderr)
    return result.returncode, json.loads(result.stdout)


class SharesightTradesCSVTests(unittest.TestCase):
    def test_sale_consideration_uses_original_currency_and_fee_is_separate(
        self,
    ) -> None:
        payload = _parse(_FIXTURE)
        sale = next(row for row in payload["activities"] if row["event_type"] == "sell")
        self.assertEqual(sale["quantity"], 1.5)
        self.assertEqual(sale["money"], {"amount": 37.02, "currency": "USD"})
        self.assertEqual(sale["fees"], {"amount": 0.75, "currency": "USD"})
        self.assertEqual(
            sale["instrument"],
            {"reported_ticker": "QZZZ", "sharesight_market": "NASDAQ"},
        )
        self.assertEqual(sale["effective_at"], "2025-11-18T00:00:00Z")
        diagnostics = payload["metadata"]["rikdom_import_diagnostics"]
        self.assertEqual(diagnostics["history_coverage"][0]["status"], "partial")
        self.assertEqual(
            [row["source_event"] for row in diagnostics["unsupported_events"]],
            ["Split"],
        )
        self.assertNotIn("holdings", payload)

    def test_explicit_fee_currency_and_iso_date(self) -> None:
        header = (
            "Market Code,Code,Type,Date,Qty,Price,Instrument Currency,Brokerage,"
            "Brokerage Currency,Exch. Rate,Value\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "new-labels.csv"
            file.write_text(
                header + "NASDAQ,QZZZ,Buy,2025-10-12,2.5,16,USD,3,AUD,1.3,31\n"
            )
            event = _parse(file)["activities"][0]
            self.assertEqual(event["money"], {"amount": 40.0, "currency": "USD"})
            self.assertEqual(event["fees"], {"amount": 3.0, "currency": "AUD"})

            file.write_text(
                header + "NASDAQ,QZZZ,Buy,12/10/2025,2.5,16,USD,3,AUD,1.3,31\n"
            )
            with self.assertRaisesRegex(ValueError, "YYYY-MM-DD"):
                _parse(file)
            file.write_text(
                header + "NASDAQ,QZZZ,Buy,2025-10-12,2.5,16,USD,3,,1.3,31\n"
            )
            with self.assertRaisesRegex(
                ValueError, "explicit three-letter Sharesight brokerage currency"
            ):
                _parse(file)

    def test_reported_ticker_does_not_link_an_unverified_holding(self) -> None:
        portfolio = json.loads(Path("data-sample/portfolio.json").read_text())
        portfolio["holdings"] = [
            {
                **portfolio["holdings"][0],
                "id": "other-venue",
                "identifiers": {"ticker": "QZZZ", "exchange": "NYSE"},
                "quantity": 3,
                "market_value": {"amount": 100, "currency": "USD"},
                "as_of": "2026-01-01T00:00:00Z",
                "extensions": {
                    "rikdom_instrument_history": {
                        "status": "complete",
                        "from": "2025-01-01",
                        "through": "2026-01-01",
                    }
                },
            }
        ]
        portfolio["activities"] = _parse(_FIXTURE)["activities"]
        result = compute_instrument_performance(portfolio, "other-venue")
        self.assertEqual(result["observed_buy_outflows"], 0)
        self.assertEqual(result["observed_sell_inflows"], 0)
        self.assertIsNone(result["xirr_pct"])

    def test_stock_activity_marker_inside_comment_requires_review(self) -> None:
        with _FIXTURE.open(newline="", encoding="utf-8") as stream:
            rows = list(csv.reader(stream))
        rows[3][-1] = "RSU vest - Stock Activity"
        second_split = rows[-3].copy()
        second_split[1] = "RZZZ"
        second_split[4] = "2025-11-21"
        rows.insert(-2, second_split)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "grant.csv"
            with path.open("w", encoding="utf-8", newline="") as stream:
                csv.writer(stream).writerows(rows)
            payload = _parse(path)
        self.assertEqual(len(payload["activities"]), 3)
        unsupported = payload["metadata"]["rikdom_import_diagnostics"][
            "unsupported_events"
        ]
        grant = next(row for row in unsupported if row["source_event"] == "Buy")
        self.assertEqual(
            grant["reason"], "The reported stock activity needs grant or award evidence"
        )
        split_refs = [
            row["source_ref"] for row in unsupported if row["source_event"] == "Split"
        ]
        self.assertEqual(len(split_refs), 2)
        self.assertTrue(any("2025-11-20:NASDAQ:QZZZ" in ref for ref in split_refs))
        self.assertTrue(any("2025-11-21:NASDAQ:RZZZ" in ref for ref in split_refs))

    def test_end_to_end_reordered_replay_and_different_same_day_file(self) -> None:
        with _FIXTURE.open(newline="", encoding="utf-8") as stream:
            title, blank, columns, *rows, final_blank, footer = list(csv.reader(stream))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            portfolio = root / "portfolio.json"
            original = Path("data-sample/portfolio.json").read_bytes()
            portfolio.write_bytes(original)

            code, preview = _run(_FIXTURE, portfolio, "--dry-run")
            self.assertEqual(code, 0)
            self.assertEqual(preview["activities"]["inserted"], 4)
            self.assertEqual(portfolio.read_bytes(), original)
            self.assertEqual(_run(_FIXTURE, portfolio, "--write")[0], 0)
            written = portfolio.read_bytes()

            reordered = root / "reordered.csv"
            with reordered.open("w", encoding="utf-8-sig", newline="") as stream:
                csv.writer(stream).writerows(
                    [title, blank, columns, *reversed(rows), final_blank, footer]
                )
            code, repeated = _run(reordered, portfolio, "--write")
            self.assertEqual(code, 0)
            self.assertEqual(
                repeated["activities"], {"inserted": 0, "updated": 0, "skipped": 4}
            )
            self.assertEqual(portfolio.read_bytes(), written)

            overlap = root / "overlap.csv"
            edited = rows[0].copy()
            edited[1] = "QZZY"
            with overlap.open("w", encoding="utf-8", newline="") as stream:
                csv.writer(stream).writerows(
                    [title, blank, columns, edited, final_blank, footer]
                )
            code, blocked = _run(overlap, portfolio, "--write")
            self.assertEqual(code, 1)
            self.assertIn(
                "AMBIGUOUS_IMPORT_IDENTITY",
                {issue["code"] for issue in blocked["preflight"]["issues"]},
            )
            self.assertEqual(portfolio.read_bytes(), written)


if __name__ == "__main__":
    unittest.main()
