"""Build with Python 3.11+ and Pandoc 3. Pass a clean application checkout."""
import re
import shutil
import subprocess
import sys
from html import escape, unescape
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

import directory
import handbook
import render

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


def metadata(url, description):
    return (f'<link rel="canonical" href="{BASE}{url}">'
            f'<meta name="description" content="{escape(description, quote=True)}">')


def layout(url, title, body):
    active = "plugins" if url.startswith("/plugins/") else "docs"
    header = HEADER.replace(f'data-doc="{active}"', f'data-doc="{active}" aria-current="true"')
    script = '<script defer src="/assets/directory.js"></script>' if url == "/plugins/" else ""
    desc = re.search(r"<p>(.+?)</p>", body, re.S)
    description = plain(desc[1])[:180] if desc else title
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(title)} · Klenodi</title>{metadata(url,description)}
<link rel="icon" href="/assets/facets.svg"><link rel="stylesheet" href="/assets/fonts.css">
<link rel="stylesheet" href="/assets/site.css">{script}</head>
<body><a class="skip" href="#content">Skip to content</a>{header}
<main id="content">{body}</main>{FOOTER}<script>{MENU}</script></body></html>
"""


def contents(fragment):
    headings = re.findall(r'<h2 id="([^"]+)">(.*?)</h2>', fragment, re.S)
    if len(headings) < 3:
        return fragment
    links = "".join(f'<li><a href="#{anchor}">{escape(plain(label))}</a></li>' for anchor,label in headings)
    toc = f'<details class="toc"><summary>On this page</summary><ol>{links}</ol></details>'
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
        return url,(title,f'<div class="read">{sidebar}<article class="prose">{contents(fragment)}</article></div>')

    with ThreadPoolExecutor(max_workers=4) as pool:
        pages.update(pool.map(article,render.articles(root).items()))
    files = {url:layout(url,*content) for url,content in pages.items()}
    files["/"] = HOME.replace("</head>",metadata("/","Track holdings, income and performance in plain files with Klenodi, an open-source portfolio toolkit.")+"</head>")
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
