from __future__ import annotations

import sync as sync_impl
from klenodi.plugin_engine.hookspecs import hookimpl
from klenodi.storage import default_db_path


class Plugin:
    @hookimpl
    def state_storage_sync(self, ctx, portfolio_path, snapshots_path, options):
        return sync_impl.sync_to_duckdb(portfolio_path, snapshots_path, options or {})

    @hookimpl
    def state_storage_health(self, ctx, options):
        db_path = options["db_path"] if options and "db_path" in options else default_db_path("out")
        return {"status": "ok", "db_path": db_path}

