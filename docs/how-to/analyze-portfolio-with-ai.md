# Analyze a portfolio with an AI assistant using local Klenodi files

Run Klenodi locally to calculate holdings, allocation and received income from
your records. Give an assistant only the evidence needed to explain the
answers. The assistant can point to the underlying fields and say when the
records are insufficient.

## Generate evidence from a synthetic portfolio

Run the following from the repository root with Klenodi installed.

```sh
scratch=$(mktemp -d)

uv run klenodi aggregate \
  --portfolio data-sample/portfolio.json \
  --fx-history data-sample/fx_rates.jsonl \
  --include-trust > "$scratch/aggregate.json"

uv run klenodi income \
  --portfolio data-sample/portfolio.json \
  --start 2026-04-01 --end 2026-04-30 \
  --out-dir "$scratch/reports" --format json > "$scratch/income.json"
```

Both commands read the [synthetic portfolio](../../data-sample/portfolio.json)
at its explicit path. The aggregate also uses the [local FX sample](../../data-sample/fx_rates.jsonl).
They leave both inputs unchanged and put output in the scratch directory.
The files are suitable for trying this walkthrough without sending an actual
broker statement to an assistant.

## Ask for answers with evidence

In your assistant, supply the relevant excerpts of the two JSON outputs and
the portfolio records for the holding IDs below. Use this prompt.

> For this synthetic portfolio, answer three questions. How many AAPL shares
> are recorded, and what is their recorded value and valuation date? Which
> asset class has the largest share of recorded portfolio value? How much
> gross and net dividend income is recorded for April 2026? Name the file,
> field, record ID when present, date and currency supporting each answer.
> Compute an allocation percentage only from the aggregate total and class
> value. Report missing evidence as unknown. Use only the supplied records.

Check the response against the results in the table.

| Question | Expected answer | Evidence to cite |
| --- | --- | --- |
| What AAPL position is recorded? | 12 shares, valued at USD 2,520 at 2026-04-19 20:00 UTC. | In `portfolio.json`, the holding with ID `h-stock-aapl` has `quantity`, `market_value` and `as_of`. Its provenance points to the synthetic `statement-2026-04.csv#row12`; the broker source file is absent from this example. |
| Which asset class is largest? | Cryptocurrencies, BRL 54,000 of BRL 165,830 (32.56%) at the sample valuation date, 19 April 2026. | In `aggregate.json`, divide `by_asset_class.cryptocurrencies` by `portfolio_value_base`. The aggregate's `trust.fx_context.rate_dates` gives the supplied USD rate date, and the input holdings give their `as_of` date. |
| What dividend income is recorded for April? | One posted dividend of BRL 96 gross on 15 April 2026. Net and withholding are unknown. | In `income.json`, find `events` entry `act-div-hglg11-20260415` and the April BRL row in `monthly`. The matching `diagnostics` entry reports missing withholding. |

These answers apply to the selected portfolio and inputs. The recorded valuations are dated,
and the April total covers dividends and interest recorded in the selected
ledger and window. Unknown withholding cannot establish a net receipt.

## Use the same workflow with your own records

Choose the portfolio and date range explicitly. Keep original statements,
account identifiers and credentials on your machine. Review each excerpt for
financial details, local paths and identifiers before sharing with a hosted
assistant. Use synthetic data or an assistant configured to process locally
when the evidence needs to stay on your computer. Klenodi itself runs these
calculations without invoking a model.

For automated reads, use the [agent read contract](../reference/agent-read-contract.md).
For performance questions requiring repeatable calculations, follow the
[captured context example](read-portfolio-context-example.md). Use the
[review workflow](enter-and-correct-activities.md) if an answer uncovers a record
that needs changing.

Use the [offline compatibility guide](offline-portfolio-tracker.md) to choose a local file for your broker.
