from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from klenodi.cli import main
from klenodi.export_bundle import create_export_bundle, read_verified_payloads


FIXTURE = Path("tests/fixtures/portfolio.json")
SAMPLE_PORTFOLIO = Path("data-sample/portfolio.json")
SAMPLE_POLICY = Path("data-sample/policy.json")


def _run(args: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(args)
    return code, out.getvalue(), err.getvalue()


class ExportBundleCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.portfolio = self.tmp / "portfolio.json"
        self.snapshots = self.tmp / "snapshots.jsonl"
        self.fx_history = self.tmp / "fx_rates.jsonl"
        shutil.copy2(FIXTURE, self.portfolio)
        self.snapshots.write_text(
            '{"timestamp":"2026-01-01T00:00:00Z","base_currency":"USD","totals":{"portfolio_value_base":1,"by_asset_class":{"cash":1}}}\n',
            encoding="utf-8",
        )
        self.fx_history.write_text(
            '{"date":"2026-01-01","base_currency":"USD","rates":{"BRL":5.0}}\n',
            encoding="utf-8",
        )

    def test_export_writes_manifest_with_schema_refs_and_checksums(self) -> None:
        bundle = self.tmp / "klenodi.zip"

        code, stdout, stderr = _run(
            [
                "export",
                "--portfolio",
                str(self.portfolio),
                "--snapshots",
                str(self.snapshots),
                "--fx-history",
                str(self.fx_history),
                "--output",
                str(bundle),
            ]
        )

        self.assertEqual((code, stderr), (0, ""))
        payload = json.loads(stdout)
        self.assertEqual(payload["status"], "written")
        entries = {entry["kind"]: entry for entry in payload["entries"]}
        self.assertEqual(
            entries["portfolio"]["schema_uri"],
            "https://example.org/rikdom/schema/portfolio.schema.json",
        )
        self.assertEqual(
            entries["snapshots"]["schema_uri"],
            "https://example.org/rikdom/schema/snapshot.schema.json",
        )
        self.assertRegex(entries["portfolio"]["sha256"], r"^[0-9a-f]{64}$")
        with zipfile.ZipFile(bundle) as zf:
            manifest = json.loads(zf.read("rikdom-export.json"))
        self.assertEqual(manifest["format"], "rikdom-export")

    def test_verify_and_import_reject_checksum_mismatch(self) -> None:
        bundle = self.tmp / "klenodi.zip"
        _run(
            [
                "export",
                "--portfolio",
                str(self.portfolio),
                "--output",
                str(bundle),
            ]
        )
        tampered = self.tmp / "tampered.zip"
        with zipfile.ZipFile(bundle) as src, zipfile.ZipFile(tampered, "w") as dst:
            for name in src.namelist():
                data = src.read(name)
                if name == "data/portfolio.json":
                    data = data.replace(b'"holdings"', b'"position"', 1)
                dst.writestr(name, data)

        code, _, stderr = _run(["verify-export", "--bundle", str(tampered)])

        self.assertEqual(code, 1)
        self.assertIn("Checksum mismatch", stderr)

        target = self.tmp / "target.json"
        original = b'{"before": true}\n'
        target.write_bytes(original)
        code, _, stderr = _run([
            "import-export", "--bundle", str(tampered), "--portfolio", str(target),
        ])
        self.assertEqual(code, 1)
        self.assertIn("Checksum mismatch", stderr)
        self.assertEqual(target.read_bytes(), original)

    def test_v1_data_bundle_is_not_claimed_as_replayable_analysis(self) -> None:
        bundle, restored = self.tmp / "v1.zip", self.tmp / "replayed"
        code, _, stderr = _run([
            "export", "--data-dir", str(self.tmp), "--portfolio", str(self.portfolio),
            "--output", str(bundle),
        ])
        self.assertEqual((code, stderr), (0, ""))
        with zipfile.ZipFile(bundle) as archive:
            self.assertEqual(json.loads(archive.read("rikdom-export.json"))["format_version"], "1.0.0")
        code, _, stderr = _run([
            "replay-export", "--bundle", str(bundle), "--restore-dir", str(restored),
        ])
        self.assertEqual(code, 1)
        self.assertIn("import-export for v1 data", stderr)
        self.assertFalse(restored.exists())

    def test_export_rejects_missing_explicit_optional_input(self) -> None:
        bundle = self.tmp / "klenodi.zip"

        code, _, stderr = _run(
            [
                "export",
                "--portfolio",
                str(self.portfolio),
                "--policy",
                str(self.tmp / "typo.json"),
                "--output",
                str(bundle),
            ]
        )

        self.assertEqual(code, 1)
        self.assertIn("Requested export input not found", stderr)
        self.assertFalse(bundle.exists())

    def test_verify_rejects_manifest_without_portfolio_kind(self) -> None:
        malformed = self.tmp / "missing-portfolio.zip"
        manifest = {
            "format": "rikdom-export",
            "format_version": "1.0.0",
            "created_at": "2026-01-01T00:00:00Z",
            "entries": [],
        }
        with zipfile.ZipFile(malformed, "w") as zf:
            zf.writestr("rikdom-export.json", json.dumps(manifest))

        code, _, stderr = _run(["verify-export", "--bundle", str(malformed)])

        self.assertEqual(code, 1)
        self.assertIn("missing required payload", stderr)

    def test_verify_rejects_unknown_or_duplicate_payload_kind(self) -> None:
        malformed = self.tmp / "duplicate-kind.zip"
        data = self.portfolio.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        manifest = {
            "format": "rikdom-export",
            "format_version": "1.0.0",
            "created_at": "2026-01-01T00:00:00Z",
            "entries": [
                {
                    "path": "data/portfolio.json",
                    "kind": "portfolio",
                    "media_type": "application/json",
                    "bytes": len(data),
                    "sha256": digest,
                },
                {
                    "path": "data/other.json",
                    "kind": "portfolio",
                    "media_type": "application/json",
                    "bytes": len(data),
                    "sha256": digest,
                },
            ],
        }
        with zipfile.ZipFile(malformed, "w") as zf:
            zf.writestr("rikdom-export.json", json.dumps(manifest))
            zf.writestr("data/portfolio.json", data)
            zf.writestr("data/other.json", data)

        code, _, stderr = _run(["verify-export", "--bundle", str(malformed)])

        self.assertEqual(code, 1)
        self.assertIn("Duplicate manifest kind", stderr)

    def test_import_rejects_policy_account_id_mismatch_before_writing(self) -> None:
        bundle = self.tmp / "klenodi.zip"
        sample_portfolio = self.tmp / "sample-portfolio.json"
        bad_policy = self.tmp / "bad-policy.json"
        shutil.copy2(SAMPLE_PORTFOLIO, sample_portfolio)
        policy_payload = json.loads(SAMPLE_POLICY.read_text(encoding="utf-8"))
        policy_payload["accounts"] = [
            account
            for account in policy_payload["accounts"]
            if account["account_id"] != "us-offshore"
        ]
        bad_policy.write_text(json.dumps(policy_payload), encoding="utf-8")
        _run(
            [
                "export",
                "--portfolio",
                str(sample_portfolio),
                "--policy",
                str(bad_policy),
                "--output",
                str(bundle),
            ]
        )
        target_portfolio = self.tmp / "target-portfolio.json"
        target_policy = self.tmp / "target-policy.json"

        code, _, stderr = _run(
            [
                "import-export",
                "--bundle",
                str(bundle),
                "--portfolio",
                str(target_portfolio),
                "--policy",
                str(target_policy),
            ]
        )

        self.assertEqual(code, 1)
        self.assertIn("Refusing to import an invalid policy", stderr)
        self.assertIn("us-offshore", stderr)
        self.assertFalse(target_portfolio.exists())
        self.assertFalse(target_policy.exists())

    def test_import_verifies_then_applies_all_payloads_with_backups(self) -> None:
        bundle = self.tmp / "klenodi.zip"
        _run(
            [
                "export",
                "--portfolio",
                str(self.portfolio),
                "--snapshots",
                str(self.snapshots),
                "--fx-history",
                str(self.fx_history),
                "--output",
                str(bundle),
            ]
        )
        target_dir = self.tmp / "restore"
        target_portfolio = target_dir / "portfolio.json"
        target_snapshots = target_dir / "snapshots.jsonl"
        target_fx = target_dir / "fx_rates.jsonl"
        target_portfolio.parent.mkdir()
        target_portfolio.write_text('{"old": true}\n', encoding="utf-8")

        code, stdout, stderr = _run(
            [
                "import-export",
                "--bundle",
                str(bundle),
                "--portfolio",
                str(target_portfolio),
                "--snapshots",
                str(target_snapshots),
                "--fx-history",
                str(target_fx),
            ]
        )

        self.assertEqual((code, stderr), (0, ""))
        payload = json.loads(stdout)
        self.assertEqual(payload["status"], "imported")
        self.assertEqual(target_portfolio.read_bytes(), self.portfolio.read_bytes())
        self.assertEqual(target_snapshots.read_bytes(), self.snapshots.read_bytes())
        self.assertEqual(target_fx.read_bytes(), self.fx_history.read_bytes())
        self.assertEqual(len(list(target_dir.glob("portfolio.json.bak-*"))), 1)

    @unittest.skipUnless(os.name == "posix", "Requires renaming an open archive")
    def test_reader_finishes_with_verified_bytes_when_an_open_bundle_is_moved(self) -> None:
        bundle = self.tmp / "klenodi.zip"
        moved = self.tmp / "moved.zip"
        create_export_bundle(bundle, created_at="2026-01-01T00:00:00Z", portfolio=self.portfolio)
        bytes_to_verify = self.portfolio.read_bytes()
        open_archive = zipfile.ZipFile

        def open_and_move(path, *args, **kwargs):
            archive = open_archive(path, *args, **kwargs)
            self.addCleanup(archive.close)
            Path(path).rename(moved)
            return archive

        with patch("klenodi.export_bundle.zipfile.ZipFile", side_effect=open_and_move):
            manifest, payloads = read_verified_payloads(bundle)

        self.assertEqual(payloads["portfolio"], bytes_to_verify)
        self.assertEqual(manifest["entries"][0]["sha256"], hashlib.sha256(bytes_to_verify).hexdigest())


class CreateBundleSafetyTests(unittest.TestCase):
    def test_refuses_to_overwrite_input_file(self) -> None:
        from klenodi.export_bundle import ExportBundleError, create_export_bundle

        with TemporaryDirectory() as td:
            tmp = Path(td)
            portfolio = tmp / "portfolio.json"
            shutil.copy2(FIXTURE, portfolio)
            original_bytes = portfolio.read_bytes()

            with self.assertRaises(ExportBundleError) as cm:
                create_export_bundle(
                    portfolio,
                    created_at="2026-01-01T00:00:00Z",
                    portfolio=portfolio,
                )
            self.assertIn("same path", str(cm.exception))
            # File must be untouched.
            self.assertEqual(portfolio.read_bytes(), original_bytes)

    def test_refuses_when_output_resolves_to_optional_input(self) -> None:
        from klenodi.export_bundle import ExportBundleError, create_export_bundle

        with TemporaryDirectory() as td:
            tmp = Path(td)
            portfolio = tmp / "portfolio.json"
            policy = tmp / "policy.json"
            shutil.copy2(FIXTURE, portfolio)
            shutil.copy2(SAMPLE_POLICY, policy)
            original_policy = policy.read_bytes()

            with self.assertRaises(ExportBundleError):
                create_export_bundle(
                    policy,
                    created_at="2026-01-01T00:00:00Z",
                    portfolio=portfolio,
                    policy=policy,
                )
            self.assertEqual(policy.read_bytes(), original_policy)


if __name__ == "__main__":
    unittest.main()
