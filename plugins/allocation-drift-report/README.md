# Allocation drift report

This offline output plugin compares saved holding values with the strategic
targets and optional bands in a local investment policy. It produces a
standalone English HTML report and a JSON artifact for inspection or reuse.

- [Run the English example](../../docs/how-to/portfolio-rebalancing-example.md)
- [Veja o exemplo em português com duas corretoras da B3](../../docs/how-to/rebalanceamento-de-carteira.md)

## Run from a checkout

Use the repository root after `make sync`. This command needs no network
access, credentials, Quarto or other renderer.

```sh
sample=plugins/allocation-drift-report/fixtures/observed
scratch=$(mktemp -d)

uv run --offline --no-sync klenodi viz \
  --plugin allocation-drift-report --plugins-dir plugins \
  --portfolio "$sample/portfolio.json" --policy "$sample/policy.json" \
  --fx-history "$sample/fx_rates.jsonl" --snapshots "$sample/snapshots.jsonl" \
  --out "$scratch/allocation-drift.html"
```

Open the HTML file directly. The report writes `allocation-drift.html` and
`allocation-drift.json` to the output directory. Keep the files together to
follow the JSON link from the HTML report. The plugin reads the inputs and
writes only these report artifacts. When no policy option is supplied, it reads
`policy.json` beside the portfolio.

## Inputs and scope

- `portfolio.json` supplies the base currency, saved holdings and asset type
  catalog. The report measures finite, nonnegative holding values and includes
  cash recorded as a holding. It uses the saved observations as supplied.
- `policy.json` supplies static `strategic_allocation` targets. Its
  `identity.portfolio_id` and `identity.policy_base_currency` must match the
  portfolio. Each declared dimension needs at least one unique target bucket.
  Target weights must sum to 100% per dimension within
  `rounding_tolerance_pct` (default 0.5 pp), unless the policy explicitly sets
  `enforce_sum_to_100` to false.
- Local `fx_rates.jsonl` supplies the newest cached rate on or before each
  holding's UTC observation date. The CLI accepts `--fx-history` for an
  explicit file. Otherwise a named workspace uses its configured history and
  a standalone portfolio uses the adjacent `fx_rates.jsonl`. Undated holdings
  can use their base-currency amounts or an existing `metadata.fx_rate_to_base`
  fallback with a warning. Each dated holding can also use this fallback when
  its rate is missing. The plugin reads saved positions directly and rejects
  `--include-current`. It acquires no rates and applies no automatic freshness
  cutoff to the daily cache. Check the effective dates against your statements.
- JSON `fx_locks_by_date` records the chosen rates, effective dates and
  sources for each UTC observation date, and `holding_valuations` lists the
  source amount and conversion used for each valued position. The original
  `fx_lock` field contains the single dated group when there is one, otherwise
  it is `null`. Quantity checks use the entire activity ledger. The separate
  cash drift check uses one common FX selection at the latest dated observation
  for both cash holdings and ledger entries. See `cash_drift_fx_lock` for that
  selection.
- The snapshot path is part of the output hook's interface. The calculation
  uses the current portfolio file and static policy targets.

| Policy dimension | Classification |
| --- | --- |
| `asset_class` | The holding's type in the portfolio catalog determines its class. |
| `asset_type_id` | The holding's type ID must appear in the portfolio catalog. |
| `region`, `duration`, `liquidity_tier` | The `economic_exposure.breakdown` on the holding or its catalog type. |
| `currency` | The same exposure breakdown, falling back to the holding's market value currency. |

`sector` and `factor` targets are unsupported. The CLI stops with an
explicit error for these dimensions, mismatched policy identity or currency,
invalid policy, duplicate or undeclared target buckets, or a negative
holding value. Zero valued total leaves percentages and band comparisons
unavailable. The HTML uses two decimal places and the JSON keeps numeric
precision.

## Coverage and bands

Percentages use the total value of all holdings that can be valued in the
portfolio's base currency. Each dimension reports how much of that value
has a policy target, has a known bucket without a target, or has no
classification. Positions whose valuation is missing or whose FX cannot
be resolved are listed separately and excluded from the total. Missing
holdings from sources outside the provided portfolio cannot be measured.

When a dimension has unclassified value or the portfolio has excluded
holdings, observed percentages and drift use the available data and band
comparisons are unavailable. Bands also require every holding observation to
have one common UTC date. Updates from different dates can be inspected as
observed drift with visible dates, while band status stays unavailable until
the observations align. A known bucket without a target still counts toward
the denominator. A configured minimum and maximum are inclusive. Omitting
both limits gives a target comparison without a band.
