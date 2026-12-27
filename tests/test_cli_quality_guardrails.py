from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from klenodi.cli import main


class CliQualityGuardrailsTests(unittest.TestCase):
    def test_strict_snapshot_preserves_journal_when_fx_is_missing(self) -> None:
        portfolio = {
            "settings": {"base_currency": "BRL"},
            "asset_type_catalog": [{"id": "stock", "asset_class": "stocks"}],
            "holdings": [
                {
                    "id": "h-us",
                    "asset_type_id": "stock",
                    "market_value": {"amount": 100.0, "currency": "USD"},
                }
            ],
        }

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "portfolio.json").write_text(json.dumps(portfolio))
            snapshots = root / "snapshots.jsonl"
            original = b'{"timestamp":"2026-04-20T00:00:00Z"}\n'
            snapshots.write_bytes(original)
            stderr = io.StringIO()
            with redirect_stderr(stderr), redirect_stdout(io.StringIO()):
                code = main([
                    "snapshot", "--data-dir", str(root), "--strict-quality",
                    "--timestamp", "2026-04-21T10:00:00Z",
                    "--fx-history", str(root / "empty-rates.jsonl"),
                ])
            self.assertEqual(code, 1)
            self.assertIn("strict mode", stderr.getvalue().lower())
            self.assertIn("h-us", stderr.getvalue())
            self.assertEqual(snapshots.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
