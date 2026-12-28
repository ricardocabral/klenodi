"""Build the plugin directory from the bundled manifests and documentation."""

import json
from collections import Counter
from dataclasses import dataclass
from html import escape
from pathlib import Path

from localization import NOTE_ISSUERS, language


CATEGORIES = {
    "source/input": ("Statement importers", "Statement importer"),
    "external/connector": ("External connectors", "External connector"),
    "enrichment": ("Market data enrichment", "Market data enrichment"),
    "asset-type/catalog": ("Asset type catalogs", "Asset type catalog"),
    "output": ("Reports", "Report"),
    "state/storage": ("Storage mirrors", "Storage mirror"),
}

# These summaries and format labels describe the inputs and outputs in the READMEs.
CATALOG_COPY = {
    **{
        slug: (
            f"{issuer} Brokerage Notes",
            f"Reads spot trades and totals from supported single-page {issuer} Sinacor notes.",
            "PDF · Text",
        )
        for slug, issuer in NOTE_ISSUERS.items()
    },
    "allocation-drift-report": (
        "Allocation Drift Report",
        "Checks allocation against policy targets and bands using dated exchange rates. Flags gaps in coverage.",
        "HTML · JSON",
    ),
    "assetfeed-attention": (
        "AssetFeed Attention",
        "Fetches daily mention counts and sentiment for mapped holdings and renders saved results offline.",
        "REST API · HTML · JSON",
    ),
    "asset-types-br-catalog": (
        "Brazilian Asset Types",
        "Defines Brazilian stocks, FIIs, BDRs, funds, and public and private debt instruments.",
        "Asset definitions",
    ),
    "b3-consolidado-mensal": (
        "B3 Consolidado Mensal",
        "Imports monthly positions or Movimentação activity history from B3 spreadsheets.",
        "XLSX",
    ),
    "brapi": (
        "BrAPI",
        "Queries stock and FII market data, currencies, and macroeconomic series through BrAPI.",
        "REST API",
    ),
    "btg-investment-pdf": (
        "BTG Investment Statements",
        "Reads reconciled Brazilian holdings and acquisition observations from full-label BTG statements.",
        "PDF · Text",
    ),
    "btg_wm_conta_internacional": (
        "BTG WM International Account",
        "Imports holdings and activities from BTG WM and DriveWealth monthly account statements.",
        "PDF · Text",
    ),
    "charles-schwab": (
        "Charles Schwab",
        "Imports positions, cash, and transactions from Charles Schwab CSV statement exports.",
        "CSV",
    ),
    "clear-brokerage-notes": (
        "Clear Brokerage Notes",
        "Reads the trades and financial summary from supported Clear Bovespa brokerage notes.",
        "PDF · Text",
    ),
    "csv-generic": (
        "Generic CSV",
        "Imports holdings and activities from CSV using Klenodi’s column names.",
        "CSV",
    ),
    "duckdb-storage": (
        "DuckDB",
        "Mirrors canonical portfolio JSON into a DuckDB database for querying.",
        "DuckDB",
    ),
    "fidelity": (
        "Fidelity",
        "Reads supported Activity & Orders history and normalized Fidelity statements.",
        "CSV",
    ),
    "frankfurter": (
        "Frankfurter",
        "Fetches daily exchange rates with effective dates and provider provenance.",
        "REST API",
    ),
    "ghostfolio_export_json": (
        "Ghostfolio JSON",
        "Imports holdings and activities from a Ghostfolio JSON export.",
        "JSON",
    ),
    "ibkr_flex_xml": (
        "Interactive Brokers Flex",
        "Imports trades and cash transactions from Interactive Brokers Flex statements.",
        "XML",
    ),
    "irpf-xml": (
        "IRPF Declaration",
        "Imports year-end holdings from a Brazilian individual income tax declaration.",
        "XML",
    ),
    "local-market-series": (
        "Local Market Series",
        "Looks up historical prices and exchange rates from a local MarketSeries file.",
        "JSON",
    ),
    "normalized-statement-json": (
        "Normalized JSON Statements",
        "Imports holdings, activities and tax lots. Preview missing positions and possible overlaps by account.",
        "JSON",
    ),
    "pluggy": (
        "MeuPluggy",
        "Fetches personal bank and investment data and imports balances, holdings, and available movements from a saved acquisition.",
        "REST API · JSON",
    ),
    "portfolio_performance_csv": (
        "Portfolio Performance",
        "Imports activity exports with English or German headers and the corresponding number formats.",
        "CSV",
    ),
    "quarto-portfolio-report": (
        "Quarto Portfolio Report",
        "Shows portfolio performance, linked payments and income differences in an offline dashboard with an optional BrAPI dividend calendar.",
        "HTML",
    ),
    "robinhood-csv": (
        "Robinhood U.S. Activity",
        "Imports supported trades and cash income from a U.S. Robinhood individual brokerage activity CSV.",
        "CSV",
    ),
    "sharesight-trades-csv": (
        "Sharesight All Trades Report",
        "Imports supported buys and sells from a Sharesight All Trades Report saved as CSV.",
        "CSV",
    ),
    "vanguard": (
        "Vanguard",
        "Imports holdings and activities from Vanguard CSV and OFX investment statements.",
        "CSV · OFX · QFX",
    ),
    "wealthfolio_activity_csv": (
        "Wealthfolio Activity CSV",
        "Imports Wealthfolio activities, including the status in a current Activities CSV export.",
        "CSV",
    ),
    "wealthfolio_export_json": (
        "Wealthfolio JSON",
        "Imports holdings and activities from supported older Wealthfolio JSON layouts.",
        "JSON",
    ),
}

