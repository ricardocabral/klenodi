"""Build with Python 3.11+ and Pandoc 3. Pass a clean application checkout."""
import json
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from html import escape, unescape
from pathlib import Path
from textwrap import shorten

import directory
import handbook
import render
from localization import language

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "docs"
BASE = "https://klenodi.com"
HOME = (HERE / "home.html").read_text()
HEADER = re.search(r"<header>.+?</header>", HOME, re.S)[0]
FOOTER = re.search(r"<footer>.+?</footer>", HOME, re.S)[0]
MENU = HOME.partition("<script>")[2].partition("const copy=")[0]
PROJECT = """<a href="/docs/">Handbook</a><a href="/docs/contributing/">Contributing</a>
<a href="/docs/roadmap/">Roadmap</a><a href="/docs/changelog/">Changelog</a><a href="/docs/security/">Security</a>"""


def plain(fragment):
    return unescape(re.sub(r"<[^>]*>", "", fragment)).strip()


def metadata(url, title, description):
    """Use the same title, summary and canonical URL in search and link previews."""
    canonical = escape(BASE + url, quote=True)
    title = escape(title, quote=True)
    description = escape(description, quote=True)
    locale = '<meta property="og:locale" content="pt_BR">\n' if language(url) == "pt-BR" else ""
    card = f"{BASE}/assets/social.png"
    card_alt = "Klenodi — Your portfolio in plain files. A sailboat crosses a fjord at sunset."
    return f"""
<title>{title}</title>
<meta name="description" content="{description}">
<link rel="canonical" href="{canonical}">
<link rel="icon" type="image/png" sizes="96x96" href="/favicon-96x96.png">
<link rel="icon" type="image/x-icon" sizes="16x16 32x32 48x48" href="/favicon.ico">
<link rel="icon" type="image/svg+xml" sizes="any" href="/favicon.svg">
<link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png">
<meta property="og:site_name" content="Klenodi">
{locale}<meta property="og:type" content="website">
<meta property="og:url" content="{canonical}">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{description}">
<meta property="og:image" content="{card}">
<meta property="og:image:type" content="image/png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{card_alt}">
<meta property="og:image" content="{BASE}/assets/klenodi-512.png">
<meta property="og:image:type" content="image/png">
<meta property="og:image:width" content="512">
<meta property="og:image:height" content="512">
<meta property="og:image:alt" content="Klenodi's faceted K logo">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{title}">
<meta name="twitter:description" content="{description}">
<meta name="twitter:image" content="{card}">
<meta name="twitter:image:alt" content="{card_alt}">
"""


def homepage():
    title = "Klenodi – Open-Source Portfolio Tracker"
    description = ("Import broker statements and track holdings, income and performance "
                   "on your own computer. Keep your portfolio in plain files. No account needed.")
    site = {"@context": "https://schema.org", "@type": "WebSite", "name": "Klenodi",
            "url": BASE + "/", "image": BASE + "/assets/klenodi-512.png"}
    head = metadata("/", title, description)
    head += f'<script type="application/ld+json">{json.dumps(site)}</script>\n'
    return HOME.replace("<!-- metadata -->", head)


def layout(url, title, body):
    active = "plugins" if url.startswith("/plugins/") else "docs"
    header = HEADER.replace(f'data-doc="{active}"', f'data-doc="{active}" aria-current="true"')
    script = '<script defer src="/assets/directory.js"></script>' if url == "/plugins/" else ""
    if url == "/docs/":
        description = "Tutorials, how-to guides, and reference for managing a local portfolio with Klenodi."
    else:
        desc = re.search(r"<p>(.+?)</p>", body, re.S)
        description = shorten(plain(desc[1]), width=180, placeholder="…") if desc else title
    if "klenodi" not in title.lower():
        title += " · Klenodi"
    lang = language(url)
    footer = FOOTER
    skip_label = "Skip to content"
    if lang == "pt-BR":
        header = header.replace("<header>", '<header lang="en">', 1)
        footer = footer.replace("<footer>", '<footer lang="en">', 1)
        skip_label = "Pular para o conteúdo"
    return f"""<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
{metadata(url, title, description)}
<link rel="stylesheet" href="/assets/fonts.css">
<link rel="stylesheet" href="/assets/site.css">{script}</head>
<body><a class="skip" href="#content">{skip_label}</a>{header}
<main id="content">{body}</main>{footer}<script>{MENU}</script></body></html>
"""


def contents(fragment, lang):
    headings = re.findall(r'<h2 id="([^"]+)">(.*?)</h2>', fragment, re.S)
    if len(headings) < 3:
        return fragment
    links = "".join(f'<li><a href="#{anchor}">{escape(plain(label))}</a></li>' for anchor,label in headings)
    label = "Nesta página" if lang == "pt-BR" else "On this page"
    toc = f'<details class="toc"><summary>{label}</summary><ol>{links}</ol></details>'
    return fragment.replace("</h1>", "</h1>" + toc, 1)


def build(root):
    if subprocess.check_output(["git","status","--porcelain"],cwd=root):
        raise SystemExit("Build from a clean application checkout")
    pages = handbook.pages(root)
    pages["/docs/"] = ("Handbook", pages["/docs/"][1] + f'<nav class="project-links" aria-label="Project">{PROJECT}</nav>')
    pages["/plugins/"] = ("Plugin directory", directory.page(root))
    titles = {**handbook.titles(root), **directory.titles(root)}

    def article(item):
        url, source = item
        fragment = render.article(root,source)
        title = titles.get(url) or plain(re.search(r"<h1[^>]*>(.*?)</h1>", fragment, re.S)[1])
        sidebar = (directory if url.startswith("/plugins/") else handbook).sidebar(root,url)
        sidebar = sidebar or f'<nav class="project" aria-label="Project">{PROJECT}</nav>'
        lang = language(url)
        return url,(title,f'<div class="read">{sidebar}<article class="prose">{contents(fragment, lang)}</article></div>')

    with ThreadPoolExecutor(max_workers=4) as pool:
        pages.update(pool.map(article,render.articles(root).items()))
    files = {url:layout(url,*content) for url,content in pages.items()}
    files["/"] = homepage()
    for url, content in files.items():
        dest = OUT / url.strip("/") / "index.html"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content)
    render.assets(root, OUT)
    (OUT/"assets/site.css").write_text("\n".join((HERE/f"{name}.css").read_text() for name in ("site","directory","handbook")))
    shutil.copyfile(HERE/"directory.js",OUT/"assets/directory.js")
    (OUT/"404.html").write_text(layout("/404.html","Page not found",'<article class="prose" style="padding:64px 0"><h1>Page not found</h1><p>Find a topic in the <a href="/docs/">handbook</a> or browse the <a href="/plugins/">plugin directory</a>.</p></article>'))
    (OUT/"robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {BASE}/sitemap.xml\n")
    (OUT/"sitemap.xml").write_text('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'+''.join(f'<url><loc>{BASE}{url}</loc></url>\n' for url in sorted(files))+'</urlset>\n')
    print(f"Rendered {len(files)} pages from {root.name}")


if __name__ == "__main__":
    build(Path(sys.argv[1]).resolve())
