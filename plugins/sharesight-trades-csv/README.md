# Sharesight All Trades Report CSV

Import ordinary buys and sells from the Sharesight All Trades Report after
saving the worksheet as a comma-delimited UTF-8 CSV on your computer. The
plugin reads the file locally and needs no Sharesight credentials.

## Supported report

Open one Sharesight portfolio. In **Tax → All Trades Report**, select the date
range, choose **Do not group (Holdings)**, and export as **Spreadsheet**. Keep
the original and work from a copy. In the worksheet, format the **Date** column
as four-digit year, month and day (`YYYY-MM-DD`). Save the worksheet as a
comma-delimited UTF-8 CSV with a decimal point for numeric amounts. Check the
date text in the saved CSV. Keep the column labels and the report's footer.
The [official Sharesight export instructions](https://help.sharesight.com/us/trades_report/)
and a [public sanitized legacy report](https://github.com/cgt-calc/capital-gains-calculator/blob/main/tests/sharesight/data/inputs/All%20Trades%20Report%20-%20Test.csv)
document the source used for this workflow.

| Field | Accepted column labels | Interpretation |
| --- | --- | --- |
| Instrument | `Market` or `Market Code`, `Code` | `instrument.reported_ticker` and `instrument.sharesight_market` preserve the reported instrument. Instrument-level performance requires a reviewed holding link. |
| Trade | `Type`, `Date`, `Quantity` or `Qty` | Buys have a positive quantity and sells a negative source quantity. The ledger stores the positive size and type. The source date is recorded with day precision. |
| Consideration | `Price *` or `Price`, `Currency` or `Instrument Currency` | Absolute quantity multiplied by the positive unit price in the explicitly reported instrument currency, before brokerage. |
| Brokerage | `Brokerage *` or `Brokerage`, optional `Brokerage Currency` | A reported amount, including an explicit zero, is a separate fee. An empty amount stays absent. If the report has no fee-currency column, the legacy footer must explicitly declare market currency to import a reported fee. |
| Converted value | `Exchange Rate` or `Exch. Rate`, `Value` | The original export retains these columns. The importer calculates consideration in the instrument currency and applies no FX. |

Keep portfolio-currency valuations, cash movements, dividends, and tax
withholding as separate evidence. The All Trades import adds activities with
partial history coverage and flags unsupported types, FX account rows, and
identified option or stock activity rows for review. It leaves holdings and tax
lots unpopulated. Use only exports from one Sharesight portfolio per destination.
The report does not establish a source portfolio ID or transaction IDs.
Keep the `Comments` column. The importer uses the `Stock Activity` marker to
identify stock grants for review, so grants with omitted markers need manual
review. Unsupported event references include the date and available market and
ticker to help locate them in the CSV.

Dates in the fixture are synthetic ISO dates. The report layout and the
market-currency footnote reflect the linked public sample. The documented
column aliases correspond to the [newer report labels](https://cgt-calc.uk/brokers/sharesight/#export-the-reports).
A report showing only `Brokerage Currency` needs explicit instrument currency
evidence before it can be imported.

## Preview and overlap checks

From an installed Klenodi checkout, run:

```sh
uv run --offline --no-sync klenodi import-statement \
  --portfolio data-sample/portfolio.json \
  --plugin sharesight-trades-csv --plugins-dir plugins \
  --input plugins/sharesight-trades-csv/fixtures/trades/input.csv \
  --dry-run
```

The preview proposes four trades and reports one split for review. It proposes
no holdings. The two identical buy rows remain distinct. The separate
[AUD and USD consideration and fees](fixtures/trades/input.csv) can be checked
against the reported quantities and prices.

For your own records, preview first, then use `--write` with your destination
portfolio after reviewing the date, market, quantities, currencies, charges
and diagnostics. Reimporting the same report rows, even in a different
row order, leaves the ledger unchanged. A different CSV with supported trades
on a previously imported date triggers identity review. Use non-overlapping
date ranges. If a correction has shifted a date or the trade already exists
from another source, review it against the ledger before importing. See the
[reviewed recovery procedure](../../docs/reference/import-diagnostics.md#reviewed-recovery).

For a step-by-step migration checklist and guidance on what to keep from other
reports, see [migrate from Sharesight](../../docs/how-to/migrate-from-sharesight.md).
