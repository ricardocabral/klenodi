"""Journal verification, compaction, and rotation utilities.

Klenodi's append-only journals (e.g. ``data/snapshots.jsonl``,
``data/import-log.jsonl``) are written line-by-line via
:func:`klenodi.storage.append_jsonl`. This module handles two operations
that a plain append path cannot:

* **Compaction** — collapse a long snapshot history into a policy-driven
  retention window (daily 30d / weekly 1y / monthly older by default).
* **Rotation** — when a journal grows past a size threshold, move it aside
  to a dated sibling so new appends start with a fresh file.

Both operations replace the active file atomically. Compaction can save a
``.bak`` sibling, and rotation keeps the original bytes in a dated archive.
"""

from __future__ import annotations

import errno
import json
import logging
import os
import shutil
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Iterator

from .storage import fsync_dir, load_jsonl

logger = logging.getLogger(__name__)

DEFAULT_ROTATE_BYTES = 16 * 1024 * 1024  # 16 MiB


@dataclass(frozen=True)
class CompactionPolicy:
    """Retention buckets for snapshot compaction.

    The default mirrors the PRD guidance: keep every snapshot for the last
    ``daily_days`` days, then one per ISO week for ``weekly_days`` days,
    and one per calendar month beyond that.
    """

    daily_days: int = 30
    weekly_days: int = 365
    # Beyond weekly_days: one per calendar month. No hard cap.


DEFAULT_POLICY = CompactionPolicy()


@dataclass(frozen=True)
class VerifyResult:
    ok_rows: int
    torn_tail_bytes: int
    total_bytes: int


@dataclass(frozen=True)
class JournalMaintenanceResult:
    verify: VerifyResult
    rows_before: int
    rows_after: int
    rotate_threshold: int | None
    would_rotate: bool
    archived: Path | None = None
    backup: Path | None = None


def verify_journal(path: str | Path) -> VerifyResult:
    """Report how many rows parse cleanly and how many bytes are a torn tail."""
    p = Path(path)
    try:
        raw = p.read_bytes()
    except FileNotFoundError:
        return VerifyResult(0, 0, 0)
    total = len(raw)
    ok = 0
    offset = 0
    last_good_end = 0
    while offset < total:
        nl = raw.find(b"\n", offset)
        if nl == -1:
            break
        line = raw[offset:nl].decode("utf-8", errors="replace").strip()
        offset = nl + 1
        if not line:
            last_good_end = offset
            continue
        try:
            json.loads(line)
            ok += 1
            last_good_end = offset
        except json.JSONDecodeError:
            last_good_end = offset
    torn = total - last_good_end
    return VerifyResult(ok_rows=ok, torn_tail_bytes=torn, total_bytes=total)


def _parse_snapshot_ts(row: dict[str, Any]) -> datetime | None:
    raw = row.get("timestamp")
    if not isinstance(raw, str):
        return None
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _bucket_key(ts: datetime, today: date, policy: CompactionPolicy) -> str:
    """Return an opaque bucket id. Snapshots sharing a bucket collapse to one.

    Recent rows get per-second buckets (i.e. never collapse); older rows
    collapse to week, then month.
    """
    age = (today - ts.date()).days
    if age < policy.daily_days:
        return f"s:{ts.isoformat()}"
    if age < policy.weekly_days:
        iso_year, iso_week, _ = ts.isocalendar()
        return f"w:{iso_year}-{iso_week:02d}"
    return f"m:{ts.year}-{ts.month:02d}"


def select_compacted(
    rows: Iterable[dict[str, Any]],
    *,
    policy: CompactionPolicy = DEFAULT_POLICY,
    today: date | None = None,
) -> list[dict[str, Any]]:
    """Return the subset of rows kept under ``policy`` (pure, no I/O).

    For each bucket, keeps the row with the latest timestamp. Rows without
    a parseable timestamp are preserved as-is.
    """
    today = today or datetime.now(tz=timezone.utc).date()
    keep: dict[str, tuple[datetime, dict[str, Any]]] = {}
    orphans: list[dict[str, Any]] = []
    for row in rows:
        ts = _parse_snapshot_ts(row)
        if ts is None:
            orphans.append(row)
            continue
        bucket = _bucket_key(ts, today, policy)
        existing = keep.get(bucket)
        if existing is None or ts > existing[0]:
            keep[bucket] = (ts, row)
    kept = sorted(keep.values(), key=lambda pair: pair[0])
    return orphans + [row for _, row in kept]


@contextmanager
def _staged_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> Iterator[Path]:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False))
                f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        yield Path(tmp_path)
    finally:
        Path(tmp_path).unlink(missing_ok=True)


def _sync_file(path: Path) -> None:
    with path.open("rb") as file:
        os.fsync(file.fileno())