SEARCH_TERMS = {
    **{
        slug: "nota de corretagem notas de negociação Bovespa à vista "
        + ("NuInvest" if slug == "nubank-brokerage-notes" else "")
        for slug in NOTE_ISSUERS
    },
    "allocation-drift-report": "rebalanceamento de carteira portfolio rebalancing target allocation weights ranges FX coverage câmbio faixas",
    "assetfeed-attention": "daily mentions sentiment index social attention market data menções sentimento",
    "normalized-statement-json": "position continuity statement reconciliation import preview schema validated reviewed conciliação de posições",
    "fidelity": "Fidelity CSV export transaction activity history offline dividend",
    "vanguard": "Vanguard investment statement offline transactions",
    "b3-consolidado-mensal": (
        "extrato de movimentação B3 área do investidor relatório consolidado mensal posição Excel "
        "consolidar carteira de investimentos corretoras"
    ),
    "clear-brokerage-notes": "nota de corretagem Clear nota de negociação notas Bovespa",
    "ibkr_flex_xml": "IBKR Flex Query XML Interactive Brokers download offline",
    "quarto-portfolio-report": "calendário de proventos calendário de dividendos dividend calendar proventos recebidos payment reconciliation HTML fallback",
    "robinhood-csv": "Robinhood CSV export transaction history account activity Excel",
    "sharesight-trades-csv": "Sharesight alternative migrate export trading history spreadsheet CSV",
}

ARTICLE_TITLES = {
    **{
        slug: f"Notas de corretagem em PDF · {issuer}"
        for slug, issuer in NOTE_ISSUERS.items()
    },
    "allocation-drift-report": "Compare portfolio allocation with policy targets",
    "fidelity": "Import Fidelity Activity & Orders CSV",
    "vanguard": "Import Vanguard OFX, QFX and CSV statements",
    "b3-consolidado-mensal": "Importar extrato da B3 em Excel",
    "clear-brokerage-notes": "Importar notas de corretagem da Clear",
    "robinhood-csv": "Import Robinhood account activity CSV",
}


@dataclass(frozen=True)
class Plugin:
    url: str
    name: str
    title: str
    description: str
    formats: str
    categories: tuple[str, ...]
    version: str
    api_version: str


def _plugins(root: Path) -> list[Plugin]:
    plugins = []
    for path in sorted((root / "plugins").glob("*/plugin.json")):
        if not path.with_name("README.md").is_file():
            raise FileNotFoundError(path.with_name("README.md"))
        manifest = json.loads(path.read_text(encoding="utf-8"))
        name = manifest["name"]
        title, description, formats = CATALOG_COPY.get(
            name,
            (name.replace("-", " ").replace("_", " ").title(), manifest["description"], ""),
        )
        plugins.append(
            Plugin(
                url=f"/plugins/{path.parent.name}/",
                name=name,
                title=title,
                description=description,
                formats=formats,
                categories=tuple(manifest["plugin_types"]),
                version=manifest["version"],
                api_version=manifest["api_version"],
            )
        )
    return sorted(plugins, key=lambda plugin: plugin.title.casefold())


def _category(key: str) -> tuple[str, str]:
    return CATEGORIES.get(key, (key, key))


