"""Request/response models."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class TagOut(BaseModel):
    id: str
    group_key: str
    name: str
    active: bool
    sort_order: int
    description: str = ""


class TagGroupOut(BaseModel):
    group_key: str
    tags: list[TagOut]


class CompanyOut(BaseModel):
    id: str
    code: str
    name: str
    city: str
    member_level: str
    industry: str
    headcount: int
    tags: list[TagOut]
    updated_at: datetime


class CompanyPage(BaseModel):
    items: list[CompanyOut]
    total: int
    page: int
    page_size: int
    applied_tags: list[str]


class BulkTagIn(BaseModel):
    company_ids: list[str] = Field(min_length=1)
    tag_ids: list[str] = Field(min_length=1)
    actor: str | None = None


class BulkTagOut(BaseModel):
    changed: int
    skipped: int
    companies: list[str]
    tag_names: list[str]


class TimelineOut(BaseModel):
    id: str
    company_id: str
    event_type: str
    action: str
    actor: str
    group_key: str
    tag_name: str
    before_value: list[Any]
    after_value: list[Any]
    # Human-readable renderings of the same change, so a consumer never has to parse JSON arrays:
    # 人工智能、高端装备 -> 高端装备
    before_text: str
    after_text: str
    summary: str
    occurred_at: datetime


class DeactivateIn(BaseModel):
    actor: str | None = None
