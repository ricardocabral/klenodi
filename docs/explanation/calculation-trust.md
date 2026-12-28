# Calculation Trust and Reconciliation Reports

Trust reports show how Klenodi calculated a portfolio total. Reconciliation
reports identify data gaps and inconsistencies with
[stable issue codes](../reference/reconciliation-codes.md).

## Goals

Each total should trace back to its source amounts, currencies, and FX context.
Stable codes let people and tools use the same findings.

## Components

| Output from `klenodi reconcile` | What to inspect |
| --- | --- |
| `out/reports/holding_trust.{json,md}` | Source amounts, FX evidence, converted amounts, and exclusions. |
| `out/reports/reconciliation.{json,md}` | Findings across the portfolio, including ledger checks. |

## The `Finding` shape

Each structured finding emitted by `aggregate_portfolio` has the following
fields:

```text
code           Stable identifier (see reconciliation codes reference)
severity       info | warning | error
message        Human-readable description
scope          Where in the data model the finding applies (e.g. "holding")
refs           Identifier map, e.g. {"holding_id": "h-petr4"}
observed       Observed values (e.g. holding vs ledger quantity)
expected       Expected condition (e.g. drift_within tolerance)
suggested_fix  How a user can resolve the finding
```

`Finding.to_dict()` omits empty fields, keeping JSON output compact.

## Backward compatibility

`AggregateResult.warnings` remains a list of strings. The sibling `findings`
list contains structured records and defaults to empty.

## How to reproduce a portfolio total

Use the invariant in `holding_trust.json` to check that the included
`base_amount` entries add up to `total_value_base`.

![Example in EUR. 200 JPY at 0.006123 EUR per JPY gives 1.2246 EUR. Add the 10 EUR holding for a total of 11.2246 EUR. The 100 GBP holding is excluded with RECON_FX_MISSING.](../assets/portfolio-total-evidence.png)

Each entry records `source_amount` and `source_currency` from
`holding.market_value`, plus `fx_rate`, `fx_timestamp`, and `fx_source` when
available. Rates come from `fx_rates_to_base` or fall back to
`metadata.fx_rate_to_base` with `TRUST_FX_FALLBACK_USED`. A fallback rate can
have an unknown effective date. `generated_at` is the report time.

`klenodi aggregate --include-trust` prints the holding evidence, findings,
and FX lock under `trust`. Known zeros stay zero, unavailable optional fields
are omitted, and exclusions carry reasons. With `--bundle`, save stdout
separately to keep this evidence alongside the compact replay result.
See the [aggregate CLI reference](../reference/cli.md#validate-aggregate-snapshot).

## See also

- [Reconciliation codes reference](../reference/reconciliation-codes.md) — every issue code.
- [Multi-currency engine](multi-currency-engine.md) — FX resolution.
- `src/klenodi/aggregate.py` — emission sites for each finding.

## Current values, history, and corrected events

Current totals use holdings' market values at calculation precision. Report
plugins format the result. Activity cashflows feed consistency checks. The
calculation requires a valid reporting currency.

Strategic bucket totals retain their policy dimensions. To avoid double
counting across dimensions, `__unallocated__` reports the remainder for the
dimension with the largest total. Ties use the alphabetically first dimension.

Ledger findings identify the activities and show expected and observed deltas.
A position of 3 against a covered buy of 2 is a mismatch. Quantity checks
return `not_computable` when account, period, opening, or trade-basis evidence
is missing, even if the quantities match.

Schema 2.0 corrections append a linked replacement and preserve the original.
Calculations use the latest replacement once. Uncorrected 1.x remains supported.
See [manual entry and corrections](../how-to/enter-and-correct-activities.md).

To reproduce a historical total, use the original holdings and saved
`metadata.fx_lock` from that observation. Current reconciliation uses current
holdings.

Run `klenodi reconcile --data-dir data --out-root out` or add `--reconcile` to
an import write. Import previews print candidate quality and coverage summaries.
Quarto renders the same core trust results and links to the local files.
