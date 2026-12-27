"""Navigation and index pages for the Klenodi handbook."""

import re
from dataclasses import dataclass
from html import escape
from pathlib import Path

from localization import language


@dataclass(frozen=True)
class Article:
    url: str
    title: str
    description: str = ""


@dataclass(frozen=True)
class Section:
    title: str
    description: str
    featured: tuple[str, ...]
    groups: tuple[tuple[str, tuple[str, ...]], ...]


SECTIONS = {
    "tutorials": Section(
        "Tutorials",
        "Walk through a sample portfolio or build a working plugin from a scaffold.",
        ("first-plugin",),
        (("", ("first-portfolio", "first-plugin")),),
    ),
    "how-to": Section(
        "How-to guides",
        "Import records, answer portfolio questions, and keep your data recoverable.",
        ("import-a-statement", "importar-extrato-b3", "compare-twr-and-mwr", "analyze-portfolio-with-ai"),
        (
            (
                "Import and maintain your portfolio",
                (
                    "offline-portfolio-tracker",
                    "import-a-statement",
                    "importar-extrato-b3",
                    "consolidar-carteira-b3",
                    "compare-tesouro-direto-statements",
                    "import-clear-brokerage-notes",
                    "import-notas-de-corretagem",
                    "import-fidelity-csv",
                    "import-vanguard-ofx",
                    "import-ibkr-flex-xml",
                    "import-robinhood-activity",
                    "enter-and-correct-activities",
                    "desdobramento-e-grupamento-de-acoes",
                    "track-stock-splits",
                    "work-with-multi-currency",
                    "summarize-income",
                    "conferir-dividendos-recebidos",
                    "review-personal-workflows",
                ),
            ),
            (
                "Analyze performance",
                (
                    "compute-performance",
                    "compare-twr-and-mwr",
                    "portfolio-benchmark",
                    "portfolio-rebalancing-example",
                    "rebalanceamento-de-carteira",
                    "replay-performance-data",
                    "capture-and-replay-analysis",
                    "reconcile-profit-fx-and-split-revisions",
                    "historical-workflow",
                ),
            ),
            ("Render and check reports", ("render-a-report", "calendario-de-proventos", "report-browser-qa")),
            (
                "Connect other tools",
                (
                    "query-external-data",
                    "analyze-portfolio-with-ai",
                    "use-portfolio-context",
                    "read-portfolio-context-example",
                    "measure-core-workflow",
                ),
            ),
            (
                "Migrate and recover data",
                (
                    "migrate-a-portfolio",
                    "migrate-from-sharesight",
                    "back-up-before-migration",
                    "run-a-migration",
                    "author-a-migration",
                    "recover-from-crash",
                ),
            ),
        ),
    ),
    "reference": Section(
        "Reference",
        "Look up command options, file formats, and the contracts behind calculations and extensions.",
        ("cli", "schemas", "bundled-plugins"),
        (
            (
                "Commands and storage",
                ("cli", "schemas", "storage-layout", "export-format", "migrations"),
            ),
            (
                "Import and reconcile",
                (
                    "import-diagnostics",
                    "reviewed-imports",
                    "reconciliation-codes",
                    "internal-transfers",
                    "enrichment",
                ),
            ),
            (
                "Performance and income",
                (
                    "performance-output",
                    "calendar-performance",
                    "analysis-comparison",
                    "historical-valuation",
                    "profit-attribution",
                    "income-plan",
                    "fii-history",
                ),
            ),
            (
                "Prices and currency",
                ("market-series", "market-events", "historical-fx", "benchmark-fx", "fx-snapshot-fields"),
            ),
            (
                "Plugins and external agents",
                ("bundled-plugins", "plugin-manifest", "plugin-hooks", "agent-read-contract"),
            ),
        ),
    ),
    "explanation": Section(
        "Explanation",
        "Understand Klenodi’s design choices, from local storage to performance calculations.",
        ("product-scope", "plugin-architecture", "calculation-trust"),
        (
            (
                "Architecture and extensions",
                ("product-scope", "schema-design", "plugin-architecture", "plugin-compatibility"),
            ),
            (
                "Calculations and data integrity",
                (
                    "calculation-trust",
                    "cross-importer-dedup",
                    "storage-durability",
                    "multi-currency-engine",
                    "performance-methodology",
                ),
            ),
        ),
    ),
}

