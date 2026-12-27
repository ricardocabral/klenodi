from __future__ import annotations

import io
import json
import unittest
from argparse import Namespace
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from klenodi.cli import cmd_import_statement, main
from klenodi.plugin_engine.errors import PluginEngineError


class CliImportStatementTests(unittest.TestCase):
    def test_cli_previews_import_without_changing_portfolio_or_journal(self) -> None:
        for flags in ([], ["--write", "--dry-run"]):
            with self.subTest(flags=flags), TemporaryDirectory() as tmp:
                root = Path(tmp)
                portfolio = root / "portfolio.json"
                original = Path("tests/fixtures/portfolio.json").read_bytes()
                portfolio.write_bytes(original)
                journal = root / "import_log.jsonl"
                stdout = io.StringIO()
                with redirect_stdout(stdout):
                    code = main([
                        "import-statement", "--portfolio", str(portfolio), "--plugin", "csv-generic",
                        "--plugins-dir", "plugins", "--input", "tests/fixtures/sample_statement.csv",
                        "--import-log", str(journal), "--import-run-id", "run-test",
                        "--ingested-at", "2026-04-20T00:00:00Z", *flags,
                    ])

                self.assertEqual(code, 0)
                payload = json.loads(stdout.getvalue())
                self.assertEqual(payload["holdings"], {"inserted": 2, "updated": 0, "skipped": 0})
                self.assertEqual(payload["activities"], {"inserted": 3, "updated": 0, "skipped": 0})
                self.assertEqual(payload["import_run_id"], "run-test")
                self.assertEqual(payload["ingested_at"], "2026-04-20T00:00:00Z")
                self.assertEqual(payload["source_system"], "csv-generic")
                self.assertEqual(payload["write_requested"], bool(flags))
                self.assertEqual(payload["dry_run"], bool(flags))
                self.assertFalse(payload["write"])
                self.assertTrue(payload["preflight"]["ok"])
                self.assertEqual(payload["dry_run_diff"]["summary"]["holdings"]["create"], 2)
                self.assertEqual(payload["dry_run_diff"]["summary"]["activities"]["create"], 3)
                self.assertEqual(portfolio.read_bytes(), original)
                self.assertFalse(journal.exists())

    def test_cmd_import_statement_returns_error_for_pipeline_failure(self) -> None:
        args = Namespace(
            portfolio="tests/fixtures/portfolio.json",
            plugin="csv-generic",
            input="tests/fixtures/sample_statement.csv",
            plugins_dir="plugins",
            write=False,
            dry_run=False,
            import_log=None,
            import_run_id="run-test",
            ingested_at="2026-04-20T00:00:00Z",
        )
        with (
            mock.patch("klenodi.cli.load_json", return_value={"holdings": [], "activities": []}),
            mock.patch(
                "klenodi.cli.run_import_pipeline",
                side_effect=PluginEngineError("plugin boom"),
            ),
        ):
            stderr = io.StringIO()
            with redirect_stderr(stderr):
                code = cmd_import_statement(args)

        self.assertEqual(code, 1)
        self.assertIn("Import failed: plugin boom", stderr.getvalue())

    def test_cmd_import_statement_returns_error_for_unexpected_pipeline_exception(self) -> None:
        args = Namespace(
            portfolio="tests/fixtures/portfolio.json",
            plugin="csv-generic",
            input="tests/fixtures/sample_statement.csv",
            plugins_dir="plugins",
            write=False,
            dry_run=False,
            import_log=None,
            import_run_id="run-test",
            ingested_at="2026-04-20T00:00:00Z",
        )
        with (
            mock.patch("klenodi.cli.load_json", return_value={"holdings": [], "activities": []}),
            mock.patch(
                "klenodi.cli.run_import_pipeline",
                side_effect=RuntimeError("runtime boom"),
            ),
        ):
            stderr = io.StringIO()
            with redirect_stderr(stderr):
                code = cmd_import_statement(args)

        self.assertEqual(code, 1)
        self.assertIn("Import failed: runtime boom", stderr.getvalue())

    def test_cmd_import_statement_rejects_invalid_imported_activity(self) -> None:
        args = Namespace(
            portfolio="tests/fixtures/portfolio.json",
            plugin="csv-generic",
            input="tests/fixtures/sample_statement.csv",
            plugins_dir="plugins",
            write=False,
            dry_run=False,
            import_log=None,
            import_run_id="run-test",
            ingested_at="2026-04-20T00:00:00Z",
        )
        imported = {
            "holdings": [],
            "activities": [
                {
                    "id": "a1",
                    "effective_at": "2026-02-13T00:00:00Z",
                }
            ],
        }
        with (
            mock.patch("klenodi.cli.load_json", return_value={"holdings": [], "activities": []}),
            mock.patch("klenodi.cli.run_import_pipeline", return_value=imported),
        ):
            stderr = io.StringIO()
            with redirect_stderr(stderr):
                code = cmd_import_statement(args)

        self.assertEqual(code, 1)
        self.assertIn("preflight validation found", stderr.getvalue())

    def test_cmd_import_statement_auto_syncs_asset_type_catalog_from_plugins(self) -> None:
        args = Namespace(
            portfolio="tests/fixtures/portfolio.json",
            plugin="csv-generic",
            input="tests/fixtures/sample_statement.csv",
            plugins_dir="plugins",
            write=False,
            dry_run=False,
            import_log=None,
            import_run_id="run-test",
            ingested_at="2026-04-20T00:00:00Z",
        )
        imported = {
            "holdings": [
                {
                    "id": "new-cdb",
                    "asset_type_id": "cdb",
                    "label": "CDB Test",
                    "market_value": {"amount": 1000.0, "currency": "BRL"},
                }
            ],
            "activities": [],
        }

        with (
            mock.patch(
                "klenodi.cli.load_json",
                return_value={
                    "asset_type_catalog": [{"id": "stock", "asset_class": "stocks"}],
                    "holdings": [],
                    "activities": [],
                },
            ),
            mock.patch(
                "klenodi.cli.build_asset_type_catalog_with_warnings",
                return_value=([{"id": "cdb", "asset_class": "debt"}], []),
            ),
            mock.patch("klenodi.cli.run_import_pipeline", return_value=imported),
        ):
            stdout = io.StringIO()
            with redirect_stdout(stdout):
                code = cmd_import_statement(args)

        self.assertEqual(code, 0)
        payload = json.loads(stdout.getvalue())
        self.assertEqual(payload["catalog_sync"], {"added": 1, "total": 2})
        self.assertTrue(payload["preflight"]["ok"])

    def test_cmd_import_statement_catalog_sync_partial_failure_still_applies_successful_entries(self) -> None:
        args = Namespace(
            portfolio="tests/fixtures/portfolio.json",
            plugin="csv-generic",
            input="tests/fixtures/sample_statement.csv",
            plugins_dir="plugins",
            write=False,
            dry_run=False,
            import_log=None,
            import_run_id="run-test",
            ingested_at="2026-04-20T00:00:00Z",
        )
        imported = {
            "holdings": [
                {
                    "id": "new-aapl",
                    "asset_type_id": "stock",
                    "label": "Apple Inc.",
                    "market_value": {"amount": 1000.0, "currency": "USD"},
                }
            ],
            "activities": [],
        }

        with (
            mock.patch(
                "klenodi.cli.load_json",
                return_value={
                    "asset_type_catalog": [{"id": "stock", "asset_class": "stocks"}],
                    "holdings": [],
                    "activities": [],
                },
            ),
            mock.patch(
                "klenodi.cli.build_asset_type_catalog_with_warnings",
                return_value=(
                    [{"id": "cdb", "asset_class": "debt"}],
                    ["Skipping catalog plugin 'broken-plugin': hook error (boom)"],
                ),
            ),
            mock.patch("klenodi.cli.run_import_pipeline", return_value=imported),
        ):
            stdout = io.StringIO()
            stderr = io.StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                code = cmd_import_statement(args)

        self.assertEqual(code, 0)
        self.assertIn("Warning: Skipping catalog plugin 'broken-plugin': hook error (boom)", stderr.getvalue())
        payload = json.loads(stdout.getvalue())
        self.assertEqual(payload["catalog_sync"], {"added": 1, "total": 2})

    def test_cmd_import_statement_catalog_sync_exception_is_non_fatal(self) -> None:
        args = Namespace(
            portfolio="tests/fixtures/portfolio.json",
            plugin="csv-generic",
            input="tests/fixtures/sample_statement.csv",
            plugins_dir="plugins",
            write=False,
            dry_run=False,
            import_log=None,
            import_run_id="run-test",
            ingested_at="2026-04-20T00:00:00Z",
        )
        imported = {
            "holdings": [
                {
                    "id": "new-aapl",
                    "asset_type_id": "stock",
                    "label": "Apple Inc.",
                    "market_value": {"amount": 1000.0, "currency": "USD"},
                }
            ],
            "activities": [],
        }

        with (
            mock.patch(
                "klenodi.cli.load_json",
                return_value={
                    "asset_type_catalog": [{"id": "stock", "asset_class": "stocks"}],
                    "holdings": [],
                    "activities": [],
                },
            ),
            mock.patch(
                "klenodi.cli.build_asset_type_catalog_with_warnings",
                side_effect=RuntimeError("malformed plugin.json"),
            ),
            mock.patch("klenodi.cli.run_import_pipeline", return_value=imported),
        ):
            stdout = io.StringIO()
            stderr = io.StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                code = cmd_import_statement(args)

        self.assertEqual(code, 0)
        self.assertIn("asset type catalog sync failed: malformed plugin.json", stderr.getvalue())
        payload = json.loads(stdout.getvalue())
        self.assertEqual(payload["catalog_sync"], {"added": 0, "total": 1})
        self.assertTrue(payload["preflight"]["ok"])

if __name__ == "__main__":
    unittest.main()
