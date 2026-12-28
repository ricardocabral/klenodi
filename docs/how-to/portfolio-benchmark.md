# How to benchmark your portfolio against an index in your own currency

Compare returns over the same dates, in the same currency and with the same
treatment of income. Klenodi translates each index level at its historical
exchange rate and shows whether the comparison is supported by the records.

## Why can a 10% index return become 32%?

In this synthetic example the portfolio is in Brazilian reais and the
[total-return index](https://raw.githubusercontent.com/ricardocabral/klenodi/main/data-sample/portfolio-benchmark/benchmarks/demo-usd.jsonl)
is in US dollars.

| At midnight UTC | Index in USD | BRL per USD | Index in BRL |
| --- | ---: | ---: | ---: |
| 1 January 2026 | 100 | 5 | 500 |
| 1 January 2027 | 110 | 6 | 660 |

Divide the closing level by the opening level and subtract one. In dollars
the result is 10%. In reais it is `(110 × 6) / (100 × 5) − 1 = 32%`.
Using the closing exchange rate for both dates would hide the currency change.

## Reproduce the comparison offline

Run from the repository root after [installation](../tutorials/first-portfolio.md).
The [sample policy](https://raw.githubusercontent.com/ricardocabral/klenodi/main/data-sample/portfolio-benchmark/policy.json) selects
one synthetic index. The [portfolio snapshots](https://raw.githubusercontent.com/ricardocabral/klenodi/main/data-sample/performance-fx/snapshots.jsonl)
record total values including income. The [FX series](https://raw.githubusercontent.com/ricardocabral/klenodi/main/data-sample/performance-fx/market-series.json)
covers the contribution as well as both endpoints.

```sh
sample=data-sample/performance-fx
index=data-sample/portfolio-benchmark
uv run --offline --no-sync klenodi performance \
  --portfolio "$sample/portfolio.json" --snapshots "$sample/snapshots.jsonl" \
  --flow-valuations "$sample/flow-valuations.json" \
  --historical-fx "$sample/historical-fx.json" \
  --policy "$index/policy.json" --benchmarks-dir "$index/benchmarks"
```

A USD 10 contribution converted at 5 adds BRL 50. The portfolio was worth
BRL 110 immediately before the contribution and BRL 160 just after it.
Its [linked time-weighted return](compare-twr-and-mwr.md) is
`(110 / 100) × (176 / 160) − 1 = 21%`.

| Output field | Expected value |
| --- | --- |
| `twr_return_pct` | 21 |
| `benchmarks[0].native_twr_pct` | 10 |
| `benchmarks[0].twr_pct` | 32 |
| `benchmarks[0].comparison_status` | `comparable` |
| `benchmarks[0].excess_pct` | −11 percentage points |

## When should you leave the difference blank?

Inspect `data_provenance` and `fx_evidence` in the benchmark row. If the
dates differ, a source is missing or a series covers prices only, expect
`not_comparable` and a null excess for an otherwise available single-series
return. Missing or stale exchange rates can make the conversion `unavailable`.
A historical composite also needs the exact requested bookends for every
positive-weight component. Its component rows remain available for inspection.
Keep unavailable results distinct from zero.

For your own files, use the [benchmark input contract](../reference/benchmark-fx.md)
and [dated cash flow workflow](compute-performance.md). Check the source
methodology before declaring total return. If you supply historical valuation
replay, each [calendar row](../reference/calendar-performance.md) needs its own
exact replayed valuations. Inspect its warnings for any missing prices or FX.
