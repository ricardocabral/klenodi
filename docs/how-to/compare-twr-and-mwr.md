# Time-weighted vs. money-weighted return (TWR vs. XIRR)

Time-weighted return (TWR) measures investment performance over the selected
period by separating the effect of deposits and withdrawals. Money-weighted
return (MWR) accounts for the timing and size of those cash flows. Klenodi reports
the selected period TWR and the annualized MWR using XIRR, an internal rate of
return (IRR) for dated cash flows.

## Time-weighted return formula

Split the measurement period at each external cash flow. Use the portfolio
value just before the flow as the end of one subperiod and the value just after
the flow as the start of the next. For each subperiod, divide the ending value
by the starting value. Multiply those growth factors and subtract one.

```text
Linked TWR = (end₁ ÷ start₁) × (end₂ ÷ start₂) × … × (endₙ ÷ startₙ) − 1
```

The result covers the full measurement period. XIRR instead solves for the
annual rate that makes the present value of the investor's dated cash flows and
ending value equal to zero. Check the dates and return basis before comparing
a period TWR with annualized XIRR.

## Compare the same investments with two contribution dates

This synthetic portfolio starts at BRL 100. With no additional capital, the
same investments are worth BRL 110 in April, BRL 100 in October and BRL 121 at
the end of the year. In each scenario you add BRL 50, and the new money follows
the same investment return from its contribution date. The portfolio has no
other external flows.

The runnable examples use local portfolio, snapshot and flow valuation files.
Run the following from the repository root with Klenodi installed.

```sh
for scenario in early late; do
  sample="data-sample/return-timing/$scenario"
  uv run klenodi performance \
    --portfolio "$sample/portfolio.json" \
    --snapshots "$sample/snapshots.jsonl" \
    --flow-valuations "$sample/flow-valuations.json"
done
```

The actual calculation window is 1 January 2026 00:00 UTC through 1 January
2027 00:00 UTC. It spans 365 days. All values use BRL.

| Synthetic inputs | BRL 50 added on | Value immediately before → after | Closing value | Period TWR | Annualized MWR (XIRR) |
| --- | --- | --- | ---: | ---: | ---: |
| [Early contribution files](../../data-sample/return-timing/early/) | 1 April | 110 → 160 | 176.00 | 21.00% | 18.998641% |
| [Late contribution files](../../data-sample/return-timing/late/) | 1 October | 100 → 150 | 181.50 | 21.00% | 28.262567% |

The linked TWR multiplies the growth factors between external flows. In April,
the factors are `110 / 100` and `176 / 160`. In October, they are `100 / 100`
and `181.50 / 150`. Both products are 1.21. The late contribution earns a
larger return after it enters the portfolio, which changes the investor's MWR.

## Read the method and the period alongside the number

- `twr_return_pct` is the selected period return. Both runs report
  `twr_method: linked_subperiod` because the supplied before-and-after valuations
  match the dates, amounts and currency of the flows.
- `mwr_pct` is annualized using a 365-day year. Check `mwr_return_basis`,
  `period_start` and `period_end`. Short windows extrapolate the period
  experience in the annualized figure.
- Run either command without `--flow-valuations` to see the fallback.
  `twr_method` becomes `modified_dietz` and `twr_fallback_reason` identifies the
  missing flow boundaries. The early and late period estimates become
  18.885572% and 27.974453%, respectively. The MWR stays the same. The legacy
  `twr_pct` field carries the Dietz estimate even when linked TWR is available.
- With invalid capital or insufficient flow evidence, a return can be
  unavailable. For example, a missing required dated FX rate in historical FX
  mode makes affected returns and contribution totals unavailable, and an
  unsolvable cashflow series can leave MWR unavailable. Read the diagnostics
  before interpreting `null`.

To apply this to your records, follow the [performance calculation guide](compute-performance.md).
See the [methodology](../explanation/performance-methodology.md) for the equations
and the [output reference](../reference/performance-output.md#explicit-cashflow-valuation-evidence)
for the evidence required by linked TWR.

Use the selected period TWR to [compare your portfolio with a benchmark in the same currency](portfolio-benchmark.md).
