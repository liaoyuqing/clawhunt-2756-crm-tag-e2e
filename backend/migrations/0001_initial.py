"""Initial CRM schema (Alembic-shaped, plain Python)."""
from __future__ import annotations

from sqlalchemy import inspect

revision = "0001_initial"
down_revision = None
description = "crm_company, crm_tag_definition, crm_company_tag, crm_timeline_event"


def upgrade(engine) -> None:
    from app import models  # noqa: F401
    from app.db import Base

    Base.metadata.create_all(bind=engine)


def downgrade(engine) -> None:
    from app import models  # noqa: F401
    from app.db import Base

    inspector = inspect(engine)
    existing = set(inspector.get_table_names())
    for table in reversed(Base.metadata.sorted_tables):
        if table.name in existing:
            table.drop(bind=engine, checkfirst=True)
