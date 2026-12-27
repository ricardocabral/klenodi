# Klenodi website

GitHub Pages serves [klenodi.com](https://klenodi.com/) from this branch’s `docs/` directory. The site uses the Fjord design with the Facets mark. Font licenses are in [the asset directory](docs/assets/FONT-LICENSES.txt).

## Refresh the site

Use Python 3.11 or later and Pandoc 3.15. From the root of this branch, pass a separate clean checkout of the public application branch to the publisher.

```sh
python3 -B publisher/build.py /path/to/klenodi
python3 -B publisher/check.py
python3 -m http.server --bind 127.0.0.1 --directory docs 8000
```

Preview the root, handbook, plugin directory and sample tutorial at [localhost](http://127.0.0.1:8000/). Review the diff before publishing to `gh-pages`. If an article was removed or renamed, review the stale HTML file reported by the sitemap check and remove it or provide a redirect.

The application checkout supplies tracked Markdown and plugin metadata. The homepage template is in `publisher/home.html`. The handbook follows [Diátaxis](https://diataxis.fr/). Its sections, the plugin directory, and Markdown rendering have separate modules in `publisher/`. Static fonts, the original woodcut and the Facets mark live in `docs/assets/`. Keep `docs/CNAME` and `docs/.nojekyll` when updating the site.

The initial design polish used [unslop](https://heydamir.design/unslop) by [Damir Sokolovsky](https://x.com/heydamir), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

## Search and social previews

The publisher sets titles, canonical URLs, icons and social tags in `publisher/build.py`. For a new share image, open `publisher/social.html` at 1200 × 630 CSS pixels with a device scale factor of 1. Wait for the local fonts to load and save the viewport as `docs/assets/social.png`.

The Facets mark in `docs/favicon.svg` supplies the browser icon, the 96 px PNG for search and the 512 px square share image. The ICO contains 16, 32 and 48 px variants. The 180 px Apple touch icon uses the same design with square corners so the device can apply its mask.

See the [search measurement plan](publisher/SEO.md) for target queries, the
fixed set of AI searches, and public release checks.
