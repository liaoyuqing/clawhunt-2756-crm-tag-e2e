"""Domain rules: tag application, filtering and timeline writing."""
from __future__ import annotations

from collections import defaultdict

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import Company, CompanyTag, TagDefinition, TimelineEvent, utcnow


def alive_tags_for_company(session: Session, company_id: str) -> list[tuple[CompanyTag, TagDefinition]]:
    stmt = (
        select(CompanyTag, TagDefinition)
        .join(TagDefinition, TagDefinition.id == CompanyTag.tag_id)
        .where(
            CompanyTag.company_id == company_id,
            CompanyTag.deleted_at.is_(None),
            TagDefinition.deleted_at.is_(None),
        )
        .order_by(TagDefinition.group_key, TagDefinition.sort_order)
    )
    return [(link, tag) for link, tag in session.execute(stmt).all()]


def tag_map(session: Session, tag_ids: list[str]) -> dict[str, TagDefinition]:
    if not tag_ids:
        return {}
    stmt = select(TagDefinition).where(TagDefinition.id.in_(tag_ids), TagDefinition.deleted_at.is_(None))
    return {t.id: t for t in session.scalars(stmt)}


def group_names(session: Session, company_id: str) -> dict[str, list[str]]:
    """Current alive tag names of one company, grouped by tag group, for timeline before/after values."""
    grouped: dict[str, list[str]] = defaultdict(list)
    for _link, tag in alive_tags_for_company(session, company_id):
        grouped[tag.group_key].append(tag.name)
    return {k: sorted(v) for k, v in grouped.items()}


def write_tag_event(
    session: Session,
    *,
    company_id: str,
    action: str,
    actor: str,
    group_key: str,
    tag_names: list[str],
    before: list[str],
    after: list[str],
) -> TimelineEvent:
    label = "、".join(tag_names)
    summary = (
        ("新增标签" if action == "add" else "移除标签")
        + "：" + label
        + "；变更前 [" + ("、".join(before) or "空") + "]"
        + " → 变更后 [" + ("、".join(after) or "空") + "]"
    )
    event = TimelineEvent(
        company_id=company_id,
        event_type="tag_change",
        action=action,
        actor=actor,
        group_key=group_key,
        tag_name=label,
        before_value=before,
        after_value=after,
        summary=summary,
        created_by=actor,
    )
    session.add(event)
    return event


def apply_tags(session: Session, company_ids: list[str], tag_ids: list[str], actor: str) -> dict:
    tags = tag_map(session, tag_ids)
    missing = [tid for tid in tag_ids if tid not in tags]
    if missing:
        raise ValueError("unknown tag ids: " + ", ".join(missing))
    inactive = [t.id for t in tags.values() if not t.active]
    if inactive:
        # A deactivated tag cannot be applied again; historical rows simply stay readable.
        raise ValueError("tag is deactivated and cannot be assigned: " + ", ".join(inactive))

    companies = list(
        session.scalars(select(Company).where(Company.id.in_(company_ids), Company.deleted_at.is_(None)))
    )
    if len(companies) != len(set(company_ids)):
        raise ValueError("unknown company ids")

    by_group: dict[str, list[TagDefinition]] = defaultdict(list)
    for tag in tags.values():
        by_group[tag.group_key].append(tag)

    changed = 0
    skipped = 0
    for company in companies:
        existing = {tag.id for _link, tag in alive_tags_for_company(session, company.id)}
        for group_key, group_tags in by_group.items():
            todo = [t for t in group_tags if t.id not in existing]
            if not todo:
                skipped += 1
                continue
            before = group_names(session, company.id).get(group_key, [])
            for tag in todo:
                session.add(CompanyTag(company_id=company.id, tag_id=tag.id, created_by=actor))
            after = sorted(set(before) | {t.name for t in todo})
            write_tag_event(
                session,
                company_id=company.id,
                action="add",
                actor=actor,
                group_key=group_key,
                tag_names=sorted(t.name for t in todo),
                before=before,
                after=after,
            )
            changed += 1
    session.commit()
    return {
        "changed": changed,
        "skipped": skipped,
        "companies": [c.id for c in companies],
        "tag_names": sorted(t.name for t in tags.values()),
    }


def remove_tag(session: Session, company_id: str, tag_id: str, actor: str) -> bool:
    tag = session.get(TagDefinition, tag_id)
    company = session.get(Company, company_id)
    if tag is None or company is None:
        raise ValueError("unknown company or tag")
    link = session.scalar(
        select(CompanyTag).where(
            CompanyTag.company_id == company_id,
            CompanyTag.tag_id == tag_id,
            CompanyTag.deleted_at.is_(None),
        )
    )
    if link is None:
        return False
    before = group_names(session, company_id).get(tag.group_key, [])
    link.deleted_at = utcnow()
    link.updated_at = utcnow()
    after = [n for n in before if n != tag.name]
    write_tag_event(
        session,
        company_id=company_id,
        action="remove",
        actor=actor,
        group_key=tag.group_key,
        tag_names=[tag.name],
        before=before,
        after=after,
    )
    session.commit()
    return True


def filter_companies(
    session: Session,
    tag_ids: list[str],
    keyword: str,
    page: int,
    page_size: int,
):
    """Companies that carry EVERY requested tag (AND semantics). Deactivated tags still match."""
    stmt = select(Company).where(Company.deleted_at.is_(None))
    if keyword:
        # The keyword is always a bound parameter; wildcards inside it are escaped so that a user
        # cannot turn the search box into a pattern match (SQLAlchemy still binds the value itself).
        raw = keyword.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        like = "%" + raw + "%"
        stmt = stmt.where(
            Company.name.like(like, escape="\\") | Company.code.like(like, escape="\\")
        )
    for tag_id in tag_ids:
        sub = (
            select(CompanyTag.company_id)
            .where(CompanyTag.tag_id == tag_id, CompanyTag.deleted_at.is_(None))
            .scalar_subquery()
        )
        stmt = stmt.where(Company.id.in_(sub))

    total = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = list(
        session.scalars(
            stmt.order_by(Company.code).offset((page - 1) * page_size).limit(page_size)
        )
    )
    return rows, total