EXTERNAL_ARTICLES = {
    "../plugins/README.md": ("bundled-plugins", "/plugins/"),
    "../data-sample/historical-workflow/README.md": (
        "historical-workflow",
        "/docs/how-to/historical-workflow/",
    ),
}

SECTION_MARKS = {
    "tutorials": "M3 4h18v16H3z M7 9l3 3-3 3 M13 15h4",
    "how-to": "M5 6l1.5 1.5L9 5 M5 12l1.5 1.5L9 11 M5 18l1.5 1.5L9 17 M12 6h7 M12 12h7 M12 18h7",
    "reference": "M4 5h5a3 3 0 0 1 3 3v13a3 3 0 0 0-3-3H4z M12 8a3 3 0 0 1 3-3h5v13h-5a3 3 0 0 0-3 3",
    "explanation": "M12 3a9 9 0 1 0 0 18a9 9 0 0 0 0-18z M15.5 8.5l-2 5-5 2 2-5z",
}


def _article_url(section: str, slug: str) -> str:
    return f"/docs/{section}/{slug}/"


def _section_url(section: str) -> str:
    return f"/docs/{section}/"


def _index_entries(root: Path) -> dict[str, Article]:
    entries = {}
    section = ""
    index = (root / "docs" / "index.md").read_text(encoding="utf-8")
    for line in index.splitlines():
        heading = re.match(r"## \[[^\]]+\]\(([^/]+)/\)", line)
        if heading:
            section = heading[1]
        item = re.match(r"- \[([^\]]+)\]\(([^)]+)\)(?: — (.+))?$", line)
        if not item:
            continue
        title, target, description = item.groups()
        if target in EXTERNAL_ARTICLES:
            slug, url = EXTERNAL_ARTICLES[target]
        else:
            path = Path(target)
            if path.parent.name != section or path.suffix != ".md":
                continue
            slug = path.stem
            url = _article_url(section, slug)
        entries[_article_url(section, slug)] = Article(url, title, (description or "").replace("`", ""))
    return entries


def titles(root: Path) -> dict[str, str]:
    """Read the display title of every authored handbook article."""
    result = {}
    for section in SECTIONS:
        for path in sorted((root / "docs" / section).glob("*.md")):
            heading = next(
                (line[2:].strip() for line in path.read_text(encoding="utf-8").splitlines() if line.startswith("# ")),
                path.stem.replace("-", " ").capitalize(),
            )
            result[_article_url(section, path.stem)] = heading.removeprefix("Tutorial: ")
    return result


def _section_articles(root: Path) -> dict[str, list[tuple[str, list[Article]]]]:
    articles = {url: Article(url, title) for url, title in titles(root).items()}
    articles.update(_index_entries(root))
    result = {}
    for section, spec in SECTIONS.items():
        available = {url: article for url, article in articles.items() if url.startswith(_section_url(section))}
        groups = []
        for label, slugs in spec.groups:
            group = []
            for slug in slugs:
                url = _article_url(section, slug)
                if url in available:
                    group.append(available.pop(url))
            if group:
                groups.append((label, group))
        if available:
            groups.append(("More topics", sorted(available.values(), key=lambda article: article.title.casefold())))
        result[section] = groups
    return result


def _arrow(direction: str = "right") -> str:
    glyph = {"right": "→", "up": "↗", "left": "←"}[direction]
    return f'<span class="kb-arrow" aria-hidden="true">{glyph}</span>'


def _article_link(article: Article, *, row: bool = False, current: str = "") -> str:
    selected = ' aria-current="page"' if article.url == current else ""
    lang = ' lang="pt-BR"' if language(article.url) == "pt-BR" else ""
    arrow = _arrow("up" if article.url.startswith("https://") else "right") if row else ""
    description = (
        f'<span class="kb-row-detail">{escape(article.description)}</span>' if row and article.description else ""
    )
    label = f'<span>{escape(article.title)}{description}</span>' if row else escape(article.title)
    return f'<a href="{escape(article.url)}"{selected}{lang}>{label}{arrow}</a>'


