# Summarize received dividends and interest

Track dividends and interest received across brokerages with Klenodi's free,
open-source income report. It groups posted payments by month and currency
and records which gross or net amounts your evidence supports. Import a statement
first using the [statement guide](import-a-statement.md). The calculation runs
offline and requires no provider account or API key.

## Generate reports

```bash
uv run klenodi income --data-dir data --out-root out \
  --start 2026-01-01 --end 2026-12-31
```

The command prints JSON and writes JSON and Markdown reports under
`out/reports`. Use `--format json` or `--format markdown` to choose an artifact
format, or `--out-dir out/income` to choose a destination. In a registered
workspace, add `--portfolio-name <name>` to select a portfolio and isolate its
report directory. The command leaves canonical portfolio files and import logs
unchanged.

Open the Markdown artifact to inspect monthly and yearly totals. Each currency
has its own row; compare EUR with EUR and BRL with BRL. Income is not converted
using today's exchange rate. Dates use the calendar day in each event's
`effective_at` timestamp, including its stated offset; the filter endpoints are
inclusive. This date is the imported accounting/effective date, not proof that
cash became available that day.

## Reconcile dividends from two brokerages

Use the [synthetic portfolio](../../data-sample/received-dividends/portfolio.json)
and [income plan](../../data-sample/received-dividends/income-plan.json) from the
repository root after setup. The files contain two posted dividends, a separate
withholding entry, and an announcement without a reviewed payment link.

```sh
scratch=$(mktemp -d)
sample=data-sample/received-dividends

uv run --offline --no-sync klenodi income \
  --portfolio "$sample/portfolio.json" \
  --income-plan "$sample/income-plan.json" \
  --start 2026-02-01 --end 2026-02-28 \
  --out-dir "$scratch/income"
```

Open `income.md` in the output directory. The USD row shows 47.60 gross and
47.60 net because the source states zero withholding. The BRL row shows 86.40
gross and an unavailable net amount. The standalone BRL 12.96 withholding is
retained in the ledger, and the report leaves its linkage unresolved. See
`events` in `income.json` for the activity and account IDs to trace back to the
portfolio and statement. The BRL 32.15 announcement appears separately under
**Announced income**. [Read the guide in Portuguese](conferir-dividendos-recebidos.md).

## Check incomplete amounts

Inspect the report diagnostics before treating a subtotal as complete. A missing
withholding amount does not establish zero tax: an income event may have known
gross income and unavailable net receipts. An explicit zero withholding is a
known amount. Cross-currency fees or taxes remain separate evidence and are not
subtracted without a conversion contract.

The event rows retain asserted account, holding, instrument and asset-type
references so you can trace each payment to the ledger. Correct a mistaken
entry with the [auditable correction workflow](enter-and-correct-activities.md),
then regenerate the income report. Only the current effective event contributes;
the original remains stored for inspection.

Only posted dividend and interest events enter these received-income totals.
Pending events are not assumed to be announced distributions. Cancelled events,
transfers, contributions, generic income and reinvestment purchase legs are
excluded. The associated posted dividend remains income when it is reinvested.
For files imported with an older importer, preview a reimport of the original
source and inspect the resulting basis and withholding evidence before relying
on gross/net comparisons. Alternatively, correct the activity explicitly.
Unmarked historical events follow the canonical gross convention; the report
cannot infer their original source columns. Importer-specific semantics are
documented for [Portfolio Performance](../../plugins/portfolio_performance_csv/README.md#received-income-semantics),
[Wealthfolio CSV](../../plugins/wealthfolio_activity_csv/README.md#received-income-semantics),
[Wealthfolio JSON](../../plugins/wealthfolio_export_json/README.md#received-income-semantics),
[IBKR](../../plugins/ibkr_flex_xml/README.md#received-income-semantics), and
[B3](../../plugins/b3-consolidado-mensal/README.md).

Coverage depends on your imports: an empty report is not evidence that no income
was owed or paid. Tax filing remains outside this report.

## Compare announcements with actual payments

Pass a local [versioned income plan](../reference/income-plan.md) to keep announced
entitlements and scenario estimates separate from received money:

```bash
uv run klenodi income \
  --portfolio tests/fixtures/income_planning_portfolio.json \
  --income-plan tests/fixtures/income_plan.json \
  --out-dir out/income-planning
```

These tracked synthetic inputs need no account, API key, or network connection.
The example has USD 50 of received gross income, a USD 50 announcement, and a
separate USD 999 scenario estimate. Actual received income stays USD 50. The
declared USD 1,000 constant cost basis produces a 5% yield for its explicit
2026 period; this is not an annualized forecast or a tax-lot calculation.

Inspect the JSON `planning` object or the Markdown sections for announcements,
estimates, payment reconciliation, and yield on cost. Each announcement includes
a source, revision, scope, and payment date. Ex and record dates can be retained
when supplied. A per-unit announcement needs explicit entitlement evidence;
today's holdings do not establish historical eligibility.

Only reviewed `payment_links` match an announcement to an imported activity.
Do not create links merely because dates or amounts look alike. Repeated links
and refreshes do not add income; corrections resolve to the effective activity.
A reinvestment purchase is not another dividend payment. Unlinked or unavailable
results describe uncertain evidence, not proof of a missing or delayed payment.

For a payment made in installments, add a reviewed link for each receipt as
its statement becomes available. A USD 50 gross announcement with one linked
USD 20 gross receipt shows `partial` and USD -30 in
`received_minus_expected`. If a second broker reports USD 25 net with USD 5
withheld, linking that receipt brings the comparable gross total to USD 50.
For a multi-account entitlement, choose an exact historical scope shared by
the receipts, such as a common asserted instrument. If the entitlement is
account-specific, keep that account in the scope. Check `payment_details` in
the reconciliation JSON for the effective activity, account, source and charges
behind each linked receipt.

After a correction, rerun the command with the same dates and income plan.
`linked_payment_correction_incompatible` calls for reviewing the assignment
against the effective activity's changed facts. For
`linked_payment_basis_unavailable`, check the recorded withholding and fees
before comparing net and gross. The report shows the subtotal from usable
linked receipts while the comparison remains unavailable.

Use the plan's `cost_bases` only when the declared method, period, source,
currency, and statement coverage are supported. The initial method is
`declared_constant_cost`, with no automatic FX conversion or annualization.
Missing basis, unknown income, incomplete coverage, or capital changes that
invalidate the constant denominator make yield unavailable with an explanation.
The report distinguishes gross income from net receipts instead of treating
missing withholding as zero.

You can also place the same plan object under
`portfolio.extensions.rikdom_income_plan` for report generation. An explicit
`--income-plan` overrides the embedded plan. Invalid supplied plans stop the
income command before artifact writes. Neither path creates activities, changes
holdings, or changes realized returns. Keep canonical inputs and plan files
separate from artifact filenames.

See the [income CLI reference](../reference/cli.md#income) for flags and the
amount-basis contract.
