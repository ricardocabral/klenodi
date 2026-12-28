# Fidelity source/input plugin

Imports Fidelity Activity & Orders History and normalized statement CSVs into
Klenodi canonical statement JSON.

## Fidelity Activity & Orders History CSV

Download **History** from **Activity & Orders** on Fidelity.com. The importer
accepts the USD columns such as `Amount ($)` and the generic `Amount` variant
with currency/exchange columns. Header order is flexible. `Run Date`, `Action`,
`Symbol`, `Description` (or `Security Description`), `Quantity` and `Amount`
are required columns. `Account Number`, `Settlement Date`, `Price`, `Commission`
and `Fees` are read when available. The importer accepts a UTF-8 BOM, blank
lines, and Fidelity's informational footer. Each non-footer row must match the
header width. [USD export layout](https://github.com/vroonhof/opensteuerauszug/blob/main/src/opensteuerauszug/importers/fidelity/TECHNICAL.md#transactions-file-csv-format) · [Generic export layout](https://infinitekind.tenderapp.com/discussions/general-questions/249501-fidelity-access/page/9?force_mobile=1)

The plugin maps posted USD actions to the following activity types.

| History action | Activity |
| --- | --- |
| `YOU BOUGHT`, `REINVESTMENT` | `buy` |
| `YOU SOLD` | `sell` |
| `DIVIDEND RECEIVED`, `INTEREST EARNED` | `dividend`, `interest` |
| `ANNUAL FEE`, `ADVISORY FEE`, `ADVISOR FEE`, `FEE CHARGED` | `fee` |
| `ELECTRONIC FUNDS TRANSFER RECEIVED`, `DIRECT DEPOSIT` | `transfer_in` |
| `ELECTRONIC FUNDS TRANSFER PAID`, `DIRECT DEBIT` | `transfer_out` |
| `NON-RESIDENT TAX`, `ADJ NON-RESIDENT TAX`, `FOREIGN TAX PAID`, `FOREIGN TAX WITHHELD`, `TAX WITHHELD`, `TAX REFUND` | `tax_withheld` |

Actions may include trailing security or account text. The importer uses
`Run Date` as the event day and stores the reported settlement day separately.
Trade `Amount` is signed cash after charges. Klenodi records the signed
principal and the combined commission and fees separately, with the original
cash amount and charges in activity metadata. [Fidelity History amount and fee mapping](https://cgtcalculator.io/broker/fidelity)

Dividend and interest retain the signed reported amount and charges. A dividend
and its reinvestment appear as separate activities when Fidelity lists both rows.

Positions, running balances, and tax lots are outside this import. Option
contracts, short positions, FX trades, core cash sweeps, corporate actions, transactions with
nonzero accrued interest, and unrecognized actions appear in diagnostics. Review
unsupported rows and the reported facts before using the result. Malformed date
or numeric fields on supported rows fail with the CSV line number. Coverage
is `partial` when unsupported rows occur and otherwise `unknown`.

Activity IDs distinguish identical payments in one document. Repeating the
same document, including reordered rows, keeps both payments without adding
duplicates. Changed input that overlaps an anonymous event signature requires
[identity review](../../docs/reference/import-diagnostics.md#reviewed-recovery).
When `Account Number` is absent, use a portfolio dedicated to one Fidelity
account. A potential match between numbered and unnumbered History rows
requires review. Two distinct reported accounts can retain identical payments.
Compare any activity previously imported through normalized CSV or
another account scope before importing the same period again.

See the [offline Fidelity import guide](../../docs/how-to/import-fidelity-csv.md)
for the native CSV preview, writes, and income report.

## Normalized statement CSV

The normalized statement CSV dialect continues to support a single file of mixed
record types from a statement conversion or ETL script.

Each `record_type` uses its own columns.

- `account`: `record_type`, `account_number`, optional `account_name`, `account_type`, `statement_date`, `currency`
- `position`: `record_type`, `account_number`, `symbol`, `description`, `quantity`, `market_value`; optional `security_type`, `cusip`, `currency`
- `cash`: `record_type`, `account_number`, `cash_balance`; optional `currency`
- `transaction`: `record_type`, `account_number`, `date`, `action`, `amount`; optional `symbol`, `description`, `quantity`, `fees`, `reference_id`, `currency`

The normalized dialect maps these action patterns.

- buy / purchase / reinvestment -> `buy`
- sell / redemption -> `sell`
- dividend -> `dividend`
- interest -> `interest`
- fee / commission / advisor -> `fee`
- deposit / contribution / transfer in -> `transfer_in`
- withdraw / distribution / transfer out -> `transfer_out`

## Usage

```bash
klenodi import-statement \
  --plugin fidelity \
  --plugins-dir plugins \
  --input plugins/fidelity/fixtures/activity-history/input.csv \
  --portfolio data-sample/portfolio.json --dry-run
```

Use your own portfolio and rerun with `--write` to save a reviewed import.

## Fixtures

- `fixtures/activity-history/` models the native History CSV with two identical dividends, a buy, a reinvestment, withholding, and an unsupported option trade.
- `fixtures/taxable-brokerage/` models an individual taxable brokerage account with stocks, ETFs, cash, buys, sells, dividends, interest, and fees.
- `fixtures/retirement-ira/` models a traditional IRA pattern with mutual funds, core money-market holdings, contribution, reinvestment, and distribution activity.
- `fixtures/invalid-amount/` verifies failure handling for malformed transaction amounts.

## Known gaps

- PDF parsing is not supported.
- The normalized dialect retains unrecognized actions as `other`. The History dialect reports them as unsupported events.
- Import one file per run. Use nonoverlapping periods for later exports.
- For another layout, convert and review it against the normalized row contract above.

## Received income and replay

In the normalized dialect, dividend, interest and generic `Income`/`Income Adjustment` rows preserve signed
amounts. Their CSV `amount` does not declare gross versus net, so these events
carry `metadata.rikdom_income = {"version": 1, "amount_basis": "unknown"}`.
Reported income fees keep their signs and explicit zero values; absent fees and
withholding are not filled with zero. Fees use the transaction currency. An
explicit invalid transaction currency is rejected; an omitted currency retains
the existing account-currency/USD convention.

Explicit withholding, `Tax`, `Taxes`, `Tax Withheld` and `Tax Refund` actions map
to separate signed `tax_withheld` events, before dividend/interest matching.
Instrument words such as `TAXF` and `Tax-Exempt Bond` are not tax actions. No
withholding rows are linked to dividends automatically. Attached tax amounts,
separate fee currencies and explicit gross/net amounts require reviewed canonical
JSON through `normalized-statement-json`.

Normalized CSV activity IDs and idempotency keys remain stable, including previously
positive-normalized negative income. Conflicting rows sharing that legacy
identity fail instead of losing a correction. Duplicate confirmed references
with different source fingerprints retain the existing digest-ID fallback.
Source identity metadata allows import preflight to block economic rewrites of
legacy stored rows for review; use an auditable canonical correction for such a
change. Repeated imports of unchanged output do not add or update events.
