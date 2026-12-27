# Storage Durability

Klenodi writes local JSON documents as complete replacements and appends
newline-terminated records to JSONL journals. After an interruption, the
document is still readable and the journal reader can skip a torn last row.

## Write rules

![For JSON, write and sync a sibling temporary file, atomically replace the target, then sync the directory. For JSONL, append one object and a newline with O_APPEND, sync the file, then sync the directory.](../assets/durable-write-paths.png)

### Canonical JSON (`save_json`)

If writing fails before `os.replace`, the previous document stays in place.
Readers see a complete old or new document.

### Append-only journals (`append_jsonl`)

Each call writes one UTF-8 object. In journals such as `snapshots.jsonl` and
`import_log.jsonl`, a final newline marks a complete row and readers skip an
unfinished tail. Passing `durable=False` skips both syncs.

## Why these rules

Syncing a file persists the bytes. Syncing the parent directory also persists
changes to its entries, such as a rename or newly created journal. Directory
sync is best-effort where supported.

## Compaction policy

`klenodi compact` rewrites a snapshots journal keeping only a policy-driven
subset. Defaults mirror the PRD guidance:

* **< 30 days old** — keep every snapshot (per-timestamp bucket).
* **30 days – 1 year** — keep one per ISO week (latest in bucket wins).
* **> 1 year** — keep one per calendar month.

Rows without a parseable `timestamp` are passed through untouched so nothing
is silently dropped. The rewrite is atomic: tempfile + `fsync` +
`os.replace` + directory fsync, so an interrupted compaction never corrupts
the journal.

For the commands and flags, see [CLI reference](../reference/cli.md#compaction).

## Rotation policy

Journals grow without bound by default. Rotation is opt-in per command via
`--rotate-bytes <N>`. Rotated files are never deleted by Klenodi — archive
or prune them yourself.

## What Klenodi will not do

- No opaque binary checkpoints. Everything stays `cat`-able.
- No cloud-hosted WAL. The filesystem is the durability boundary.
- No automatic deletion of archived or backup files. Retention is yours.

## See also

- [Recover from a crash](../how-to/recover-from-crash.md)
- [Storage layout reference](../reference/storage-layout.md)
- [CLI reference: compaction](../reference/cli.md#compaction)
