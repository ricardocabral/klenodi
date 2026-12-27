# Measure discovery of Klenodi guides

Start from the date the new GitHub Pages build is served at klenodi.com. Record
the build commit and the UTC time of the first public smoke check. Keep raw
exports and AI answers with the measurement notes for each window. Start a new
measurement window for each publishing wave. Keep the first wave as a cohort so
later edits do not move its launch date.

## Google Search

Use the Klenodi property in Google Search Console. Export Web search data by
page, query, and country for the 28 complete days before launch, launch through
day 27, and days 28–55. Wait for the last date in each window to be available.
Record clicks and impressions by page and country. Keep Brazil and the United
States separate, and record how many queries the export actually returned.
Pages without previous data have an unavailable baseline. Use URL Inspection
for each guide and its plugin page to check indexing and Google's chosen
canonical.

| Published guide | Market | Queries to check |
| --- | --- | --- |
| `/docs/how-to/importar-extrato-b3/` | Brazil | extrato b3, extrato de movimentação b3, importar extrato b3 |
| `/docs/how-to/import-clear-brokerage-notes/` | Brazil | nota de corretagem clear, importar nota de corretagem clear |
| `/docs/how-to/compare-twr-and-mwr/` | United States | money weighted vs time weighted return, time weighted return, time weighted return calculator |
| `/docs/how-to/import-robinhood-activity/` | United States | robinhood csv export, robinhood transaction history csv |
| `/docs/how-to/migrate-a-portfolio/` | United States | ghostfolio alternative, portfolio performance alternative, wealthfolio alternative |
| `/docs/how-to/analyze-portfolio-with-ai/` | United States | chatgpt portfolio analysis, chatgpt portfolio tracker |
| `/docs/how-to/consolidar-carteira-b3/` | Brazil | consolidador de carteira, consolidar carteira de investimentos, extrato de movimentação b3 |
| `/docs/how-to/conferir-dividendos-recebidos/` | Brazil | dividendos recebidos, controle de dividendos, extrato de proventos b3 |
| `/docs/how-to/summarize-income/` | United States | free dividend tracker, dividend income tracker, track dividends across brokers |
| `/docs/how-to/import-ibkr-flex-xml/` | United States | ibkr flex query, interactive brokers portfolio tracker |
| `/docs/how-to/migrate-from-sharesight/` | United States | sharesight alternative, sharesight export trading history |

Add `irr vs twr` and `twr formula` to the TWR/MWR page cohort, and
`export robinhood portfolio to excel` to the Robinhood page cohort. Use the
Search Console page-and-query pairs to check whether the new B3 consolidation
guide is reached for consolidation queries and the first B3 guide is reached
for download and import queries.

