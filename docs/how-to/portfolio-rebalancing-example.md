# Check allocation drift before rebalancing a portfolio

Use your saved holdings and policy to see how observed allocation compares
with target weights and bands. This example uses synthetic USD and EUR
positions, a local FX file, and an investment policy. The report provides
figures for your review. Any rebalancing decision is yours.

## Run the example offline

From the repository root after `make sync`, run the allocation output plugin
against the tracked example.

```sh
sample=plugins/allocation-drift-report/fixtures/observed
scratch=$(mktemp -d)

uv run --offline --no-sync klenodi viz \
  --plugin allocation-drift-report --plugins-dir plugins \
  --portfolio "$sample/portfolio.json" --policy "$sample/policy.json" \
  --fx-history "$sample/fx_rates.jsonl" --snapshots "$sample/snapshots.jsonl" \
  --out "$scratch/allocation-drift.html"
```

Open `allocation-drift.html` in a browser. The adjacent
`allocation-drift.json` contains the figures at full precision, exclusions and
FX evidence. The plugin reads the latest **saved holding observations** in the
portfolio file. The snapshot path is part of the CLI invocation.

## Read the asset-class comparison

The total is **USD 1,000**. The stocks contribute USD 700, the bonds USD 200
and the EUR 80 cash holding USD 100 at the recorded rate of USD 1.25 per euro
on April 30, 2026.

| Asset class | Observed weight | Target | Drift | Policy band | Band status |
| --- | ---: | ---: | ---: | ---: | --- |
| `stocks` | 70% | 60% | +10 pp | 55%–65% | Above band |
| `debt` | 20% | 40% | −20 pp | 30%–50% | Below band |

Each weight divides the observed class value by the full valued holdings
total. Drift is observed weight minus the target, in percentage points. Cash
accounts for the other **10%** and appears under **Buckets without targets**.
It still contributes to the denominator. The holdings all have asset classes,
so the band status is available for both targets.

## Read the regional coverage

The same policy also sets targets by region. The catalog attributes the stocks
and bonds to the US and supplies no regional breakdown for the cash.

| Region | Observed weight | Target | Observed drift | Band status |
| --- | ---: | ---: | ---: | --- |
| `US` | 90% | 80% | +10 pp | Unavailable |
| `EU` | 0% | 20% | −20 pp | Unavailable |

The report shows **10% unclassified** in this dimension. The EU row shows
zero value classified as EU in the supplied records. The cash holding's
currency is insufficient evidence for the regional bucket. With a
classification gap, the observed differences remain visible and the report
withholds both band comparisons.

## Review your own policy and observations

Pass your own portfolio, policy and local FX file. Match the policy portfolio
ID and base currency to the portfolio. Compare the bucket IDs in your
`strategic_allocation.targets` with the classifications recorded for the
supported dimensions. The report compares the static targets and their
optional minimum and maximum values.

Check the holding observation window and the number of positions valued.
Excluded positions, such as a holding lacking usable FX, reduce coverage and
stay outside the denominator. Unclassified positions with a value stay in
the denominator. The output measures only the positions represented in the
file. Either limit can stand alone. A row without limits has no band.

See the [plugin reference](../../plugins/allocation-drift-report/README.md)
for supported dimensions, FX behavior and failure diagnostics. For the same
workflow after a two-broker B3 import, see the [Portuguese guide](rebalanceamento-de-carteira.md).
