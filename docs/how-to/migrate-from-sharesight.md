# Migrate your Sharesight trades to local Klenodi files

Use the Sharesight All Trades Report to bring supported buys and sells into a
local Klenodi portfolio. The workflow keeps the original report, shows a
preview before writing, and records consideration and fees in the currencies
the source supplies. The import runs offline after you have exported the file.

## Export one portfolio

1. Open that portfolio in Sharesight and select **Tax → All Trades Report**.
2. Select the date range and **Do not group (Holdings)**. For an initial
   migration, use the whole available history if it is absent from the
   destination.
3. Choose **Export → Spreadsheet**. Save the original export separately.
4. Open a copy in a local spreadsheet editor. Format the **Date** column as
   `YYYY-MM-DD`, then save the report worksheet as a comma-delimited UTF-8 CSV
   with decimal points. Check that the dates in the saved CSV are unambiguous
   and that the original column labels, comments, and footer are present.

Sharesight's report includes trade quantities, prices, brokerage charges,
exchange rates and a converted value. Klenodi uses quantity and unit price to
compute consideration in the instrument currency. It records brokerage
separately and keeps converted values in the original source report for
comparison. The file needs a declared instrument currency. For a reported fee
it also needs a fee currency or the original footer that declares market
currency for brokerage. [Sharesight All Trades Report instructions](https://help.sharesight.com/us/trades_report/)
· [Klenodi plugin reference](../../plugins/sharesight-trades-csv/README.md)

## Preview and verify the example

From a Klenodi checkout after `make sync`, run the preview against the tracked
[synthetic CSV](https://raw.githubusercontent.com/ricardocabral/klenodi/main/plugins/sharesight-trades-csv/fixtures/trades/input.csv).

```sh
uv run --offline --no-sync klenodi import-statement \
  --portfolio data-sample/portfolio.json \
  --plugin sharesight-trades-csv --plugins-dir plugins \
  --input plugins/sharesight-trades-csv/fixtures/trades/input.csv \
  --dry-run
```

The preview proposes **four activities**, with **one split flagged for review**
under `import_diagnostics.unsupported_events`. Two identical USD purchases
each retain 2.25 shares, USD 41.40 of purchase consideration and USD 1.30 in
brokerage. An AUD purchase and a USD sale also appear. The two currencies stay
separate. The preview proposes no current holdings.

## Move your own records

Replace the sample portfolio and input paths with your local paths. Compare the
proposed activity count with supported rows in the source, then compare the
dates, market codes, quantities, consideration and fees. Use the date, reported
market and ticker in diagnostic references to locate flagged rows. Review stock
grants against the original export, especially when comments are unavailable.
Save with `--write` only after the preview matches your evidence. A reviewed
holding link is needed to use these trades for instrument-level performance.
Keep subsequent exports in non-overlapping date ranges. A repeat of the same
report rows skips the existing trades. A different export carrying supported trades on
an already imported date requires identity review. [Reviewed recovery](../reference/import-diagnostics.md#reviewed-recovery)

Download the Sharesight **Taxable Income Report** separately if you need an
income comparison. Use original broker statements to confirm cash receipts and
withholding. The All Trades import covers trade activity and leaves dividends,
cash-account activity, current valuations and tax lots for separate
reconciliation. Avoid mixing data from two Sharesight portfolios or loading
the same trades through both a broker export and Sharesight.
[Sharesight Taxable Income Report](https://help.sharesight.com/us/taxable_income/)
· [Klenodi income guide](summarize-income.md)
