"""HTTP surface used by the workbench page and by the end-to-end tests."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import schemas, service
from .config import load_settings
from .db import get_session
from .models import Company, CompanyTag, TagDefinition, TimelineEvent, utcnow

router = APIRouter(prefix="/api")

def join_names(values: list | None) -> str:
    """Render a stored before/after value list the way the operator reads it: 人工智能、高端装备."""
    names = [str(v) for v in (values or [])]
    return "、".join(names) if names else "空"


GROUP_LABELS = {
    "industry_direction": "产业方向",
    "need_type": "需求类型",
    "resource_capability": "资源能力",
}


def _tag_out(tag: TagDefinition) -> schemas.TagOut:
    return schemas.TagOut(
        id=tag.id,
        group_key=tag.group_key,
        name=tag.name,
        active=tag.active,
        sort_order=tag.sort_order,
        description=tag.description,
    )


def _usage_map(session: Session) -> dict[str, int]:
    rows = session.execute(
        select(CompanyTag.tag_id, func.count(CompanyTag.id))
        .where(CompanyTag.deleted_at.is_(None))
        .group_by(CompanyTag.tag_id)
    ).all()
    return {tag_id: count for tag_id, count in rows}


def _company_out(session: Session, company: Company) -> schemas.CompanyOut:
    tags = [tag for _link, tag in service.alive_tags_for_company(session, company.id)]
    return schemas.CompanyOut(
        id=company.id,
        code=company.code,
        name=company.name,
        city=company.city,
        member_level=company.member_level,
        industry=company.industry,
        headcount=company.headcount,
        tags=[_tag_out(t) for t in tags],
        updated_at=company.updated_at,
    )


@router.get("/health")
def health() -> dict:
    """Liveness probe; the schema revision proves which database this process actually holds open."""
    from .db import engine
    from .migrations_runner import current_revision

    return {"ok": True, "app": "crm-companies-workbench", "schema": current_revision(engine)}


@router.get("/crm/tag-groups")
def tag_groups(inactive: bool = False, session: Session = Depends(get_session)) -> dict:
    stmt = select(TagDefinition).where(TagDefinition.deleted_at.is_(None))
    if not inactive:
        stmt = stmt.where(TagDefinition.active.is_(True))
    rows = list(session.scalars(stmt.order_by(TagDefinition.group_key, TagDefinition.sort_order)))
    usage = _usage_map(session)
    out = []
    for group_key, label in GROUP_LABELS.items():
        tags = []
        for t in rows:
            if t.group_key != group_key:
                continue
            item = _tag_out(t).model_dump()
            item["usage_count"] = usage.get(t.id, 0)
            tags.append(item)
        out.append({"group_key": group_key, "label": label, "tags": tags})
    return {"groups": out}


@router.get("/crm/companies", response_model=schemas.CompanyPage)
def list_companies(
    tags: list[str] = Query(default=[]),
    q: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    session: Session = Depends(get_session),
) -> schemas.CompanyPage:
    # tags may arrive repeated (?tags=a&tags=b) or as one comma separated value (?tags=a,b);
    # both spellings describe the same AND set, so both are accepted and normalised here.
    tag_ids: list[str] = []
    for chunk in tags:
        for part in chunk.split(","):
            part = part.strip()
            if part and part not in tag_ids:
                tag_ids.append(part)
    rows, total = service.filter_companies(session, tag_ids, q, page, page_size)
    return schemas.CompanyPage(
        items=[_company_out(session, c) for c in rows],
        total=total,
        page=page,
        page_size=page_size,
        applied_tags=tag_ids,
    )


@router.get("/crm/companies/{company_id}", response_model=schemas.CompanyOut)
def get_company(company_id: str, session: Session = Depends(get_session)) -> schemas.CompanyOut:
    company = session.get(Company, company_id)
    if company is None or company.deleted_at is not None:
        raise HTTPException(status_code=404, detail="company not found")
    return _company_out(session, company)


@router.post("/crm/companies/tags/bulk", response_model=schemas.BulkTagOut)
def bulk_tag(payload: schemas.BulkTagIn, session: Session = Depends(get_session)) -> schemas.BulkTagOut:
    actor = payload.actor or load_settings().default_actor
    try:
        result = service.apply_tags(session, payload.company_ids, payload.tag_ids, actor)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return schemas.BulkTagOut(**result)


@router.delete("/crm/companies/{company_id}/tags/{tag_id}")
def delete_company_tag(
    company_id: str, tag_id: str, actor: str = "", session: Session = Depends(get_session)
) -> dict:
    actor = actor or load_settings().default_actor
    try:
        removed = service.remove_tag(session, company_id, tag_id, actor)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"removed": removed, "company_id": company_id, "tag_id": tag_id}


@router.get("/crm/companies/{company_id}/timeline")
def company_timeline(
    company_id: str, event_type: str = "", session: Session = Depends(get_session)
) -> dict:
    stmt = select(TimelineEvent).where(
        TimelineEvent.company_id == company_id, TimelineEvent.deleted_at.is_(None)
    )
    if event_type:
        stmt = stmt.where(TimelineEvent.event_type == event_type)
    rows = list(session.scalars(stmt.order_by(TimelineEvent.occurred_at.desc())))
    return {
        "company_id": company_id,
        "events": [
            schemas.TimelineOut(
                id=e.id,
                company_id=e.company_id,
                event_type=e.event_type,
                action=e.action,
                actor=e.actor,
                group_key=e.group_key,
                tag_name=e.tag_name,
                before_value=e.before_value or [],
                after_value=e.after_value or [],
                before_text=join_names(e.before_value),
                after_text=join_names(e.after_value),
                summary=e.summary,
                occurred_at=e.occurred_at,
            ).model_dump()
            for e in rows
        ],
    }


@router.get("/crm/tags")
def list_tags(include_inactive: bool = False, session: Session = Depends(get_session)) -> dict:
    stmt = select(TagDefinition).where(TagDefinition.deleted_at.is_(None))
    if not include_inactive:
        stmt = stmt.where(TagDefinition.active.is_(True))
    rows = list(session.scalars(stmt.order_by(TagDefinition.group_key, TagDefinition.sort_order)))
    usage = _usage_map(session)
    tags = []
    for t in rows:
        item = _tag_out(t).model_dump()
        item["usage_count"] = usage.get(t.id, 0)
        tags.append(item)
    return {"tags": tags}


@router.post("/crm/tags/{tag_id}/deactivate")
def deactivate_tag(
    tag_id: str, payload: schemas.DeactivateIn | None = None, session: Session = Depends(get_session)
) -> dict:
    tag = session.get(TagDefinition, tag_id)
    if tag is None or tag.deleted_at is not None:
        raise HTTPException(status_code=404, detail="tag not found")
    tag.active = False
    tag.updated_at = utcnow()
    session.commit()
    usage = session.scalar(
        select(CompanyTag).where(CompanyTag.tag_id == tag_id, CompanyTag.deleted_at.is_(None))
    )
    return {
        "id": tag.id,
        "group_key": tag.group_key,
        "name": tag.name,
        "active": tag.active,
        "still_assigned": usage is not None,
    }


@router.get("/crm/tags/{tag_id}/usage")
def tag_usage(tag_id: str, session: Session = Depends(get_session)) -> dict:
    tag = session.get(TagDefinition, tag_id)
    if tag is None:
        raise HTTPException(status_code=404, detail="tag not found")
    rows = list(
        session.scalars(
            select(CompanyTag.company_id).where(
                CompanyTag.tag_id == tag_id, CompanyTag.deleted_at.is_(None)
            )
        )
    )
    return {"tag_id": tag_id, "active": tag.active, "company_ids": rows, "count": len(rows)}
