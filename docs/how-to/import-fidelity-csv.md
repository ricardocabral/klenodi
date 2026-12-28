# Import Fidelity Activity & Orders CSV into Klenodi

Use the bundled `fidelity` plugin to record posted trades, dividends, and other
supported USD activity from a Fidelity U.S. brokerage account. After you download
the CSV, the import and income report run offline without Fidelity credentials.

## Download your History CSV

1. In Fidelity's portfolio view, open **Activity & Orders → History**.
2. Choose the account and date range. Under **All Accounts**, the CSV can
   include an `Account Number` for each row. A single-account export can omit
   the column.
3. Click the download icon and choose **Download as CSV**. Keep the original file.
   [Fidelity account history help](https://www.fidelity.com/customer-service/account) · [Fidelity's CSV download steps](https://www.reddit.com/r/fidelityinvestments/comments/1wzo38d/how_to_export_ytd_account_activity/)

Check that the header includes `Run Date`, `Action`, `Symbol`, `Description`
(or `Security Description`), `Quantity`, and `Amount` (or `Amount ($)`).
The importer reads transaction history. Positions CSV, PDF statements, and
pending orders use separate formats.

## Preview and repeat an import

Run from the Klenodi checkout after `make sync`. The
[synthetic Fidelity History CSV](https://raw.githubusercontent.com/ricardocabral/klenodi/main/plugins/fidelity/fixtures/activity-history/input.csv)
has two matching dividend rows, a share purchase, a reinvestment, a withholding
payment, and an option trade.

```sh
demo=$(mktemp -d)
cp data-sample/portfolio.json "$demo/portfolio.json"

import_fidelity() {
  uv run --offline --no-sync klenodi import-statement \
    --data-dir "$demo" --out-root "$demo/out" --plugins-dir plugins \
    --plugin fidelity --input plugins/fidelity/fixtures/activity-history/input.csv "$1"
}

import_fidelity --dry-run
```

The preview shows `activities.inserted: 5` and `holdings.inserted: 0`. The option
trade appears in `import_diagnostics.unsupported_events` with its CSV line, and
`history_coverage` reports `partial`. Write to the temporary portfolio twice to
verify repeat imports.

```sh
import_fidelity --write
import_fidelity --write
```

The first write inserts five activities. The second inserts zero, updates zero,
and skips all five. Both USD 9.25 dividend rows remain in `portfolio.json` with
distinct IDs. The reinvestment is a buy, and the USD −1.42 withholding is a
separate `tax_withheld` activity. For the March 5 purchase, the USD −100.30
reported cash movement becomes USD −100.00 of principal and USD 0.30 of charges.

```sh
uv run --offline --no-sync klenodi income \
  --data-dir "$demo" --start 2026-03-01 --end 2026-03-31 \
  --out-dir "$demo/income"
```

Open `$demo/income/income.md`. March has two USD dividend events with zero
reported fees. Gross, net, and linked withholding are unavailable because the
export supplies one reported amount per dividend and no link to the separate
tax entry. See the [income reporting guide](summarize-income.md).

## Review and save your own CSV

Point `--data-dir` and `--input` at your workspace and downloaded CSV. Review
`preflight`, `dry_run_diff`, and `import_diagnostics` with `--dry-run` first.
Compare reported dates, amounts, and quantities with Fidelity History, then
rerun with `--write`. The importer uses `Run Date` as the event day and keeps
a reported settlement date separately. It ignores the running cash balance
and leaves history completeness unestablished.

For a CSV without `Account Number`, dedicate the destination portfolio to one
Fidelity account. Use the same export layout and account selection on later runs.
If a matching payment appears with and without an account number, Klenodi
blocks the ambiguous import in either order. Download both periods with the
same account detail and reconcile the overlapping rows before retrying.
Plan future exports with nonoverlapping date ranges. A changed document with
overlapping anonymous rows can block the write. Follow the
[reviewed recovery procedure](../reference/import-diagnostics.md#reviewed-recovery)
if you confirm an additional event or correction. Check for overlapping activity
your workspace already holds from another layout or importer before saving.

See the [Fidelity plugin reference](../../plugins/fidelity/README.md) for the
supported actions, normalized CSV format, and limits.