def _rotation_needed(path: Path, max_bytes: int | None) -> bool:
    if max_bytes is None:
        return False
    try:
        return path.stat().st_size >= max_bytes
    except FileNotFoundError:
        return False


def _publish_archive(source: Path, archived: Path) -> None:
    """Claim a fresh name, including on volumes without hard links."""
    try:
        os.link(source, archived)
        return
    except OSError as exc:
        if exc.errno not in (errno.ENOTSUP, errno.EPERM, errno.EXDEV, errno.ENOSYS):
            raise

    fd = os.open(archived, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(fd, "wb") as target, source.open("rb") as original:
            shutil.copyfileobj(original, target)
            target.flush()
            os.fsync(target.fileno())
    except BaseException:
        archived.unlink(missing_ok=True)
        raise


def _archive_journal(path: Path, now: datetime) -> Path:
    stamp = now.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    archive_name = f"{path.name}.{stamp}"
    source = path.resolve()
    _sync_file(source)
    archived = path.with_name(archive_name)
    suffix = 1
    while True:
        try:
            _publish_archive(source, archived)
        except FileExistsError:
            archived = path.with_name(f"{archive_name}.{suffix}")
            suffix += 1
            continue
        return archived


def _rotate_journal(path: Path, now: datetime | None = None) -> Path:
    instant = now or datetime.now(tz=timezone.utc)
    if instant.tzinfo is None:
        instant = instant.replace(tzinfo=timezone.utc)
    with _staged_jsonl(path, ()) as replacement:
        archived = _archive_journal(path, instant)
        fsync_dir(path.parent)
        try:
            os.replace(replacement, path)
        except OSError:
            archived.unlink()
            fsync_dir(path.parent)
            raise
        fsync_dir(path.parent)
    logger.info("rotated %s -> %s (%d bytes)", path, archived, archived.stat().st_size)
    return archived


def maintain_snapshots(
    path: str | Path,
    *,
    policy: CompactionPolicy = DEFAULT_POLICY,
    today: date | None = None,
    keep_backup: bool = True,
    dry_run: bool = False,
    rotate: bool = False,
    rotate_bytes: int | None = None,
) -> JournalMaintenanceResult:
    """Plan or apply rotation and retention using the same journal state."""
    p = Path(path)
    rotate_threshold = (0 if rotate_bytes is None else rotate_bytes) if rotate else None
    verify = verify_journal(p)
    if _rotation_needed(p, rotate_threshold):
        archived = None if dry_run else _rotate_journal(p)
        return JournalMaintenanceResult(verify, 0, 0, rotate_threshold, True, archived=archived)

    rows = load_jsonl(p)
    kept = select_compacted(rows, policy=policy, today=today)
    backup = None
    if not dry_run:
        with _staged_jsonl(p, kept) as replacement:
            if keep_backup and p.exists():
                backup = p.with_name(p.name + ".bak")
                # Replacing the name keeps prior backups intact on a failed
                # copy and avoids truncating any other link to the old backup.
                with tempfile.TemporaryDirectory(dir=p.parent) as stage:
                    saved = Path(stage) / backup.name
                    shutil.copy2(p, saved)
                    _sync_file(saved)
                    os.replace(saved, backup)
                fsync_dir(p.parent)
            os.replace(replacement, p)
            fsync_dir(p.parent)
    return JournalMaintenanceResult(
        verify, len(rows), len(kept), rotate_threshold, False, backup=backup,
    )


def compact_snapshots(
    path: str | Path,
    *,
    policy: CompactionPolicy = DEFAULT_POLICY,
    today: date | None = None,
    keep_backup: bool = True,
) -> tuple[int, int]:
    """Rewrite ``path`` keeping only rows selected by ``policy``.

    Returns ``(rows_before, rows_after)``. Leaves a single ``.bak`` sibling
    if ``keep_backup`` is true.
    """
    result = maintain_snapshots(path, policy=policy, today=today, keep_backup=keep_backup)
    return result.rows_before, result.rows_after


def rotate_journal(
    path: str | Path,
    *,
    max_bytes: int = DEFAULT_ROTATE_BYTES,
    now: datetime | None = None,
) -> Path | None:
    """Archive ``path`` when its size meets or exceeds ``max_bytes``.

    A UTC timestamp and, when needed, a numeric suffix identify the archive.
    An empty file replaces the active journal. Returns the archive path or
    ``None`` if no rotation was needed.
    """
    p = Path(path)
    if not _rotation_needed(p, max_bytes):
        return None
    return _rotate_journal(p, now)


def maybe_rotate(
    path: str | Path,
    *,
    max_bytes: int | None,
    now: datetime | None = None,
) -> Path | None:
    """Rotate when a positive ``max_bytes`` threshold is reached."""
    if not max_bytes or max_bytes <= 0:
        return None
    return rotate_journal(path, max_bytes=max_bytes, now=now)
