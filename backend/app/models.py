"""Business tables. Every table carries id/org_id/site_id/created_at/created_by/updated_at/deleted_at."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from .config import load_settings
from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return str(uuid.uuid4())


class BaseTable(Base):
    """Common columns shared by every business table."""

    __abstract__ = True

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    org_id: Mapped[str] = mapped_column(
        String(36), nullable=False, index=True, default=lambda: load_settings().org_id
    )
    site_id: Mapped[str] = mapped_column(
        String(36), nullable=False, index=True, default=lambda: load_settings().site_id
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False, default="system")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)


class Company(BaseTable):
    __tablename__ = "crm_company"
    __table_args__ = (UniqueConstraint("org_id", "site_id", "code", name="uq_company_code"),)

    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    city: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    member_level: Mapped[str] = mapped_column(String(32), nullable=False, default="标准会员")
    industry: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    headcount: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class TagDefinition(BaseTable):
    __tablename__ = "crm_tag_definition"
    __table_args__ = (
        UniqueConstraint("org_id", "site_id", "group_key", "name", name="uq_tag_group_name"),
    )

    group_key: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    description: Mapped[str] = mapped_column(String(255), nullable=False, default="")


class CompanyTag(BaseTable):
    __tablename__ = "crm_company_tag"
    __table_args__ = (
        UniqueConstraint("company_id", "tag_id", "deleted_at", name="uq_company_tag_alive"),
    )

    company_id: Mapped[str] = mapped_column(String(36), ForeignKey("crm_company.id"), nullable=False, index=True)
    tag_id: Mapped[str] = mapped_column(String(36), ForeignKey("crm_tag_definition.id"), nullable=False, index=True)


class TimelineEvent(BaseTable):
    __tablename__ = "crm_timeline_event"

    company_id: Mapped[str] = mapped_column(String(36), ForeignKey("crm_company.id"), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    actor: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    group_key: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    tag_name: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    before_value: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    after_value: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
