# Klenodi Documentation

Pick the section that matches what you are trying to do right now.

## [Tutorials](tutorials/) — learn by doing

Hands-on lessons for newcomers. Start here.

- [Your first portfolio](tutorials/first-portfolio.md) — validate, snapshot, visualize, inspect income.
- [Author your first plugin](tutorials/first-plugin.md) — scaffold a `source/input` plugin end-to-end.

## [How-to guides](how-to/) — solve a specific problem

Goal-oriented recipes for users who already know the basics.

- [Track an investment portfolio offline](how-to/offline-portfolio-tracker.md) — choose a supported file and check the results.
- [Importar notas de corretagem de XP, Nubank, Inter e Rico](how-to/import-notas-de-corretagem.md)
- [Import Fidelity activity history CSV](how-to/import-fidelity-csv.md)
- [Import a Vanguard OFX statement](how-to/import-vanguard-ofx.md)
- [Import a broker statement](how-to/import-a-statement.md)
- [Como baixar e importar o extrato da B3](how-to/importar-extrato-b3.md)
- [Consolidar duas corretoras com o Excel da B3](how-to/consolidar-carteira-b3.md)
- [Como importar notas de corretagem da Clear](how-to/import-clear-brokerage-notes.md) — confira os negócios e totais informados na nota.
- [Import Interactive Brokers Flex Query XML](how-to/import-ibkr-flex-xml.md)
- [Import Robinhood account activity CSV into Klenodi](how-to/import-robinhood-activity.md) — preview a U.S. export locally.
- [Migrate Ghostfolio, Wealthfolio, or Portfolio Performance to Klenodi](how-to/migrate-a-portfolio.md) — choose the export and check what it preserves.
- [Migrate trades from Sharesight](how-to/migrate-from-sharesight.md)
- [Conferir extratos do Tesouro Direto e da B3](how-to/compare-tesouro-direto-statements.md)
- [Enter and correct activities](how-to/enter-and-correct-activities.md)
- [Query external data through a connector](how-to/query-external-data.md)
- [Render a portfolio report](how-to/render-a-report.md)
- [Montar um calendário de proventos da carteira](how-to/calendario-de-proventos.md)
- [Conferir dividendos recebidos por corretora](how-to/conferir-dividendos-recebidos.md)
- [Run a schema migration](how-to/run-a-migration.md)
- [Author a new migration](how-to/author-a-migration.md)
- [Back up before a migration](how-to/back-up-before-migration.md)
- [Summarize received dividends and interest](how-to/summarize-income.md)
- [Conferir desdobramento e grupamento de ações](how-to/desdobramento-e-grupamento-de-acoes.md)
- [Record stock splits and reverse splits](how-to/track-stock-splits.md)
- [Benchmark a portfolio in your own currency](how-to/portfolio-benchmark.md)
- [Conferir o rebalanceamento da carteira](how-to/rebalanceamento-de-carteira.md)
- [Compare portfolio allocation with target weights](how-to/portfolio-rebalancing-example.md)
- [Compute portfolio TWR / MWR](how-to/compute-performance.md)
- [Compare time-weighted and money-weighted returns](how-to/compare-twr-and-mwr.md) — reproduce both measures with two contribution schedules.
- [Reproduce historical valuations and profit offline](how-to/replay-performance-data.md)
- [Capture, export and replay a saved analysis](how-to/capture-and-replay-analysis.md)
- [Use portfolio context with an external agent](how-to/use-portfolio-context.md)
- [Analyze a portfolio with an AI assistant using local files](how-to/analyze-portfolio-with-ai.md) — answer sample questions about holdings, allocation, and received income.
- [Run the read-only portfolio context example](how-to/read-portfolio-context-example.md)
- [Review recurring personal portfolio questions](how-to/review-personal-workflows.md)
- [Measure independent completion of the core workflow](how-to/measure-core-workflow.md)
- [Run the reviewed historical reference workflow](../data-sample/historical-workflow/README.md)
- [Work with multi-currency holdings](how-to/work-with-multi-currency.md)
- [Recover from a crash or torn write](how-to/recover-from-crash.md)

## [Reference](reference/) — facts and contracts

Information-oriented descriptions of the machinery.

- [CLI commands](reference/cli.md)
- [Schemas](reference/schemas.md) — portfolio, snapshot, plugin-statement
- [Storage layout](reference/storage-layout.md)
- [Plugin manifest fields](reference/plugin-manifest.md)
- [Plugin hooks](reference/plugin-hooks.md)
- [Bundled plugin catalog](../plugins/README.md) — importers, connectors, reports, and storage.
- [Migration version history](reference/migrations.md)
- [Reconciliation issue codes](reference/reconciliation-codes.md)
- [Import diagnostics and identity recovery](reference/import-diagnostics.md)
- [Reviewed recurring imports](reference/reviewed-imports.md)
- [Instrument history and cost basis](reference/fii-history.md)
- [Performance output](reference/performance-output.md)
- [External-agent read contract](reference/agent-read-contract.md)
- [Saved performance-run comparison](reference/analysis-comparison.md)
- [Historical position valuation](reference/historical-valuation.md)
- [Reviewed FIFO profit attribution](reference/profit-attribution.md)
- [Normalized local enrichment](reference/enrichment.md)
- [Historical FX configuration](reference/historical-fx.md)
- [Benchmark currency comparison](reference/benchmark-fx.md)
- [FX snapshot fields](reference/fx-snapshot-fields.md)
- [Offline price and FX market series](reference/market-series.md)
- [Export bundle format](reference/export-format.md)

## [Explanation](explanation/) — understand the why

Background, design decisions, and trade-offs.

- [Product scope and extension ownership](explanation/product-scope.md) — core responsibilities, external agents, and independent extension opportunities.
- [Schema design](explanation/schema-design.md)
- [Plugin architecture](explanation/plugin-architecture.md) — data flow, supported hooks, external connectors, and trust boundaries.
- [Plugin compatibility & stability](explanation/plugin-compatibility.md)
- [Calculation trust & reconciliation](explanation/calculation-trust.md)
- [Cross-importer deduplication](explanation/cross-importer-dedup.md)
- [Storage durability](explanation/storage-durability.md)
- [Multi-currency engine](explanation/multi-currency-engine.md)
- [Performance methodology](explanation/performance-methodology.md)
