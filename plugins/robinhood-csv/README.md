# Robinhood U.S. activity CSV

Import trades, cash dividends and cash interest from a U.S. Robinhood **Account
activity report** for an individual brokerage account. The plugin reads the
downloaded file locally and creates activity records. It requires no Robinhood
credentials or network access.

The [Robinhood activity guide](../../docs/how-to/import-robinhood-activity.md)
shows how to view the official CSV in Excel, preview a synthetic CSV, and
review the results before writing.

## Download the report

1. In Robinhood, open **Account → Reports and statements → Reports**.
2. Choose **Generate new report**. Select your individual brokerage account and date range.
3. When the report is ready, download the original CSV.

The plugin expects the activity, process and settlement date columns, instrument,
description, transaction code, quantity, price and amount, with U.S. dates
(`M/D/YYYY`) and USD amounts. It also accepts saved exports with the optional
`Account Type` and `Suppressed` columns. A declared account type must be
`Individual`. If the column is absent or empty, confirm that you selected the
individual brokerage account when exporting. Retirement accounts, including
IRAs, are outside the supported scope.

[Robinhood instructions](https://robinhood.com/us/en/support/articles/finding-your-reports-and-statements/) ·
[Public nine-column layout example](https://github.com/GrantBirki/ghostfolio/blob/main/docs/imports/robinhood.md) ·
[Public layout with optional columns](https://trademetria.com/integrations/robinhood) ·
[Public extended-layout example](https://github.com/thejustinwalsh/yacht-club/blob/f5e3da0acef6521ed4f6c845616f22c5dc25d93f/packages/domain/test/robinhood-activity.test.ts#L12-L32)

## Preview an import

From the Klenodi checkout, preview the tracked synthetic report.

```sh
uv run klenodi import-statement \
  --portfolio data-sample/portfolio.json \
  --plugin robinhood-csv \
  --input plugins/robinhood-csv/fixtures/activity/input.csv \
  --dry-run
```

For a real import, point `--portfolio` to your portfolio and `--input` to the
downloaded CSV. Review the activity counts and `import_diagnostics.unsupported_events`
before rerunning with `--write` in place of `--dry-run`.

## Coverage and evidence

- `Buy` and `Sell` import the reported share quantity and signed USD amount.
  `CDIV` and `INT` import cash dividends and interest. A separately reported
  reinvestment purchase and its cash dividend are distinct events.
- Options, transfers, corporate actions, other transaction codes and suppressed
  rows appear under unsupported events. `Buy` and `Sell` rows require review if
  the instrument uses an option contract symbol or the description reports an
  expiration date, call or put, and strike. A malformed supported row with an
  invalid number or date fails the import.
- Each activity uses the reported activity day. UTC midnight represents that
  calendar day at day precision. Optional reported process and settlement days
  remain metadata. The normalized statement timestamp is the last observed
  activity day. The file supplies no execution time, holdings, cash balance,
  account identifier, or coverage dates.
- Reported USD amounts retain their sign. The plugin preserves a reported price
  as metadata and leaves separate fees, withholding and dividend gross/net
  basis unknown. Free-text descriptions are omitted from the resulting records.
- Use CSVs from **one Robinhood account per Klenodi portfolio**. The report has
  no source event ID or verified account ID. Identical source rows within one
  file remain separate occurrences. Reimporting the same report, even reordered,
  skips those occurrences. Export nonoverlapping periods for subsequent imports.
  An overlapping export with the same activity date, code and ticker requires
  [reviewed recovery](../../docs/reference/import-diagnostics.md#reviewed-recovery),
  including when the report changes the amount or quantity.