def _section_links(current: str) -> str:
    links = []
    for section, spec in SECTIONS.items():
        selected = ' aria-current="page"' if section == current else ""
        links.append(f'<a href="{_section_url(section)}"{selected}>{spec.title}</a>')
    return '<nav class="kb-tabs" aria-label="Documentation sections">' + "".join(links) + "</nav>"


def _overview(root: Path) -> str:
    indexed = _index_entries(root)
    cards = []
    for section, spec in SECTIONS.items():
        icon = (
            '<svg class="kb-mark" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            'stroke-width="1.4" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true">'
            f'<path d="{SECTION_MARKS[section]}"/></svg>'
        )
        links = "".join(
            f"<li>{_article_link(indexed[_article_url(section, slug)])}</li>"
            for slug in spec.featured
            if _article_url(section, slug) in indexed
        )
        cards.append(
            f'<section class="kb-door">{icon}'
            f'<h2><a href="{_section_url(section)}">{spec.title}{_arrow()}</a></h2>'
            f'<p>{spec.description}</p><ul>{links}</ul></section>'
        )
    return f"""
<div class="kb-page">
  <section class="kb-landing">
    <div class="kb-landing-copy">
      <h1>Klenodi documentation</h1>
    </div>
    <section class="kb-start">
      <h2>New to Klenodi?</h2>
      <p>Use the sample data to validate a portfolio, take a snapshot, and inspect a report.</p>
      <a href="/docs/tutorials/first-portfolio/">Create your first portfolio {_arrow()}</a>
    </section>
  </section>
  <div class="kb-doors">{"".join(cards)}</div>
</div>
"""


def _section_index(section: str, groups: list[tuple[str, list[Article]]]) -> str:
    spec = SECTIONS[section]
    listings = []
    for label, articles in groups:
        rows = "".join(f"<li>{_article_link(article, row=True)}</li>" for article in articles)
        if label:
            listings.append(f'<section class="kb-topic"><h2>{escape(label)}</h2><ul>{rows}</ul></section>')
        else:
            listings.append(f'<div class="kb-topic"><ul>{rows}</ul></div>')
    return f"""
<div class="kb-page kb-category">
  <div class="kb-category-head">
    <a class="kb-back" href="/docs/">{_arrow("left")} Documentation</a>
    <h1>{spec.title}</h1>
    <p>{spec.description}</p>
  </div>
  {_section_links(section)}
  <div class="kb-topics">{"".join(listings)}</div>
</div>
"""


def pages(root: Path) -> dict[str, tuple[str, str]]:
    """Render the landing page and section indexes as fragments."""
    groups = _section_articles(root)
    result = {"/docs/": ("Klenodi documentation", _overview(root))}
    for section, spec in SECTIONS.items():
        result[_section_url(section)] = (spec.title, _section_index(section, groups[section]))
    return result


def sidebar(root: Path, url: str) -> str:
    """Build article navigation with the current article's topic expanded."""
    section = url.removeprefix("/docs/").partition("/")[0]
    if section not in SECTIONS:
        return ""
    groups = _section_articles(root)[section]
    items = []
    for slug, spec in SECTIONS.items():
        if slug != section:
            items.append(f'<li><a href="{_section_url(slug)}">{spec.title}</a></li>')
            continue
        topics = []
        for label, articles in groups:
            listing = "<ul>" + "".join(f"<li>{_article_link(article, current=url)}</li>" for article in articles) + "</ul>"
            if label and len(groups) > 1:
                expanded = " open" if any(article.url == url for article in articles) else ""
                listing = f"<details{expanded}><summary>{escape(label)}</summary>{listing}</details>"
            topics.append(listing)
        items.append(
            f'<li class="kb-aside-section"><a href="{_section_url(slug)}">{spec.title}</a>{"".join(topics)}</li>'
        )
    panel = (
        '<nav class="kb-aside-nav" aria-label="Documentation">'
        f'<a class="kb-back" href="/docs/">{_arrow("left")} Documentation</a>'
        f'<ul class="kb-aside-sections">{"".join(items)}</ul>'
        "</nav>"
    )
    lang = ' lang="en"' if language(url) == "pt-BR" else ""
    return (
        f'<aside class="kb-aside"{lang}>'
        f'<div class="kb-aside-desktop">{panel}</div>'
        f'<details class="kb-aside-mobile"><summary>Browse documentation</summary>{panel}</details>'
        "</aside>"
    )
