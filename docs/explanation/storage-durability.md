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

Rows without a parseable `timestamp` pass through intact. Compaction syncs a
temporary file, replaces the active journal atomically, then syncs the
directory. When an existing journal is compacted without rotation, Klenodi
saves its original bytes to `<journal>.bak` unless you pass `--no-backup`.

For the commands and flags, see [CLI reference](../reference/cli.md#compaction).

## Rotation policy

Journals grow without bound by default. Use `klenodi compact --rotate` to rotate
an existing journal regardless of size. Add `--rotate-bytes <N>` to rotate only
when the journal reaches or exceeds N bytes. For `klenodi snapshot`, a positive
`--rotate-bytes <N>` enables rotation at that same threshold before appending.

Rotation archives the original bytes under `<journal>.<UTC timestamp>`. If
that name already exists, Klenodi adds a numeric suffix to preserve existing
archives. Klenodi syncs the archive and its directory before replacing the
active journal with an empty file, then syncs the directory again. Rotation
leaves any existing `<journal>.bak` intact.

In both preview and write output, `verify` describes the original bytes.
`rows_before` and `rows_after` count rows in the active file before and after
retention, so both are zero when rotation applies. A dry run writes nothing.

## What Klenodi will not do

- No opaque binary checkpoints. Everything stays `cat`-able.
- No cloud-hosted WAL. The filesystem is the durability boundary.
- No automatic deletion of archived or backup files. Retention is yours.

## See also

- [Recover from a crash](../how-to/recover-from-crash.md)
- [Storage layout reference](../reference/storage-layout.md)
- [CLI reference: compaction](../reference/cli.md#compaction)
