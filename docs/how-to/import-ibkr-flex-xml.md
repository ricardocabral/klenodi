# Import an Interactive Brokers Activity Flex Query XML

Download an Activity Flex Query XML from Interactive Brokers (IBKR) and use
`ibkr_flex_xml` to import trades and cash activity into a local Klenodi workspace.
After download, the import needs only the XML file and works offline.

## Export one account as Activity Flex XML

1. In Client Portal, open **Performance & Reports → Flex Queries**. Add an
   **Activity Flex Query** and select one account.
2. Enable **Trades** and choose **Executions**. Enable **Cash Transactions**
   with **Detail** so the file includes individual dividends, interest, and
   withholding entries. Select the detailed fields listed below.
3. Set the delivery format to **XML** and choose compact dates and times such
   as `YYYYMMDD;HHMMSS`. Save the query, run it for the desired period, and keep
   the downloaded XML as your source record.

| IBKR section | Fields to include |
| --- | --- |
| Trades | Trade ID, symbol, currency, date/time (or Trade Date and Trade Time), buy/sell, quantity, trade price, proceeds, IB commission, and IB commission currency. Include Transaction ID if offered. The importer reads `Trade` rows. |
| Cash Transactions | Date/time, currency, amount, type, and description. Include Transaction ID and symbol when available. The importer reads `CashTransaction` rows. |

Use one IBKR account per destination portfolio for this workflow. The importer
uses the first statement account for its source references. Keep a multi-account
export separate, and run the query again for each account you want to import.
[Create a query](https://www.ibkrguides.com/clientportal/performanceandstatements/activityflex.htm) · [IBKR field reference](https://www.ibkrguides.com/reportingreference/reportguide/activity%20flex%20query%20reference.htm) · [Run a query](https://www.ibkrguides.com/clientportal/performanceandstatements/runflex.htm)

## Preview and repeat a synthetic import

Run this from the Klenodi checkout after `make sync`. The [synthetic Activity
Flex XML](https://raw.githubusercontent.com/ricardocabral/klenodi/main/data-sample/ibkr-flex/activity.xml)
contains a buy, a cash dividend, and a separate withholding entry. The example
copies the sample portfolio to a temporary directory for the write steps.

```sh
demo=$(mktemp -d)
cp data-sample/portfolio.json "$demo/portfolio.json"

import_ibkr() {
  uv run --offline --no-sync klenodi import-statement \
    --data-dir "$demo" --out-root "$demo/out" --plugins-dir plugins \
    --plugin ibkr_flex_xml --input data-sample/ibkr-flex/activity.xml "$1"
}

import_ibkr --dry-run
```

The preview shows `activities.inserted: 3` and `holdings.inserted: 0`.
`import_diagnostics.history_coverage` reports `unknown` for account history.
Write to the temporary portfolio, then repeat the import.

```sh
import_ibkr --write
import_ibkr --write
```

The first write inserts three activities. The second inserts zero, updates zero,
and skips three. In the temporary `portfolio.json`, the buy is USD −134.61, the
dividend row reports USD 23.70, and `tax_withheld` reports USD −3.55 as a separate
activity. The dividend's amount basis is `unknown`. The importer preserves each
row's source reference and leaves the link between dividend and withholding
unestablished, so [the income report](summarize-income.md) leaves the dividend's
gross, net, and withholding amounts unavailable.

## Review your own XML before saving

Repeat the preview with paths to your own workspace and downloaded XML. Check
`preflight`, `dry_run_diff`, and `import_diagnostics` against the original file.
Compare IDs, dates, signs, currencies, and amounts before rerunning with
`--write`. Review the statement for missing periods before using the imported
activities to calculate returns. For supported rows and income handling, see the
[IBKR Flex XML plugin reference](../../plugins/ibkr_flex_xml/README.md).