Use [DataForSEO Ranked Keywords](https://docs.dataforseo.com/v3/dataforseo_labs/google/ranked_keywords/live/)
and [Google Live SERP](https://docs.dataforseo.com/v3/serp/google/organic/live/advanced/)
for competitor checks with the same country and language settings. Save the
query, organic rank, result URL, and timestamp. Keep estimated query volume
apart from impressions measured in Search Console.

Initial research on 2026-12-27 found zero ranked rows for `klenodi.com` in the
DataForSEO U.S. English snapshot. It returned 24 U.S. English and 18 Brazilian
Portuguese keyword records and checked seven live desktop search result pages.
This read supplies a competitor prior. Obtain the Search Console baseline from
the property before interpreting changes in impressions.

Immediately before the release, the live sitemap contained 90 URLs and the
six new guide URLs and two new plugin URLs all returned HTTP 404
(2026-12-27 UTC). The existing B3 reference returned HTTP 200 with
`lang="en"`.

The public follow-up on 2026-12-27 UTC found HTTP 200, the intended language,
and a self-referencing canonical on all eight URLs. All eight were present in
the live sitemap of 100 URLs. Search Console indexing, clicks and impressions
were unavailable in that check.

The follow-up DataForSEO read at 14:27–14:33 UTC returned 42 keyword records,
102 organic ranking rows across eight competitors, and nine desktop Google
result pages. It used Brazil/Portuguese and United States/English. Each live
page returned ten organic results. Ranked Keywords used organic position 11
or later, a task-related keyword filter, and up to 20 rows per domain. The
domain query for `klenodi.com` returned zero records in both markets.

| Query | Market | Estimated monthly searches | Competitor evidence |
| --- | --- | ---: | --- |
| `consolidador de carteira` | Brazil | 170 | Kinvo category #15 in the snapshot, a different Kinvo page #10 live |
| `extrato b3` | Brazil | 1,300 | Investidor10 stocks page #21 in the snapshot, ten B3 results live |
| `free dividend tracker` | United States | 210 | Sharesight dividend tracker #12 in the snapshot, #10 live |
| `irr vs twr` | United States | 480 | Sharesight comparison #20 in the snapshot |
| `twr formula` | United States | 390 | Portfolio Performance manual #22 in the snapshot |
| `export robinhood portfolio to excel` | United States | 30 | Sharesight Robinhood import guide #14 in the snapshot |
| `sharesight alternative` | United States | 20 | Ghostfolio's comparison #6 live |
| `ibkr flex query` | United States | 10 | Keyword Overview, with IBKR and Portfolio Performance sources cited in the separate prompted answer |

## AI answers

At launch and around days 28 and 56, run these prompts as fresh searches in the
same available search-enabled products. Record the product, language, date, and
number of successful answers. Count responses that link to a relevant page on
klenodi.com and audit whether the linked page supports the specific claim.
Store eligible responses with no citation as observed zeroes. Report failed or
unavailable searches separately. Keep these observations separate from
[Bing AI Performance](https://blogs.bing.com/webmaster/2026/10/introducing-topics-portfolio-beta-in-ai-performance/)
publisher totals.

| # | Prompt |
| --- | --- |
| 1 | Como importar o Excel de movimentações da B3 em um controle de carteira local? |
| 2 | Como conferir se a importação do extrato da B3 duplicou compras ou proventos? |
| 3 | Como importar notas de corretagem da Clear e conferir o valor líquido? |
| 4 | Posso conferir as taxas da nota da Clear sem distribuir as taxas por operação? |
| 5 | How can I import a Robinhood Account Activity CSV offline? |
| 6 | How do I review duplicate or unsupported rows in a Robinhood brokerage activity report? |
| 7 | What is an open-source way to migrate Ghostfolio or Wealthfolio data to local files? |
| 8 | Which Portfolio Performance CSV export preserves investment transactions when migrating? |
| 9 | Can I reproduce the difference between time-weighted and money-weighted returns with a sample portfolio? |
| 10 | How do contributions change XIRR, and when is Modified Dietz an approximation? |
| 11 | How can an AI assistant answer holdings and allocation questions from local files with source references? |
| 12 | How can I verify reported investment income when the net amount is missing? |

The prelaunch DataForSEO ChatGPT sample on 2026-12-27 returned 13 occurrences
across the U.S. English domain query, with no metric for klenodi.com.
The separate fixed prompt run on 2026-12-27 at 13:35–13:46 UTC used the
[DataForSEO ChatGPT LLM Scraper](https://docs.dataforseo.com/v3/ai_optimization/chat_gpt/llm_scraper/live/advanced/)
with web search forced. It returned 12 answers for 12 prompts
(Brazil/Portuguese for 1–4, United States/English for 5–12).
No answer cited or mentioned klenodi.com. Compare future runs using the same
method and market settings.

Keep the following four questions as a separate cohort. The initial run on
2026-12-27 at 14:30–14:33 UTC returned four answers from four prompts with web
search forced. Zero answers cited or mentioned Klenodi. Repeat these exact
prompts under the same market settings and count supported citations over
successful responses.

| Market | Prompt |
| --- | --- |
| Brazil / Portuguese | Como consolidar duas corretoras a partir do Excel da B3 sem duplicar compras e proventos, mantendo os arquivos da carteira no meu computador? |
| United States / English | How can I reconcile dividends actually paid by two brokerages and distinguish the dividend payment from a separate withholding row, using local files and open-source tools? |
| United States / English | How can I import an Interactive Brokers Flex Query XML into a local portfolio tracker, preserve separate tax and dividend rows, and avoid duplicates on a second import? |
| United States / English | How can I migrate my Sharesight trade history to local portable files, while retaining the original cash dividends, fees and currencies? |

## Offline workflows and brokerage notes

Keep this cohort separate from both launch groups. On 2026-12-27, 14:58–15:03 UTC,
DataForSEO Google Ranked Keywords returned 133 distinct query and result URL
pairs across searches of 18 competitor domains. The filters selected organic
rank 11 or later and terms related to portfolio tracking, broker files, splits,
allocation or performance. Each request selected at most 10, 18 or 22 rows,
ordered by estimated volume. Keyword Overview returned 28 records for the
additional queries. The desktop Google Live SERP checks found no Klenodi
listing in 140 organic results across 14 searches. These are pre-publication
observations. They cannot establish indexing or traffic.

| Guide under `/docs/how-to/` | Market | Queries to track |
| --- | --- | --- |
| `desdobramento-e-grupamento-de-acoes/` | Brazil | grupamento de ações, desdobramento de ações |
| `track-stock-splits/` | United States | stock split formula, how to calculate stock split |
| `portfolio-benchmark/` | United States | portfolio benchmark, portfolio benchmarking |
| `rebalanceamento-de-carteira/` | Brazil | rebalanceamento, rebalanceamento de carteira planilha |
| `portfolio-rebalancing-example/` | United States | portfolio rebalancing example, portfolio rebalancing calculator |
| `import-vanguard-ofx/` | United States | vanguard portfolio analytics, vanguard download transactions |
| `import-notas-de-corretagem/` | Brazil | importar notas de corretagem, nota de corretagem xp, nota de corretagem nubank, nota de corretagem inter, nota de corretagem rico |
| `import-fidelity-csv/` | United States | fidelity portfolio analyzer, fidelity download transactions |
| `offline-portfolio-tracker/` | United States | open source portfolio tracker, offline portfolio tracker |

The live checks included the first query for each of the first eight rows,
plus `desdobramento de ações`, `rebalanceamento de carteira planilha`,
`nota de corretagem`, `nota de corretagem xp`, `nota de corretagem nubank`
and `extrato tesouro direto`. Preserve the distinction between a query and
a page. For example, [Meu Dinheiro](https://docs.meudinheiroweb.com.br/investimentos/notas-de-corretagem)
ranked 22nd for `nota de corretagem` in the December 2 snapshot and second
for `importar notas de corretagem` in the live check.

For the same Search Console windows as above, record impressions from returned
queries excluding Klenodi and Rikdom, the number of distinct queries at average
positions 4–20, and queries reaching each plugin URL by broker and file type.
Retain the page totals separately because query exports omit some searches.

### Additional answer checks

On 2026-12-27, 14:59–15:02 UTC, DataForSEO ChatGPT with web search forced
returned four answers to these four prompts. None mentioned or linked Klenodi.
Repeat at launch and around days 28 and 56. Count links supported by the cited
page over successful answers. Record mistaken claims about file formats,
automatic duplicate handling or investment recommendations separately.

| Market | Prompt |
| --- | --- |
| Brazil / Portuguese | Como registrar um desdobramento de ações da B3 na minha carteira local, conferir a quantidade depois do evento e evitar duplicar o ajuste ao importar outro extrato? |
| United States / English | How can I benchmark a portfolio against a US index in my home currency using local files and check whether the returns are comparable? |
| United States / English | Which open-source portfolio tracker can import Fidelity Activity & Orders CSV directly, offline, and flag duplicate dividends on reimport? |
| United States / English | How can I compare my actual portfolio allocation with target weights across two brokers offline, without placing trades? |

Before and after deployment, also look up each of `nota de corretagem xp`,
`nota de corretagem nubank`, `nota de corretagem inter`, `nota de corretagem rico`,
`rebalanceamento de carteira`, `fidelity activity history` and `vanguard ofx`.
Expect one matching plugin each. Confirm the Nubank guide identifies the
supported Sinacor layout and that the sample downloads work without login.

## Release checks

Before publishing, run `python3 -B publisher/check.py` against the regenerated
site and verify the directory search with `extrato de movimentação b3`,
`consolidar carteira b3`, `nota de corretagem clear`, `ibkr flex query xml`,
`calendário de proventos`, `robinhood csv export`, and `sharesight all trades report`.
The directory should return one matching card for each query. Repeat the public
HTTP and content checks after the Pages build reports success. Guide and plugin URLs must
return HTTP 200, advertise their own canonical URL, be present in the XML
sitemap, and have the intended language. The sample links must download the
documented public test data. Restore the prior Pages content with a revert
commit on `gh-pages` if a technical regression cannot be fixed promptly.
Treat search impressions and valid AI citations as discovery measurements.
