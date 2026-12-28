# Track an investment portfolio offline with Klenodi

Klenodi is an open-source portfolio tracker for people who want to keep
their records in local JSON and JSONL files. After installation you can
import saved statements, check your holdings and open reports without a
Klenodi account or a connection to a broker. The main interface is a command
line. Download the records you need before going offline.

## Which files can I use?

| Source | Start with | Check before relying on it |
| --- | --- | --- |
| [B3](importar-extrato-b3.md) | Position and Movimentação Excel sheets | Confirm account scope across institutions. Positions alone cannot explain purchases. |
| [XP, Nubank, Inter and Rico](import-notas-de-corretagem.md) or [Clear](import-clear-brokerage-notes.md) | Supported single-page text PDF and local Poppler tools | Match the issuer and columns. The notes preserve evidence for review and leave holdings unchanged. |
| [Fidelity](import-fidelity-csv.md) | Supported Activity & Orders history CSV or normalized rows | Check account identifiers, repeated rows and unsupported activities. History alone supplies no current holdings. |
| [Vanguard](import-vanguard-ofx.md) | Investment OFX or QFX | Check securities, cash and supported transactions separately. |
| [Interactive Brokers](import-ibkr-flex-xml.md) or [Robinhood](import-robinhood-activity.md) | Flex XML or individual brokerage activity CSV, respectively | Check tax rows and unsupported events before combining exports. |
| [Another tracker](migrate-a-portfolio.md) | Ghostfolio JSON, Wealthfolio activities, Portfolio Performance transactions or Sharesight trades | Keep the original backup. Trades alone cannot reconstruct cash income or every balance. |

See the [plugin catalog](../../plugins/README.md) for exact layouts. Only run
plugins you trust. They execute locally with your permissions. Provider
connectors that fetch new prices or exchange rates need network access.

## Can I try it without sharing a statement?

Follow the [installation steps](../tutorials/first-portfolio.md) once, then
run this command from the repository root with dependencies installed.

```sh
uv run --offline --no-sync klenodi aggregate \
  --portfolio data-sample/portfolio.json \
  --fx-history data-sample/fx_rates.jsonl --include-trust
```

The [synthetic portfolio](https://raw.githubusercontent.com/ricardocabral/klenodi/main/data-sample/portfolio.json) totals BRL 165,830
in `portfolio_value_base`. Inspect the recorded valuation dates and
`trust.fx_context` before comparing a total to a broker's latest balance.

## What can I check from the saved files?

- Compare [actual allocation with your targets](portfolio-rebalancing-example.md)
  or [a benchmark in your currency](portfolio-benchmark.md).
- Reconcile [dividend receipts](summarize-income.md) and check
  [splits and reverse splits](track-stock-splits.md).
- [Generate an HTML report](render-a-report.md) to read in a local browser.

## Can an assistant read my portfolio offline?

An external program can use the [read contract](../reference/agent-read-contract.md)
to follow evidence back to your records. Try the [worked example](analyze-portfolio-with-ai.md)
with synthetic data. For private statements, keep the reader and any model on
your device if the records must stay local. Sending an excerpt to a hosted
assistant shares that excerpt with the provider.
