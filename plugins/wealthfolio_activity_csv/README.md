# wealthfolio_activity_csv

Pluggy `source/input` plugin that imports Wealthfolio activities from the activity CSV
format. Use this plugin for the standalone Activities CSV. Use
[`wealthfolio_export_json`](../wealthfolio_export_json/README.md) for the JSON export shape described there.

## Expected Input

The CSV accepts the legacy export columns below.

- `date` (ISO 8601 or `YYYY-MM-DD`)
- `symbol` (or `ticker`)
- `quantity`, `unit_price`, `amount` (any of these may be present)
- `currency`
- `activity_type` (BUY, SELL, DIVIDEND, INTEREST, DEPOSIT, WITHDRAWAL, FEE, …)
- `fee`
- `account_id`, `comment`, `is_draft`, `id`

The delimiter is detected from the header. The semicolon dialect uses comma
decimals and dot grouping; the comma, tab and pipe dialects use dot decimals
and comma grouping. Numeric values never select their own locale. Dates use
ISO 8601. Dates without a timezone use UTC.

The current native Activities CSV includes `accountId`, `activityType`,
and `assetSymbol`. The importer requires each row's exported `id` and `status`,
uses `assetSymbol` as the ticker, and uses `id` to recognize the same
activity on reimport. The native `symbol` is an internal asset identifier.

| Wealthfolio status | Klenodi status |
| --- | --- |
| `POSTED` | `posted` |
| `DRAFT`, `PENDING` | `pending` |
| `VOID` | `cancelled` |

Blank or unknown native statuses and missing native amounts stop the import
before writing. Legacy files use `is_draft` where present and retain their
signed amounts. For supported native trades, Klenodi checks the reported
cash total against the quantity, unit price, and charges. It records the
consideration separately from fees and retains the reported total in
`metadata.wealthfolio_reported_amount`. A buy with a total of 42 and a fee
of 2 records consideration of 40 and a fee of 2. Cash transfers keep
reported charges separate from the principal. Standalone taxes are recorded as
charges. A native `TAX_REFUND` is recorded as a reimbursement.

For a derivative, an asset-linked transfer, or a trade whose cash total cannot
be reconciled from the CSV values, verify the cash movement against the original
statement and prepare a
[reviewed normalized input](../normalized-statement-json/README.md).
[Wealthfolio export source](https://github.com/afadil/wealthfolio/blob/9de018c185a27e31bad5def2b023323004baf166/crates/core/src/exports/service/accounts.rs#L115-L131) ·
[Wealthfolio activity fields](https://wealthfolio.app/docs/concepts/activity-fields/)

## CLI Example

```bash
uv run klenodi import-statement \
  --plugin wealthfolio_activity_csv \
  --plugins-dir plugins \
  --input plugins/wealthfolio_activity_csv/fixtures/native-activities/input.csv \
  --portfolio tests/fixtures/portfolio.json --dry-run
```

The [synthetic native CSV](fixtures/native-activities/input.csv) contains eight
activities. The received-income report includes the posted example dividend of
USD 85 net and excludes the draft, pending and void dividends.

## Received income semantics

`INCOME` maps to generic `income`, separately from known `DIVIDEND` and `INTEREST`.
Source tax and tax-refund events map to `tax_withheld`. IDs are preserved,
and standalone taxes remain separate from income rows.

An explicit income amount is marked
`metadata.rikdom_income = {"version": 1, "amount_basis": "net"}`. Wealthfolio's
[official Activity Fields documentation](https://wealthfolio.app/docs/concepts/activity-fields/)
defines Amount as the final cash received, with fees and taxes already included.
The source `tax` field becomes `withholding_tax`; fees/taxes retain signs and
explicit zeros in the activity currency. Missing withholding remains unknown.
Legacy quantity/price-derived income remains supported with basis `unknown`:
those fields alone do not establish a final cash amount. Invalid supplied money
fails visibly instead of falling back to a derived amount.

Existing unmarked canonical activities need reimport or explicit correction to
acquire basis evidence. The importer does not migrate stored portfolios or claim
all historical Wealthfolio export versions have identical semantics.

For anonymous CSV rows, the newly supported `tax` column is excluded from the
legacy ID hash so reimport enriches the existing row. Rows that differ only in
tax retain the legacy identity collision; supply stable source IDs to distinguish
them.
