"""Check every generated page and its local links, including fragments."""
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit, unquote
from xml.etree import ElementTree as ET

from localization import language

OUT = Path(__file__).resolve().parent.parent / "docs"

class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.ids = set()
        self.targets = []
        self.headings = 0
        self.language = None
        self.canonicals = []
        self.preview_images = []
        self.feed(path.read_text())

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "html":
            self.language = attrs.get("lang")
        if tag == "link" and attrs.get("rel") == "canonical":
            self.canonicals.append(attrs.get("href"))
        if tag == "h1":
            self.headings += 1
        if "id" in attrs:
            assert attrs["id"] not in self.ids, attrs
            self.ids.add(attrs["id"])
        if tag == "meta" and (attrs.get("property") == "og:image" or attrs.get("name") == "twitter:image"):
            self.preview_images.append(attrs["content"])
        for key in ("href","src"):
            if key in attrs:
                self.targets.append(attrs[key])

pages = {"/"+str(p.relative_to(OUT)).removesuffix("index.html"):Page(p)
         for p in OUT.rglob("*.html")}
links = 0
errors = []
for url,page in pages.items():
    if page.headings != 1:
        errors.append((url,"heading count",page.headings))
    if page.language != language(url):
        errors.append((url, "unexpected language", page.language))
    if page.canonicals != [f"https://klenodi.com{url}"]:
        errors.append((url, "unexpected canonical", page.canonicals))
    for image in page.preview_images:
        address = urlsplit(image)
        if address.scheme != "https" or address.netloc != "klenodi.com":
            errors.append((url, image, "invalid preview URL"))
        elif not (OUT / unquote(address.path).lstrip("/")).is_file():
            errors.append((url, image, "missing preview image"))
    for target in page.targets:
        dest = urlsplit(urljoin(url,target))
        if dest.netloc or dest.scheme:
            assert dest.scheme in ("https","http","mailto"),target
            continue
        links += 1
        path = unquote(dest.path)
        if path in pages:
            if dest.fragment and unquote(dest.fragment) not in pages[path].ids:
                errors.append((url,target,"missing anchor"))
        elif not (OUT / path.lstrip("/")).is_file():
            errors.append((url,target,"missing page"))
for asset in OUT.rglob("*.svg"):
    ET.parse(asset)
urls = {node.text.removeprefix("https://klenodi.com") for node in ET.parse(OUT/"sitemap.xml").iterfind(".//{*}loc")}
assert urls == pages.keys()-{"/404.html"},urls^pages.keys()
print(f"{len(urls)} pages plus 404, {links} internal links and assets, {len(errors)} errors")
if errors:
    raise SystemExit(errors[:12])
