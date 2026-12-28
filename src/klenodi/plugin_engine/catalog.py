from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import uuid4

from pluggy import PluginManager

from .contracts import PhaseName, PluginContext
from .loader import discover_plugins_with_warnings
from .runtime import build_manager, load_plugin_instance


def invoke_catalog_hook(pm: PluginManager, ctx: PluginContext) -> tuple[list[Any] | None, str | None]:
    """Collect list entries in Pluggy order before applying portfolio merge rules."""
    hook = pm.hook.asset_type_catalog
    if not hook.get_hookimpls():
        return None, "missing asset_type_catalog hook"

    results = hook(ctx=ctx)
    if not isinstance(results, list) or not results:
        return None, "hook returned non-list payload"

    chunks = [result for result in results if isinstance(result, list)]
    entries = [entry for chunk in chunks for entry in chunk] if chunks else None
    warning = "hook returned non-list payload" if len(chunks) != len(results) else None
    return entries, warning


def _discover_catalog_entries(plugins_dir: str | Path) -> tuple[list[Any], list[str]]:
    try:
        manifests, warnings = discover_plugins_with_warnings(plugins_dir)
    except Exception as exc:  # noqa: BLE001
        return [], [f"Asset type catalog discovery failed: {exc}"]

    ctx = PluginContext(run_id=f"asset-catalog-{uuid4().hex[:10]}", plugin_name="catalog")
    entries: list[Any] = []
    for manifest in manifests:
        if PhaseName.ASSET_TYPE_CATALOG not in manifest.plugin_types:
            continue
        prefix = f"Skipping catalog plugin '{manifest.name}':"
        if not manifest.module or not manifest.class_name:
            warnings.append(f"{prefix} missing module/class_name in manifest")
            continue

        try:
            pm = build_manager()
            plugin_obj = load_plugin_instance(Path(plugins_dir) / manifest.name, manifest)
            pm.register(plugin_obj, name=manifest.name)
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"{prefix} failed to load ({exc})")
            continue

        try:
            chunk, warning = invoke_catalog_hook(pm, ctx)
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"{prefix} hook error ({exc})")
            continue

        if warning:
            label = prefix if chunk is None else f"Catalog plugin '{manifest.name}':"
            warnings.append(f"{label} {warning}")
        if chunk is not None:
            entries.extend(chunk)

    return entries, warnings


def _entry_id(entry: Any) -> str:
    value = entry.get("id") if isinstance(entry, dict) else None
    return value.strip() if isinstance(value, str) else ""


def _merge_entries(existing: list, entries: list[Any]) -> dict[str, int]:
    seen = {entry_id for entry in existing if (entry_id := _entry_id(entry))}
    additions = []
    for entry in entries:
        entry_id = _entry_id(entry)
        if entry_id and entry_id not in seen:
            additions.append(entry)
            seen.add(entry_id)
    existing.extend(additions)
    return {"added": len(additions), "total": len(seen)}


def build_asset_type_catalog_with_warnings(plugins_dir: str | Path) -> tuple[list[dict], list[str]]:
    entries, warnings = _discover_catalog_entries(plugins_dir)
    catalog: list[dict] = []
    _merge_entries(catalog, entries)
    return catalog, warnings


def build_asset_type_catalog(plugins_dir: str | Path) -> list[dict]:
    catalog, _warnings = build_asset_type_catalog_with_warnings(plugins_dir)
    return catalog


def sync_asset_type_catalog(
    portfolio: dict[str, Any], plugins_dir: str | Path
) -> tuple[dict[str, int], list[str]]:
    existing = portfolio.get("asset_type_catalog")
    if not isinstance(existing, list):
        existing = []
        portfolio["asset_type_catalog"] = existing

    try:
        entries, warnings = _discover_catalog_entries(plugins_dir)
        return _merge_entries(existing, entries), warnings
    except Exception as exc:  # noqa: BLE001
        return _merge_entries(existing, []), [f"asset type catalog sync failed: {exc}"]
