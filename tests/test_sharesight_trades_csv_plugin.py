from __future__ import annotations

import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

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
        self.assertEqual(sale["metadata"]["sharesight_market"], "NASDAQ")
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
