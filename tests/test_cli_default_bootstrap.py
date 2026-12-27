from __future__ import annotations

import io
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from klenodi.cli import main


SAMPLES = Path(__file__).resolve().parents[1] / "data-sample"


class CliDefaultBootstrapTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(tmp.name)
        Path("data-sample").mkdir()
        for filename in ("portfolio.json", "snapshots.jsonl", "fx_rates.jsonl"):
            shutil.copyfile(SAMPLES / filename, Path("data-sample") / filename)

    def test_performance_bootstraps_missing_default_files_from_samples(self) -> None:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            code = main(["performance"])

        self.assertEqual(code, 0)
        for filename in ("portfolio.json", "snapshots.jsonl", "fx_rates.jsonl"):
            with self.subTest(filename=filename):
                self.assertEqual((Path("data") / filename).read_bytes(), (SAMPLES / filename).read_bytes())

    def test_performance_does_not_seed_explicit_missing_inputs(self) -> None:
        stderr = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(stderr):
            code = main([
                "performance", "--portfolio", "custom/portfolio.json",
                "--snapshots", "custom/snapshots.jsonl", "--fx-history", "custom/fx_rates.jsonl",
            ])

        self.assertEqual(code, 1)
        self.assertIn("custom/portfolio.json", stderr.getvalue())
        self.assertFalse(Path("custom").exists())


if __name__ == "__main__":
    unittest.main()
