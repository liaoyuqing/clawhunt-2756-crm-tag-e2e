"""Idempotent seed: tag dictionary v1 (3 groups x 3 tags) plus 20 fictional companies."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import load_settings
from .models import Company, CompanyTag, TagDefinition, TimelineEvent

TAG_GROUPS: dict[str, list[tuple[str, str]]] = {
    "industry_direction": [
        ("人工智能", "以机器学习、智能体与数据智能为主业"),
        ("高端装备", "智能制造与精密装备"),
        ("绿色能源", "储能、光伏与节能服务"),
    ],
    "need_type": [
        ("融资", "股权或债权融资诉求"),
        ("场地", "办公、展厅与活动场地诉求"),
        ("人才", "研发与运营人才招聘诉求"),
    ],
    "resource_capability": [
        ("供应链", "可对外共享的采购与履约能力"),
        ("渠道", "区域与行业渠道资源"),
        ("研发", "可对外输出的研发与中试能力"),
    ],
}

# Fictional companies only: invented names, no real organisation or person is referenced.
COMPANIES: list[dict] = [
    ("C001", "启明智能科技", "上海", "人工智能", 86),
    ("C002", "澜图数据技术", "杭州", "人工智能", 54),
    ("C003", "星轨机器人", "深圳", "高端装备", 122),
    ("C004", "衡岳精密装备", "苏州", "高端装备", 210),
    ("C005", "青禾储能", "常州", "绿色能源", 96),
    ("C006", "沐光新能源", "合肥", "绿色能源", 78),
    ("C007", "叠境视觉", "北京", "人工智能", 41),
    ("C008", "川行智造", "宁波", "高端装备", 158),
    ("C009", "云栖氢能", "佛山", "绿色能源", 63),
    ("C010", "斐然算法", "南京", "人工智能", 37),
    ("C011", "恒仓物流科技", "上海", "绿色能源", 145),
    ("C012", "锐角传感", "无锡", "高端装备", 92),
    ("C013", "木石建筑设计", "成都", "绿色能源", 58),
    ("C014", "海隅生物材料", "青岛", "高端装备", 74),
    ("C015", "同频教育科技", "武汉", "人工智能", 66),
    ("C016", "长风检测", "西安", "高端装备", 88),
    ("C017", "拾光文旅", "昆明", "绿色能源", 45),
    ("C018", "澄海数据", "长沙", "人工智能", 52),
    ("C019", "沃野农业装备", "潍坊", "高端装备", 133),
    ("C020", "浔阳节能", "南昌", "绿色能源", 71),
]

# A few pre-existing assignments so the filter has non-trivial results on a fresh database.
INITIAL_TAGS: dict[str, list[tuple[str, str]]] = {
    "C001": [("industry_direction", "人工智能"), ("need_type", "融资"), ("resource_capability", "研发")],
    "C002": [("industry_direction", "人工智能"), ("need_type", "融资"), ("resource_capability", "供应链")],
    "C004": [("industry_direction", "高端装备"), ("need_type", "场地"), ("resource_capability", "研发")],
    "C005": [("industry_direction", "绿色能源"), ("need_type", "融资")],
    "C009": [("industry_direction", "绿色能源"), ("need_type", "融资"), ("resource_capability", "渠道")],
    "C012": [("industry_direction", "高端装备"), ("need_type", "融资")],
    "C007": [("industry_direction", "人工智能"), ("need_type", "人才")],
    "C010": [("industry_direction", "人工智能"), ("need_type", "融资")],
    "C014": [("industry_direction", "高端装备"), ("need_type", "场地")],
    "C017": [("industry_direction", "绿色能源"), ("need_type", "场地")],
}


def seed(session: Session) -> dict:
    settings = load_settings()
    created = {"tags": 0, "companies": 0, "assignments": 0}
    tag_index: dict[tuple[str, str], TagDefinition] = {}

    for group_key, entries in TAG_GROUPS.items():
        for order, (name, description) in enumerate(entries, start=1):
            tag = session.scalar(
                select(TagDefinition).where(
                    TagDefinition.org_id == settings.org_id,
                    TagDefinition.site_id == settings.site_id,
                    TagDefinition.group_key == group_key,
                    TagDefinition.name == name,
                )
            )
            if tag is None:
                tag = TagDefinition(
                    org_id=settings.org_id,
                    site_id=settings.site_id,
                    group_key=group_key,
                    name=name,
                    description=description,
                    sort_order=order,
                    active=True,
                    created_by="system",
                )
                session.add(tag)
                created["tags"] += 1
                session.flush()
            tag_index[(group_key, name)] = tag

    company_index: dict[str, Company] = {}
    for code, name, city, industry, headcount in COMPANIES:
        company = session.scalar(
            select(Company).where(
                Company.org_id == settings.org_id,
                Company.site_id == settings.site_id,
                Company.code == code,
            )
        )
        if company is None:
            company = Company(
                org_id=settings.org_id,
                site_id=settings.site_id,
                code=code,
                name=name,
                city=city,
                industry=industry,
                headcount=headcount,
                member_level="标准会员",
                created_by="system",
            )
            session.add(company)
            created["companies"] += 1
            session.flush()
        company_index[code] = company

    for code, pairs in INITIAL_TAGS.items():
        company = company_index[code]
        for group_key, tag_name in pairs:
            tag = tag_index[(group_key, tag_name)]
            link = session.scalar(
                select(CompanyTag).where(
                    CompanyTag.company_id == company.id,
                    CompanyTag.tag_id == tag.id,
                    CompanyTag.deleted_at.is_(None),
                )
            )
            if link is None:
                session.add(
                    CompanyTag(company_id=company.id, tag_id=tag.id, created_by="system")
                )
                created["assignments"] += 1

    session.commit()
    return created


def needs_seed(session: Session) -> bool:
    return session.scalar(select(Company.id).limit(1)) is None
