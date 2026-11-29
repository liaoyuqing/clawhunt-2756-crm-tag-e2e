"""Composite index used by the company timeline query."""
from __future__ import annotations

revision = "0002_timeline_index"
down_revision = "0001_initial"
description = "index crm_timeline_event(company_id, occurred_at)"


def upgrade(engine) -> None:
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "CREATE INDEX IF NOT EXISTS ix_timeline_company_time "
            "ON crm_timeline_event (company_id, occurred_at)"
        )


def downgrade(engine) -> None:
    with engine.begin() as conn:
        conn.exec_driver_sql("DROP INDEX IF EXISTS ix_timeline_company_time")
