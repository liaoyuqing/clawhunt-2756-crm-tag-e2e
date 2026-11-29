"""Minimal migration runner: applies backend/migrations/*.py in revision order, once each."""
from __future__ import annotations

import importlib.util
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "backend"))

from sqlalchemy import text  # noqa: E402

from app.db import engine  # noqa: E402

MIGRATIONS = REPO / "backend" / "migrations"


def load_module(path: Path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def applied(conn) -> set[str]:
    conn.exec_driver_sql(
        "CREATE TABLE IF NOT EXISTS schema_migration ("
        "revision VARCHAR(64) PRIMARY KEY, applied_at VARCHAR(40) NOT NULL)"
    )
    return {row[0] for row in conn.execute(text("SELECT revision FROM schema_migration"))}


def main() -> int:
    modules = []
    for path in sorted(MIGRATIONS.glob("[0-9]*.py")):
        modules.append(load_module(path))
    modules.sort(key=lambda m: m.revision)

    with engine.connect() as conn:
        done = applied(conn)
        conn.commit()

    count = 0
    for module in modules:
        if module.revision in done:
            print("skip " + module.revision)
            continue
        module.upgrade(engine)
        with engine.begin() as conn:
            conn.execute(
                text("INSERT INTO schema_migration (revision, applied_at) VALUES (:r, :t)"),
                {"r": module.revision, "t": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")},
            )
        print("apply " + module.revision)
        count += 1
    print("migrations applied: " + str(count))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
