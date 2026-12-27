"""Render the tracked Klenodi documentation with Pandoc and resolve its site URLs."""

import json
import os
import posixpath
import shutil
import subprocess
from functools import cache
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit, urlunsplit


REPOSITORY = "https://github.com/ricardocabral/klenodi"
RAW_REPOSITORY = "https://raw.githubusercontent.com/ricardocabral/klenodi"
DOC_SECTIONS = ("tutorials", "how-to", "reference", "explanation")
ASSET_DIR = Path("docs/assets")
ASSET_SUFFIXES = {".avif", ".gif", ".jpeg", ".jpg", ".png", ".svg", ".webp"}
EXTRA_ARTICLES = {
    Path("data-sample/historical-workflow/README.md"): "/docs/how-to/historical-workflow/",
    Path("CONTRIBUTING.md"): "/docs/contributing/",
    Path("ROADMAP.md"): "/docs/roadmap/",
    Path("CHANGELOG.md"): "/docs/changelog/",
    Path("SECURITY.md"): "/docs/security/",
}


@cache
def _tracked(root: Path) -> frozenset[Path]:
    paths = subprocess.check_output(["git", "ls-files", "-z"], cwd=root)
    return frozenset(Path(os.fsdecode(path)) for path in paths.split(b"\0") if path)


@cache
def _tracked_dirs(root: Path) -> frozenset[Path]:
    return frozenset(parent for path in _tracked(root) for parent in path.parents)


@cache
def _asset_paths(root: Path) -> frozenset[Path]:
    return frozenset(
        path for path in _tracked(root)
        if path.is_relative_to(ASSET_DIR) and path.suffix.lower() in ASSET_SUFFIXES
    )


@cache
def _routes(root: Path) -> dict[Path, str]:
    tracked = _tracked(root)
    routes = {
        path: route for path, route in EXTRA_ARTICLES.items() if path in tracked
    }
    for path in sorted(tracked):
        if path.parts[:1] == ("docs",) and len(path.parts) >= 3:
            if path.parts[1] in DOC_SECTIONS and path.suffix == ".md":
                routes[path] = "/" + quote(path.with_suffix("").as_posix()) + "/"
        elif path.parts[:1] == ("plugins",) and path.name == "README.md":
            route = path.parent if len(path.parts) > 2 else Path("plugins/guide")
            routes[path] = "/" + quote(route.as_posix()) + "/"
    return routes


def articles(root: Path) -> dict[str, Path]:
    """Map each article's site URL to its absolute Markdown source."""
    root = root.resolve()
    return {route: root / source for source, route in _routes(root).items()}


def _local_url(root: Path, source: Path, url: str, image: bool, source_ref: str) -> str:
    parts = urlsplit(url)
    if parts.scheme or parts.netloc or not parts.path:
        return url

    relative = unquote(parts.path)
    full = relative.lstrip("/") if parts.path.startswith("/") else source.parent / relative
    target = Path(posixpath.normpath(full))
    if target.parts[:1] == ("..",):
        raise ValueError(f"{source}: link {url!r} points outside the repository")

    routes = _routes(root)
    if target in _asset_paths(root):
        destination = "/" + quote(target.as_posix())
    elif target in routes:
        destination = routes[target]
    elif target == Path("README.md") or target == Path("."):
        destination = "/"
    elif target in {Path("docs"), Path("docs/index.md"), Path("plugins")}:
        destination = "/" + target.with_suffix("").as_posix().removesuffix("/index") + "/"
    elif target.parent == Path("docs") and target.name in DOC_SECTIONS:
        destination = "/" + target.as_posix() + "/"
    elif target / "README.md" in routes:
        destination = routes[target / "README.md"]
    elif parts.path.startswith("/") and f"/{target.as_posix()}/" in routes.values():
        destination = f"/{target.as_posix()}/"
    elif target in _tracked(root):
        encoded = quote(target.as_posix())
        git_ref = quote(source_ref)
        if image:
            destination = f"{RAW_REPOSITORY}/{git_ref}/{encoded}"
        else:
            destination = f"{REPOSITORY}/blob/{git_ref}/{encoded}"
    elif target in _tracked_dirs(root):
        destination = f"{REPOSITORY}/tree/{quote(source_ref)}/{quote(target.as_posix())}"
    else:
        raise ValueError(f"{source}: link {url!r} has no tracked or site destination")

    resolved = urlsplit(destination)
    return urlunsplit((resolved.scheme, resolved.netloc, resolved.path, parts.query, parts.fragment))


def _rewrite_links(root: Path, source: Path, node: object, source_ref: str) -> None:
    if isinstance(node, dict):
        kind = node.get("t")
        if kind in ("Link", "Image"):
            destination = node["c"][-1]
            destination[0] = _local_url(root, source, destination[0], kind == "Image", source_ref)
        for value in node.values():
            _rewrite_links(root, source, value, source_ref)
    elif isinstance(node, list):
        for value in node:
            _rewrite_links(root, source, value, source_ref)


def _pandoc(root: Path, arguments: list[str], payload: bytes | None = None) -> bytes:
    return subprocess.run(
        ["pandoc", *arguments],
        cwd=root,
        input=payload,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
    ).stdout


def article(root: Path, source: Path, *, source_ref: str | None = None) -> str:
    """Render a Markdown source to a standalone article's HTML fragment."""
    root = root.resolve()
    source = (root / source).resolve().relative_to(root)
    if source not in _tracked(root) or source.suffix != ".md":
        raise ValueError(f"{source}: expected a tracked Markdown source")

    ref = source_ref or os.environ.get("KLENODI_SOURCE_REF", "main")
    tree = json.loads(_pandoc(root, ["--from=gfm-raw_html", "--to=json", source.as_posix()]))
    _rewrite_links(root, source, tree, ref)
    return _pandoc(
        root,
        ["--from=json", "--to=html5", "--wrap=none", "--syntax-highlighting=none"],
        json.dumps(tree, ensure_ascii=False).encode(),
    ).decode()


def assets(root: Path, out: Path) -> None:
    """Copy tracked public documentation images to their site paths."""
    root = root.resolve()
    for path in sorted(_asset_paths(root)):
        source = root / path
        if source.resolve() != source or not source.is_file():
            raise ValueError(f"{path}: expected a regular documentation asset")
        destination = out / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
