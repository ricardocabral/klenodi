# Import Vanguard investment OFX or QFX into Klenodi

Use the bundled `vanguard` plugin to bring holdings and transactions from a
Vanguard investment OFX or Quicken Web Connect QFX into a local portfolio.
The import works offline with a saved file and needs no broker credentials.

## Download one account's investment activity

1. Sign in to Vanguard and open **Activity → Download center**. If your
   navigation shows **Transact**, open **Transaction history** there first.
2. Select **Quicken — All funds to a single account**, choose one brokerage
   account and your date range, then save the file.
3. Use the saved `.qfx` or an investment `.ofx` file you already have. Keep the
   original file for review.
   [Vanguard technical support](https://investor.vanguard.com/technical-support) · [Vanguard's download steps](https://community.quicken.com/discussion/comment/20587557)

Export each account separately. The plugin uses the first reported account ID
to associate the holdings and transactions in a file. A banking-only OFX,
Vanguard's direct spreadsheet download, and PDF statements use different
formats. Available sections and date ranges depend on the export.

## Preview and repeat an import

Run from the Klenodi checkout after `make sync`. The
[synthetic Vanguard OFX](https://raw.githubusercontent.com/ricardocabral/klenodi/main/plugins/vanguard/fixtures/ofx-brokerage/input.ofx)
contains two fund positions, cash, a buy, a sell, a dividend, interest, and a fee.

```sh
demo=$(mktemp -d)
cp data-sample/portfolio.json "$demo/portfolio.json"

import_vanguard() {
  uv run --offline --no-sync klenodi import-statement \
    --data-dir "$demo" --out-root "$demo/out" --plugins-dir plugins \
    --plugin vanguard --input plugins/vanguard/fixtures/ofx-brokerage/input.ofx "$1"
}

import_vanguard --dry-run
```

The preview shows `holdings.inserted: 3`, `activities.inserted: 5`, and
`import_diagnostics.history_coverage` of `unknown`. Write to the temporary
portfolio and repeat the import.

```sh
import_vanguard --write
import_vanguard --write
```

The first write inserts three holdings and five activities. The second inserts
and updates zero, skips three holdings, and skips five activities. In the
temporary `portfolio.json`, the dividend reports USD 35.55 and the interest
reports USD 1.22.

```sh
uv run --offline --no-sync klenodi income \
  --data-dir "$demo" --start 2026-03-01 --end 2026-03-31 \
  --out-dir "$demo/income"
```

Open `$demo/income/income.md`. March has two USD income events. Gross, net, withholding, and income fee amounts remain unavailable because
the export supplies only a single cash amount per income row. See
[how Klenodi reports received income](summarize-income.md).

## Review and save your own import

Repeat the preview with `--input` set to your saved file and `--data-dir` set
to your workspace. Compare reported quantities, cash, dates, and transaction
amounts with the Vanguard download. Review `preflight`, `dry_run_diff` and
`import_diagnostics` before rerunning with `--write`.

The importer records positions and available cash when present in the
investment statement. It supports common fund and share trades, dividends,
interest, and expenses. Review unsupported transactions, such as transfers,
reinvestments and corporate actions, and any missing periods before relying on
the imported history. For supported OFX and normalized CSV records, see the
[Vanguard plugin reference](../../plugins/vanguard/README.md).
