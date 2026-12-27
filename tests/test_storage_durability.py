from __future__ import annotations

import errno
import json
import os
import unittest
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from klenodi.journal import compact_snapshots, rotate_journal
from klenodi.storage import append_jsonl, load_jsonl, save_json


class SaveJsonAtomicityTests(unittest.TestCase):
    def test_save_json_leaves_original_on_replace_failure(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "portfolio.json"
            save_json(path, {"ok": 1})
            original = path.read_text(encoding="utf-8")

            with mock.patch("klenodi.storage.os.replace", side_effect=OSError("boom")):
                with self.assertRaises(OSError):
                    save_json(path, {"ok": 2})

            self.assertEqual(path.read_text(encoding="utf-8"), original)
            leftovers = [p.name for p in path.parent.iterdir() if p.name.startswith(".portfolio.json.")]
            self.assertEqual(leftovers, [], f"tmp file leaked: {leftovers}")

    def test_save_json_creates_new_file(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "new.json"
            save_json(path, {"a": 1})
            self.assertEqual(json.loads(path.read_text()), {"a": 1})

    def test_save_json_preserves_existing_mode(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "portfolio.json"
            save_json(path, {"ok": 1})
            os.chmod(path, 0o640)
            original_mode = path.stat().st_mode & 0o7777
            self.assertEqual(original_mode, 0o640)

            save_json(path, {"ok": 2})

            self.assertEqual(path.stat().st_mode & 0o7777, 0o640)
            self.assertEqual(json.loads(path.read_text()), {"ok": 2})

    def test_save_json_fsyncs_parent_dir(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "portfolio.json"
            try:
                directory = os.open(path.parent, os.O_RDONLY)
            except (OSError, NotImplementedError):
                self.skipTest("This platform cannot open a directory descriptor")
            os.close(directory)
            parent = path.parent.stat()
            synced = []
            fsync = os.fsync

            def track_sync(fd: int) -> None:
                info = os.fstat(fd)
                synced.append((info.st_dev, info.st_ino))
                fsync(fd)

            with mock.patch("klenodi.storage.os.fsync", side_effect=track_sync):
                save_json(path, {"ok": 1})
            self.assertIn((parent.st_dev, parent.st_ino), synced)


class AppendJsonlDurabilityTests(unittest.TestCase):
    def test_append_then_load_roundtrip(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "journal.jsonl"
            for i in range(5):
                append_jsonl(path, {"i": i})
            rows = load_jsonl(path)
            self.assertEqual([r["i"] for r in rows], [0, 1, 2, 3, 4])

    def test_append_retries_until_full_write_on_short_writes(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "journal.jsonl"
            real_write = os.write

            def short_write(fd: int, payload: bytes | bytearray | memoryview) -> int:
                chunk = bytes(payload)
                limit = max(1, len(chunk) // 2)
                return real_write(fd, chunk[:limit])

            with mock.patch("klenodi.storage.os.write", side_effect=short_write):
                append_jsonl(path, {"i": 1}, durable=False)

            rows = load_jsonl(path)
            self.assertEqual(rows, [{"i": 1}])

    def test_append_retries_on_interrupted_error(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "journal.jsonl"
            real_write = os.write
            raised = {"done": False}

            def interrupted_then_write(fd: int, payload: bytes | bytearray | memoryview) -> int:
                if not raised["done"]:
                    raised["done"] = True
                    raise InterruptedError()
                return real_write(fd, bytes(payload))

            with mock.patch("klenodi.storage.os.write", side_effect=interrupted_then_write):
                append_jsonl(path, {"i": 2}, durable=False)

            rows = load_jsonl(path)
            self.assertEqual(rows, [{"i": 2}])

    def test_load_skips_torn_trailing_line(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "journal.jsonl"
            for i in range(3):
                append_jsonl(path, {"i": i})
            with path.open("ab") as f:
                f.write(b'{"i": 3, "partial')
            with self.assertLogs("klenodi.storage", level="WARNING"):
                rows = load_jsonl(path)
            self.assertEqual([r["i"] for r in rows], [0, 1, 2])

    def test_load_skips_malformed_middle_line(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "journal.jsonl"
            append_jsonl(path, {"i": 0})
            with path.open("ab") as f:
                f.write(b"not-json\n")
            append_jsonl(path, {"i": 2})
            with self.assertLogs("klenodi.storage", level="WARNING"):
                rows = load_jsonl(path)
            self.assertEqual([r["i"] for r in rows], [0, 2])

    def test_repair_truncates_torn_tail(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "journal.jsonl"
            for i in range(2):
                append_jsonl(path, {"i": i})
            good_size = path.stat().st_size
            with path.open("ab") as f:
                f.write(b'{"i": 2, "bad')
            self.assertGreater(path.stat().st_size, good_size)
            load_jsonl(path, repair=True)
            self.assertEqual(path.stat().st_size, good_size)
            # After repair, next append should produce a readable tail.
            append_jsonl(path, {"i": 99})
            rows = load_jsonl(path)
            self.assertEqual([r["i"] for r in rows], [0, 1, 99])


class RotateJournalDurabilityTests(unittest.TestCase):
    def test_rotation_preserves_history_without_hard_links(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "snapshots.jsonl"
            now = datetime(2026, 4, 20, 12, tzinfo=timezone.utc)
            with mock.patch("klenodi.journal.os.link", side_effect=OSError(errno.ENOTSUP, "unsupported")):
                path.write_bytes(b'{"first":1}\n')
                first = rotate_journal(path, max_bytes=0, now=now)
                path.write_bytes(b'{"second":2}\n')
                second = rotate_journal(path, max_bytes=0, now=now)
            self.assertEqual(first.read_bytes(), b'{"first":1}\n')
            self.assertEqual(second.read_bytes(), b'{"second":2}\n')
            self.assertEqual(path.read_bytes(), b"")

    def test_compaction_replaces_backup_without_modifying_linked_archive(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "snapshots.jsonl"
            archive = Path(tmp) / "previous.jsonl"
            backup = Path(tmp) / "snapshots.jsonl.bak"
            archive.write_bytes(b'{"previous":1}\n')
            try:
                os.link(archive, backup)
            except OSError as exc:
                if exc.errno not in (errno.ENOTSUP, errno.EPERM):
                    raise
                self.skipTest("This filesystem cannot link an archive to a backup")
            path.write_bytes(b'{"active":2}\n')
            compact_snapshots(path)
            self.assertEqual(archive.read_bytes(), b'{"previous":1}\n')
            self.assertEqual(backup.read_bytes(), b'{"active":2}\n')

    def test_failed_active_replacement_preserves_active_and_prior_archive(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "snapshots.jsonl"
            original = b'{"existing":"active"}\n{"torn"'
            path.write_bytes(original)
            existing = path.with_name("snapshots.jsonl.20260420T120000Z")
            existing.write_bytes(b'{"already":"archived"}\n')
            now = datetime(2026, 4, 20, 12, tzinfo=timezone.utc)

            with mock.patch("klenodi.journal.os.replace", side_effect=OSError("interrupted")):
                with self.assertRaisesRegex(OSError, "interrupted"):
                    rotate_journal(path, max_bytes=0, now=now)

            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(existing.read_bytes(), b'{"already":"archived"}\n')
            self.assertEqual(set(path.parent.iterdir()), {existing, path})

    def test_syncs_original_replacement_and_directory_in_order(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "snapshots.jsonl"
            original = b'{"existing":"active"}\n'
            path.write_bytes(original)
            now = datetime(2026, 4, 20, 12, tzinfo=timezone.utc)
            expected_archive = path.with_name("snapshots.jsonl.20260420T120000Z")
            source_inode = path.stat().st_ino
            directory_inode = path.parent.stat().st_ino
            events = []
            fsync = os.fsync
            replace = os.replace
            try:
                directory = os.open(path.parent, os.O_RDONLY)
            except (OSError, NotImplementedError):
                self.skipTest("This platform cannot open a directory descriptor")
            os.close(directory)

            def track_sync(fd: int) -> None:
                events.append(("sync", os.fstat(fd).st_ino))
                fsync(fd)

            def track_replace(source: Path, target: Path) -> None:
                self.assertEqual(expected_archive.read_bytes(), original)
                self.assertIn(("sync", source_inode), events)
                self.assertIn(("sync", source.stat().st_ino), events)
                self.assertEqual(events[-1], ("sync", directory_inode))
                events.append(("replace", None))
                replace(source, target)

            with mock.patch("klenodi.journal.os.fsync", side_effect=track_sync):
                with mock.patch("klenodi.journal.os.replace", side_effect=track_replace):
                    archived = rotate_journal(path, max_bytes=len(original), now=now)

            self.assertEqual(events[-2:], [("replace", None), ("sync", directory_inode)])
            self.assertEqual(archived, expected_archive)
            self.assertEqual(path.read_bytes(), b"")


if __name__ == "__main__":
    unittest.main()
