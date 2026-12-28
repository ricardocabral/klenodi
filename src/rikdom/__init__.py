"""Compatibility imports for tools and plugins written before the Klenodi rename."""

import sys
from importlib import import_module

from klenodi import __version__ as __version__

# Share the actual modules: loading a plugin's exceptions or dataclasses twice
# would give the old plugin and the new host different Python types.
for _name in (
    "_resources", "activities", "aggregate", "benchmarks", "cli", "fx", "import_normalization",
    "income", "performance", "performance_periods", "performance_report", "policy", "storage", "validate",
    "plugin_engine", "plugin_engine.contracts", "plugin_engine.errors",
    "plugin_engine.hookspecs", "plugin_engine.loader", "plugin_engine.manifest",
    "plugin_engine.pipeline", "plugin_engine.runtime", "reconciliation",
    "reconciliation.reports",
):
    _module = import_module(f"klenodi.{_name}")
    sys.modules[f"{__name__}.{_name}"] = _module
    if "." not in _name:
        globals()[_name] = _module
