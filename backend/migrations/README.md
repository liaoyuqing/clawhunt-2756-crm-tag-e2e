# Migrations

The schema is delivered twice on purpose:

1. **Runtime bootstrap** - `backend/app/db.py::create_all` creates the same tables at application
   start, so a reviewer can run the project without installing an Alembic toolchain.
2. **Alembic-style migration** - `0001_initial.py` is a plain-Python migration module with the
   conventional `upgrade()` / `downgrade()` pair plus `revision` / `down_revision` identifiers.
   It is executed by `tools/migrate.py`, which keeps a `schema_migration` ledger table so a
   re-run is a no-op.

Both paths produce identical DDL because the migration module calls the same SQLAlchemy metadata
objects used by the ORM. On PostgreSQL the DDL is emitted with the native `UUID`/`JSONB` types
where available; on SQLite it degrades to text/JSON automatically.
