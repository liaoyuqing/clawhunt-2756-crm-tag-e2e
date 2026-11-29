"""The one and only schema path: apply backend/migrations/*.py in revision order, once each.

Startup, the operator CLI and tools/migrate.py all call apply_migrations(), so a database created by
the test suite and one created by hand have exactly the same shape. create_all() is deliberately not
used for production paths; it only exists as a safety net for ad-hoc scripts.
"""
from __future__ import annotations

import importlib.util
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import text

from .config import REPO_ROOT

MIGRATIONS = REPO_ROOT / "backend" / "migrations"


def _load(path: Path):
    spec = importlib.util.spec_from_file_location("crm_migration_" + path.stem, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _applied(engine) -> set[str]:
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "CREATE TABLE IF NOT EXISTS schema_migration ("
            "revision VARCHAR(64) PRIMARY KEY, applied_at VARCHAR(40) NOT NULL)"
        )
        return {row[0] for row in conn.execute(text("SELECT revision FROM schema_migration"))}


def current_revision(engine) -> str:
    """Latest revision recorded in this database (empty string when the schema is not migrated)."""
    done = _applied(engine)
    return max(done) if done else ""


def apply_migrations(engine) -> list[str]:
    """Apply every pending revision; returns the revisions applied by this call (empty if none)."""
    modules = sorted((_load(p) for p in MIGRATIONS.glob("[0-9]*.py")), key=lambda m: m.revision)
    done = _applied(engine)
    applied: list[str] = []
    for module in modules:
        if module.revision in done:
            continue
        module.upgrade(engine)
        with engine.begin() as conn:
            conn.execute(
                text("INSERT INTO schema_migration (revision, applied_at) VALUES (:r, :t)"),
                {
                    "r": module.revision,
                    "t": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                },
            )
        applied.append(module.revision)
    return applied