def _card(plugin: Plugin) -> str:
    url = escape(plugin.url)
    title = escape(plugin.title)
    description = escape(plugin.description)
    formats = escape(plugin.formats)
    categories = escape(" ".join(plugin.categories))
    labels = [_category(key)[1] for key in plugin.categories]
    badges = "".join(f"<li>{escape(label)}</li>" for label in labels)
    search_fields = " ".join(
        (plugin.name, plugin.title, plugin.description, plugin.formats, *plugin.categories, *labels,
         SEARCH_TERMS.get(plugin.name, ""))
    ).rstrip()
    lang = ' hreflang="pt-BR"' if language(plugin.url) == "pt-BR" else ""
    return f"""
      <li class="kd-plugin-card" data-kd-category="{categories}" data-kd-search="{escape(search_fields)}">
        <ul class="kd-plugin-tags" aria-label="Capabilities" role="list">{badges}</ul>
        <h2><a href="{url}"{lang}>{title}<span aria-hidden="true">→</span></a></h2>
        <p>{description}</p>
        <div class="kd-plugin-card-meta"><code>{escape(plugin.name)}</code><span>{formats}</span></div>
      </li>"""


def _filter_button(key: str, label: str, count: int, *, selected: bool = False) -> str:
    pressed = "true" if selected else "false"
    return (
        f'<button type="button" data-kd-filter="{escape(key)}" aria-pressed="{pressed}">'
        f'{escape(label)}<span aria-hidden="true">{count}</span></button>'
    )


def page(root: Path) -> str:
    plugins = _plugins(root)
    counts = Counter(key for plugin in plugins for key in plugin.categories)
    categories = dict.fromkeys([*CATEGORIES, *sorted(counts)])
    filters = [_filter_button("", "All plugins", len(plugins), selected=True)]
    filters.extend(_filter_button(key, _category(key)[0], counts[key]) for key in categories if counts[key])
    cards = "".join(_card(plugin) for plugin in plugins)
    return f"""
<section class="kd-directory" aria-labelledby="kd-directory-title">
  <div class="kd-directory-heading">
    <div>
      <h1 id="kd-directory-title">Plugin directory</h1>
      <p>Find importers, market data connectors, and report plugins. <a href="/docs/how-to/offline-portfolio-tracker/">Check offline compatibility</a>.</p>
    </div>
    <a class="kd-directory-guide" href="/plugins/guide/">Plugin quickstart <span aria-hidden="true">→</span></a>
  </div>
  <div class="kd-directory-toolbar">
    <div class="kd-directory-search" role="search" aria-label="Plugin directory" hidden>
      <label for="kd-plugin-query">Search plugins</label>
      <input id="kd-plugin-query" type="search" placeholder="Name, format, or capability" autocomplete="off">
    </div>
    <p class="kd-directory-status" role="status" aria-atomic="true">{len(plugins)} plugins</p>
  </div>
  <div class="kd-directory-content">
    <div class="kd-directory-filters" role="group" aria-label="Filter by plugin capability" hidden>
      <p aria-hidden="true">Capabilities</p>
      {"".join(filters)}
    </div>
    <div class="kd-directory-results">
      <ul class="kd-plugin-grid" role="list">{cards}</ul>
      <div class="kd-directory-empty" hidden>
        <h2>No matching plugins</h2>
        <button type="button" data-kd-reset>Clear filters</button>
      </div>
    </div>
  </div>
</section>
"""


def titles(root: Path) -> dict[str, str]:
    return {
        "/plugins/": "Plugin directory",
        "/plugins/guide/": "Plugin System Quickstart",
        **{plugin.url: ARTICLE_TITLES.get(plugin.name, f"{plugin.title} plugin") for plugin in _plugins(root)},
    }


def sidebar(root: Path, url: str) -> str:
    links = [
        ("/plugins/", "Plugin directory"),
        ("/plugins/guide/", "Plugin quickstart"),
        ("/docs/reference/plugin-manifest/", "Plugin manifest"),
        ("/docs/reference/plugin-hooks/", "Plugin hooks"),
    ]
    link_items = []
    for target, label in links:
        current = ' aria-current="page"' if target == url else ""
        link_items.append(f'<li><a href="{target}"{current}>{label}</a></li>')
    plugin = next((plugin for plugin in _plugins(root) if plugin.url == url), None)
    facts = ""
    if plugin:
        keys = "<br>".join(f"<code>{escape(key)}</code>" for key in plugin.categories)
        facts = f"""
<p class="kd-plugin-sidebar-heading">Plugin manifest</p>
<dl>
  <dt>Plugin ID</dt><dd><code>{escape(plugin.name)}</code></dd>
  <dt>Plugin version</dt><dd><code>{escape(plugin.version)}</code></dd>
  <dt>API version</dt><dd><code>{escape(plugin.api_version)}</code></dd>
  <dt>Capabilities</dt><dd>{keys}</dd>
</dl>"""
    lang = ' lang="en"' if language(url) == "pt-BR" else ""
    return f"""
<div class="kd-plugin-sidebar"{lang}>
{facts}
  <nav aria-label="Plugin documentation">
    <p class="kd-plugin-sidebar-heading">Plugin documentation</p>
    <ul role="list">{"".join(link_items)}</ul>
  </nav>
</div>
"""
