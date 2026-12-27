# Measure discovery of Klenodi guides

Start from the date the new GitHub Pages build is served at klenodi.com. Record
the build commit and the UTC time of the first public smoke check. Keep raw
exports and AI answers with the measurement notes for each window.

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

## Release checks

Before publishing, run `python3 -B publisher/check.py` against the regenerated
site and verify the directory search with `extrato de movimentação b3`,
`nota de corretagem clear`, and `robinhood csv export`. The directory should
return one matching card for each query. Do the public HTTP and content checks
again after the Pages build reports success. Guide and plugin URLs must
return HTTP 200, advertise their own canonical URL, be present in the XML
sitemap, and have the intended language. The sample links must download the
documented public test data. Restore the prior Pages content with a revert
commit on `gh-pages` if a technical regression cannot be fixed promptly.
Treat search impressions and valid AI citations as discovery measurements.
