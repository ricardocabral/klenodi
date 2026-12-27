# Migrate Ghostfolio, Wealthfolio, or Portfolio Performance to Klenodi

Bring supported holdings and transaction history into Klenodi from a Ghostfolio
JSON export, Wealthfolio Activities CSV, or Portfolio Performance transaction CSV.
Klenodi also reads supported older Wealthfolio JSON layouts. Start with a
local preview to find out what the export contains and how Klenodi would merge
it. Keep the original file and the source application's backup during migration.

## Choose the export and importer

| Export | Klenodi importer | Preserves when present | Keep separately or supply later |
| --- | --- | --- | --- |
| Ghostfolio portfolio JSON | [`ghostfolio_export_json`](../../plugins/ghostfolio_export_json/README.md) | Supported activities and explicit, valued positions. Preserves signed income and available charge evidence in the declared currencies. | Account setup, cash balance history, source reports, and valuations that the export does not supply as supported position rows. |
| Wealthfolio Activities CSV | [`wealthfolio_activity_csv`](../../plugins/wealthfolio_activity_csv/README.md) | Activity dates, source statuses, supported cash directions, and reported quantities, fees, and taxes. Drafts and pending entries stay pending. Voided entries stay cancelled. | Current positions and snapshots. Choose one importer per set of activities, because the CSV and JSON importers use different IDs. |
| Older Wealthfolio JSON matching the [sample layout](../../tests/fixtures/wealthfolio_export_sample.json) | [`wealthfolio_export_json`](../../plugins/wealthfolio_export_json/README.md) | Supported activities and current positions with quantity, a scalar market value, and currency. | Profile settings, budgets, and historical valuations. Keep the original Wealthfolio backup for profile restoration. |
| Portfolio Performance transaction CSV, English or German | [`portfolio_performance_csv`](../../plugins/portfolio_performance_csv/README.md) | Supported transaction dates, amounts, shares, instrument references, and reported charges. Income with a transaction value keeps its original cash currency. | Security master data, quote history, taxonomies, and opening/current holdings. A securities-account export contains buys and sells only. Review overlaps with the deposit-account export before importing both. |
| Sharesight All Trades Report saved as CSV | [`sharesight-trades-csv`](../../plugins/sharesight-trades-csv/README.md) | Supported buys and sells from the exported trade history. | Dividend and cash reports, opening balances, and historical valuations. Follow the [Sharesight migration guide](migrate-from-sharesight.md) for the supported layout and review steps. |

In Ghostfolio, use the portfolio JSON from **Export Data** or the documented
[export endpoint](https://github.com/ghostfolio/ghostfolio#export-portfolio-data).
In Wealthfolio, go to **Settings → Backup & export → Data export** and download
**Activities** as CSV. Save the Holdings export separately for comparison. Keep
the combined JSON archive for reference. An archive with a top-level `datasets`
object is outside the Klenodi JSON importer's supported layouts.
In Portfolio Performance, go to
**File → Export → CSV files** and select the transaction dataset. Start with the
deposit account's **Account Transactions** for dates, amounts, and cash events.
See the [Wealthfolio export guide](https://wealthfolio.app/docs/guide/data-export/)
and [Portfolio Performance export manual](https://help.portfolio-performance.info/en/reference/file/export/).

## Preview the import with synthetic files

Run from the Klenodi checkout after `make sync`. Choose one command from this
sample exercise. Every command previews against the same tracked sample
portfolio and leaves it intact.

```sh
preview() {
  uv run --offline --no-sync klenodi import-statement \
    --portfolio data-sample/portfolio.json --plugins-dir plugins \
    --plugin "$1" --input "$2" --dry-run
}

preview ghostfolio_export_json tests/fixtures/ghostfolio_export_sample.json
preview wealthfolio_export_json tests/fixtures/wealthfolio_export_sample.json
preview wealthfolio_activity_csv plugins/wealthfolio_activity_csv/fixtures/native-activities/input.csv
preview portfolio_performance_csv tests/fixtures/portfolio_performance_export_de.csv
```

| Sample output | Holdings to create | Activities to create | Reported history coverage |
| --- | ---: | ---: | --- |
| Ghostfolio JSON | 1 | 2 | Unknown |
| Older Wealthfolio JSON layout | 1 | 5 | Unknown |
| Current Wealthfolio Activities CSV | 0 | 8 | Unknown |
| Portfolio Performance CSV | 0 | 4 | Partial. The standalone `Steuern` tax row requires review. |

In the current CSV example, the USD 42 cash outflow is recorded as USD 40 of
purchase consideration and USD 2 in fees. Only the posted dividend is eligible
for received-income summaries. Before writing, verify the status, principal,
and charges against the source. For rows rejected because the explicit amount
is missing or because the trade or asset transfer needs additional evidence,
use the [reviewed normalized input procedure](../../plugins/normalized-statement-json/README.md).

## Review and write the migration

Back up the destination Klenodi workspace before writing. Preview your own file
with the importer from the table and your existing workspace path:

```sh
uv run --offline --no-sync klenodi import-statement \
  --data-dir /path/to/your/workspace --plugins-dir plugins \
  --plugin ghostfolio_export_json --input /path/to/ghostfolio-export.json \
  --dry-run
```

1. Compare the counts, dates, account labels, quantities, and original currencies
   in `dry_run_diff` with the source. A successful preview establishes that the
   importer can read the file. `import_diagnostics` shows the supported event
   types, coverage, and unsupported rows.
2. For missing or ambiguous account, holding, date, or coverage evidence, use a
   [review file](../reference/reviewed-imports.md) before writing. If multiple CSV
   files tell the story of the same trade, check whether they repeat that trade
   before applying more than one import.
3. After review, use the same paths and plugin with `--write --reconcile` in
   place of `--dry-run`. Inspect the trust/reconciliation reports and validate
   the destination with `klenodi validate --data-dir /path/to/your/workspace`.

Historical performance needs dated values and cash flows across the calculation
window. Follow the [performance workflow](compute-performance.md) to establish
those inputs after the migration.

After confirming the balances and cash flows, [compare your portfolio with an index](portfolio-benchmark.md) using matching valuation dates.
