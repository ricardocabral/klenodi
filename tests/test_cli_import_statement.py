from __future__ import annotations

import io
import json
import unittest
from argparse import Namespace
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from textwrap import dedent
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

    def test_cli_syncs_successful_catalog_entries_despite_hook_failure(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            plugins = root / "plugins"
            plugin_types = ["asset-type/catalog"]
            for name, types, code in (
                ("broken-plugin", plugin_types, """
                    class Plugin:
                        @hookimpl
                        def asset_type_catalog(self, ctx):
                            raise RuntimeError("boom")
                    """),
                ("test-source", ["source/input", *plugin_types], """
                    class Plugin:
                        @hookimpl(specname="asset_type_catalog")
                        def entries(self, ctx):
                            return [{"id": "cdb", "asset_class": "debt", "label": "CDB"}]

                        @hookimpl
                        def source_input(self, ctx, input_path):
                            return {
                                "provider": "test-source",
                                "generated_at": "2026-04-20T00:00:00Z",
                                "holdings": [{
                                    "id": "new-cdb", "asset_type_id": "cdb", "label": "CDB Test",
                                    "market_value": {"amount": 1000, "currency": "BRL"},
                                }],
                            }
                    """),
            ):
                plugin_dir = plugins / name
                plugin_dir.mkdir(parents=True)
                (plugin_dir / "plugin.json").write_text(json.dumps({
                    "name": name, "version": "1.0.0", "api_version": "1.0",
                    "plugin_types": types, "module": "plugin", "class_name": "Plugin",
                }), encoding="utf-8")
                (plugin_dir / "plugin.py").write_text(
                    "from klenodi.plugin_engine.hookspecs import hookimpl\n" + dedent(code),
                    encoding="utf-8",
                )

            local_stock = {"id": "stock", "asset_class": "stocks", "label": "Local stock"}
            portfolio = root / "portfolio.json"
            portfolio.write_text(json.dumps({
                "asset_type_catalog": [local_stock], "holdings": [], "activities": [],
            }), encoding="utf-8")
            statement = root / "statement.json"
            statement.write_text("{}", encoding="utf-8")
            args = [
                "import-statement", "--portfolio", str(portfolio), "--plugin", "test-source",
                "--plugins-dir", str(plugins), "--input", str(statement), "--write",
                "--import-run-id", "run-test", "--ingested-at", "2026-04-20T00:00:00Z",
            ]
            for expected_added in (1, 0):
                with self.subTest(expected_added=expected_added):
                    stdout = io.StringIO()
                    stderr = io.StringIO()
                    with redirect_stdout(stdout), redirect_stderr(stderr):
                        code = main(args)

                    self.assertEqual(code, 0, stderr.getvalue())
                    self.assertIn(
                        "Warning: Skipping catalog plugin 'broken-plugin': hook error (boom)",
                        stderr.getvalue(),
                    )
                    payload = json.loads(stdout.getvalue())
                    self.assertTrue(payload["preflight"]["ok"])
                    self.assertEqual(payload["catalog_sync"], {"added": expected_added, "total": 2})
                    saved = json.loads(portfolio.read_text(encoding="utf-8"))
                    self.assertEqual(saved["asset_type_catalog"], [
                        local_stock, {"id": "cdb", "asset_class": "debt", "label": "CDB"},
                    ])
                    self.assertEqual(saved["holdings"][0]["asset_type_id"], "cdb")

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
                "klenodi.plugin_engine.catalog._discover_catalog_entries",
                side_effect=RuntimeError("catalog boom"),
            ),
            mock.patch("klenodi.cli.run_import_pipeline", return_value=imported),
        ):
            stdout = io.StringIO()
            stderr = io.StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                code = cmd_import_statement(args)

        self.assertEqual(code, 0)
        self.assertIn("asset type catalog sync failed: catalog boom", stderr.getvalue())
        payload = json.loads(stdout.getvalue())
        self.assertEqual(payload["catalog_sync"], {"added": 0, "total": 1})
        self.assertTrue(payload["preflight"]["ok"])

if __name__ == "__main__":
    unittest.main()
