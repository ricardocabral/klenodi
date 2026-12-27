# Import a broker statement

Use a statement importer to update `data/portfolio.json`.

![Choose the importer and preview the merge. If the preview finds issues, review the source mapping and preview again. When the proposed changes look right, write the import, then validate the portfolio.](../assets/statement-import-workflow.png)

## Discover available importers

```bash
uv run klenodi plugins list --plugins-dir plugins
```

Find supported file formats in the [plugin directory](../../plugins/README.md).
See the walkthroughs for [B3 Excel](importar-extrato-b3.md),
[Clear brokerage notes](import-clear-brokerage-notes.md),
[Robinhood activity](import-robinhood-activity.md), and
[portfolio migration](migrate-a-portfolio.md) from Ghostfolio, Wealthfolio,
or Portfolio Performance.

To practice offline with synthetic data, follow
[your first portfolio](../tutorials/first-portfolio.md).

## Dry-run an import

Preview the proposed changes.

```bash
uv run klenodi import-statement \
  --plugin csv-generic \
  --input path/to/statement.csv \
  --data-dir data --out-root out \
  --dry-run
```

Dry-run prints the merge plan, `import_diagnostics`, and candidate reconciliation
summary. It leaves the portfolio, run log, and reports untouched.

## Check positions after a statement update

Read `dry_run_diff.position_continuity` alongside the proposed changes. The
report lists the incoming source and account scopes it can compare. A
`position_not_listed` finding names a stored holding absent from the visible
statement scope. Check whether the statement covers that holding and whether
it has a recorded closure. The import keeps its existing position and value.

For `position_identity_overlap` or `position_identity_ambiguous`, compare the
candidate holding IDs with the source rows. Check the reported account and
observation time before using the quantities in a current-position total.
Use a [reviewed mapping](#preserve-a-reviewed-mapping) when you can verify the
account and the statement's observation date. See the
[position comparison contract](../reference/import-diagnostics.md#position-continuity)
for the evidence limits and finding codes.

## Preserve a reviewed mapping

Use `--review-file review.json` to bind account, holding, date or coverage
assertions to their source rows. Later raw imports preserve the stored decisions;
changed source facts block writes until explicitly resolved. See the
[reviewed import contract](../reference/reviewed-imports.md) for the document format,
conflict preview and retained source/effective versions.

## Write the import

```bash
uv run klenodi import-statement \
  --plugin csv-generic \
  --input path/to/statement.csv \
  --data-dir data --out-root out \
  --write --reconcile
```

Each successful write saves the portfolio atomically, retains source coverage,
and appends an [import log entry](../reference/storage-layout.md#workspace-files).
Reimports skip unchanged entities but still record the run. `--reconcile`
writes four [trust and reconciliation artifacts](../explanation/calculation-trust.md).

## Validate the result

```bash
uv run klenodi validate --data-dir data --out-root out
```

Look up findings in the [reconciliation codes reference](../reference/reconciliation-codes.md).

## Write your own importer

See [author your first plugin](../tutorials/first-plugin.md).

## See also

- [Plugin architecture](../explanation/plugin-architecture.md)
- [Plugin hooks reference](../reference/plugin-hooks.md)
- [CLI reference: plugins](../reference/cli.md#plugins)

## Check history and identity evidence

Review any history gaps before writing. `--collapse-canonical` requires a
unique holding with the same explicit key and account. See
[cross-importer deduplication](../explanation/cross-importer-dedup.md).
If overlapping rows lack identities, follow the
[reviewed recovery procedure](../reference/import-diagnostics.md#reviewed-recovery).
Use [activity corrections](enter-and-correct-activities.md) to fix manual events.
