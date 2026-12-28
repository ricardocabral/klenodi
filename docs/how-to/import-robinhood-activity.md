# Import Robinhood account activity CSV into Klenodi

Use Klenodi to preview share trades, cash dividends, and cash interest from an
individual U.S. Robinhood brokerage account. After installation, the importer
runs locally with the downloaded Account activity CSV and your portfolio files.
It needs no Robinhood credentials.

## Download your Robinhood CSV

1. Open **Account**, then **Reports and statements → Reports**. In the app, open
   the account menu first.
2. Select **Generate new report**, your individual brokerage account, and the
   date range.
3. Download the ready report from **Reports** and keep the original CSV.

Robinhood provides reports for brokerage and retirement activity. This plugin
supports individual brokerage only. A populated `Account Type` column must say
`Individual`. If the export omits the label, check which account you selected.
Robinhood excludes futures, crypto, and spending account activity from this
report. Monthly PDF statements and tax documents use separate workflows. See
[Robinhood's report instructions](https://robinhood.com/us/en/support/articles/finding-your-reports-and-statements/).

## Open the Robinhood activity CSV in Excel

In Excel, choose **Data → From Text/CSV** and select the downloaded Account
activity file. Choose **Comma** in the delimiter preview if the fields appear
in one column. Check the U.S. dates and USD amounts before loading the data.
Save any spreadsheet edits in a separate `.xlsx` workbook and pass the original
downloaded CSV to Klenodi. The CSV documents activity for the selected period.
For current positions and balances, use the account statement. [Microsoft's CSV import instructions](https://support.microsoft.com/en-us/excel/get-started/import-or-export-text-txt-or-csv-files)

## Preview with a sample CSV

Run the commands from the Klenodi checkout after `make sync`. The repository's
[synthetic Robinhood CSV](https://raw.githubusercontent.com/ricardocabral/klenodi/main/plugins/robinhood-csv/fixtures/activity/input.csv)
includes fractional shares, two identical purchases, cash distributions, and a
bank transfer to review.

```sh
uv run --offline --no-sync klenodi import-statement \
  --portfolio data-sample/portfolio.json \
  --plugin robinhood-csv --plugins-dir plugins \
  --input plugins/robinhood-csv/fixtures/activity/input.csv \
  --dry-run
```

The preview proposes five new activities and zero holdings. Both purchases stay
separate. `import_diagnostics.unsupported_events` lists the `ACH` transfer, and
`history_coverage` is `partial`. The dry run leaves the sample portfolio intact.

## Review and save your own import

Use your existing local workspace in place of the sample. Substitute your CSV
path and workspace root, and run the preview before saving:

```sh
uv run --offline --no-sync klenodi import-statement \
  --data-dir /path/to/your/workspace \
  --plugin robinhood-csv --plugins-dir plugins \
  --input /path/to/robinhood-activity.csv \
  --dry-run
```

Check `preflight`, `dry_run_diff`, and `import_diagnostics`. Compare signed USD
amounts and reported quantities with the original. The importer keeps reported
activity days and separate reported process/settlement dates. Fees, withholding,
and gross or net income basis remain unknown when the CSV supplies only a total.
Option contracts identified by a contract symbol or the expiration, call/put,
and strike in the description appear in diagnostics, including rows marked
`Buy` or `Sell`. Review unsupported rows, missing cash flows, and opening values
before using the import to calculate returns.

After review, run the same command with `--write` in place of `--dry-run`.
Reimporting the same report skips existing activities. Keep one Robinhood account
per destination portfolio and export nonoverlapping date ranges for later runs.
An account type label is not a verified account identity. An overlapping report
can require review even after you receive corrected amounts or quantities.
Follow the [reviewed recovery procedure](../reference/import-diagnostics.md#reviewed-recovery)
if an overlap blocks a write.

For supported columns and transaction codes, see the
[Robinhood CSV plugin reference](../../plugins/robinhood-csv/README.md).
