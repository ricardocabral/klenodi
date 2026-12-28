# Performance Methodology

Klenodi reports linked TWR when it has valuations around each external cashflow
and estimates TWR with Modified Dietz when those boundaries are unavailable.
It calculates MWR with XIRR. See [compute portfolio returns](../how-to/compute-performance.md)
for commands.

## Why two return measures

- **Time-weighted return (TWR)** isolates investment performance for comparing
  portfolios or strategies.
- **Money-weighted return (MWR)** accounts for how much money you invested and
  when, so you can compare your outcome with a personal target.

Both use the same activity ledger and snapshot history. See a
[worked comparison](../how-to/compare-twr-and-mwr.md).

## Linked subperiod TWR

Multiply the growth factors between external cashflows. The before and after
valuations define where each subperiod ends and the next begins.

![The portfolio grows from 100 to 110, receives a contribution of 50, and grows from 160 to 176. Linked TWR multiplies the two growth factors, 110 divided by 100 and 176 divided by 160, for a period return of 21 percent.](../assets/linked-twr-example.png)

```
1 + TWR = (first_pre_flow / opening_value)
          × (next_pre_flow / previous_post_flow) × ...
          × (terminal_value / last_post_flow)
```

A withdrawal of 50 leaves 60 after the flow. Growth to 66 gives the same 21%
period return. Klenodi combines same-instant flows before checking the valuation
difference. With zero external flows, the bookend ratio suffices.

The [flow valuation sidecar](../reference/performance-output.md#explicit-cashflow-valuation-evidence)
declares currency, source, and rounding tolerance. Ordinary snapshots lack the
explicit flow boundaries. Missing or inconsistent boundaries trigger a labeled
Dietz estimate when the inputs support one. Invalid capital can leave TWR
unavailable. Exact linked TWR requires usable flows, dated foreign FX, and
resolved transfer identities.

## Modified Dietz approximation

```
denom = start_value + Σ w_i · CF_i
TWR   = (end_value − start_value − Σ CF_i) / denom
where w_i = (period_end − cf_time) / (period_end − period_start)
```

Modified Dietz needs opening and closing values and dated external cashflows.
Large cashflows near a period boundary can reduce accuracy. The legacy
`twr_pct` contains Dietz. Read the selected estimate or linked return in
`twr_return_pct` and its method in `twr_method`.

## XIRR (MWR)

The MWR is the IRR of the irregular cashflow stream `[start_value (negative
at period_start), … external CFs (sign-flipped to investor perspective) …,
end_value (positive at period_end)]`.

Implementation: Newton's method with bisection fallback over `[-0.999999,
10.0]`. A sign change alone does not guarantee a solution within that range; an
unsolvable series yields an unavailable MWR.

`mwr_pct` is annualized using a 365-day year; short windows extrapolate.

## What counts as a cashflow

Only **external** activity events feed the cashflow series — see the
[external vs. internal cashflows](../reference/performance-output.md#external-vs-internal-cashflows)
table. Internal events (`buy`, `sell`, `dividend`, etc.) reshape value
within the portfolio and would double-count if added to the series, since
the next snapshot already reflects them. Instrument returns use a different
boundary: purchases and distributions cross between the investor and the
instrument. See [per-instrument output](../reference/performance-output.md#per-instrument-output).

## Historical FX completeness

With `--historical-fx`, each foreign external cashflow uses a selected local
observation at its effective timestamp. Missing, stale, or invalid conversion
evidence makes affected returns and net contributions unavailable; skipping that
cashflow would misstate investment growth. Other account/bucket scopes can remain
usable when their own inputs are complete. The supplied snapshot and flow-boundary
valuations still need independent reporting-currency evidence.

The same [dated FX resolver](../reference/historical-fx.md) converts benchmark
bookends. [Comparable excess return](../reference/benchmark-fx.md) additionally
requires matching windows, sourced total-return inputs, and complete active
composite components. A window with only one snapshot cannot establish a return;
a malformed optional benchmark becomes unavailable without discarding usable
portfolio results.

## Contributions versus residual investment growth

The growth bridge shows the change in supplied values after net contributions.

```text
investment result = closing value - opening value - net external cashflow
```

With opening 100, contributions 30, withdrawals 10, and closing 150, the
residual is 30. It already includes any income, fees, and taxes reflected in
the supplied values and cashflows.

The bridge can accompany a Dietz estimate because it needs only usable
bookends and complete, unapproximated external cashflow conversion. Skipped
flows, undated FX, and unresolved transfers make the bridge unavailable.
`complete` applies to arithmetic over the supplied inputs. See the
[bridge contract](../reference/performance-output.md#residual-growth-bridge)
for eligibility, limitations, and rounding.

## Why legacy FX gaps warn instead of fail

Without `--historical-fx`, a missing FX rate for a single foreign-currency
cashflow retains the compatibility behavior: it is a data-quality problem,
rather than a command failure. The resolver skips the cashflow with a `warnings[]` entry
so the user gets a usable number plus an actionable diagnostic.

## See also

- [Performance output reference](../reference/performance-output.md)
- [Compute portfolio TWR / MWR](../how-to/compute-performance.md)
- [Calculation trust](calculation-trust.md) — broader reproducibility design.
