"""API-level contract tests for the four acceptance assertions.

These run without a browser and are the machine-readable half of the evidence: the same values
that the Playwright flow reads off the page are asserted here directly against the HTTP API.
"""
from __future__ import annotations


def _tag_ids(client, group: str) -> dict[str, str]:
    payload = client.get("/api/crm/tag-groups", params={"inactive": "true"}).json()
    for entry in payload["groups"]:
        if entry["group_key"] == group:
            return {tag["name"]: tag["id"] for tag in entry["tags"]}
    raise AssertionError("group not found: " + group)


def test_seed_baseline_is_complete(client, baseline):
    groups = client.get("/api/crm/tag-groups").json()["groups"]
    assert [g["group_key"] for g in groups] == ["industry_direction", "need_type", "resource_capability"]
    assert all(len(g["tags"]) == 3 for g in groups), "each group carries exactly 3 active tags"
    assert client.get("/api/crm/companies").json()["total"] == 20


def test_ac1_and_semantics_matches_page_total(client, baseline):
    industry = _tag_ids(client, "industry_direction")
    need = _tag_ids(client, "need_type")
    both = [industry["人工智能"], need["融资"]]
    page = client.get("/api/crm/companies", params={"tags": ",".join(both)}).json()
    assert page["total"] == len(page["items"]) == 3, "seeded AI + financing companies"
    assert {c["code"] for c in page["items"]} == {"C001", "C002", "C010"}

    wider = client.get("/api/crm/companies", params={"tags": industry["人工智能"]}).json()
    assert wider["total"] >= page["total"], "AND semantics shrink the result set, never grow it"


def test_ac2_removal_drops_company_from_filtered_result(client, baseline):
    industry = _tag_ids(client, "industry_direction")
    need = _tag_ids(client, "need_type")
    target = next(c for c in client.get("/api/crm/companies").json()["items"] if c["code"] == "C001")
    query = {"tags": industry["人工智能"] + "," + need["融资"]}

    before = client.get("/api/crm/companies", params=query).json()["total"]
    removed = client.delete(
        "/api/crm/companies/%s/tags/%s" % (target["id"], industry["人工智能"]),
        params={"actor": "会员经理"},
    ).json()
    after = client.get("/api/crm/companies", params=query).json()["total"]

    assert removed["removed"] is True
    assert after == before - 1
    codes = {c["code"] for c in client.get("/api/crm/companies", params=query).json()["items"]}
    assert "C001" not in codes


def test_ac3_timeline_records_actor_and_before_after(client, baseline):
    industry = _tag_ids(client, "industry_direction")
    target = next(c for c in client.get("/api/crm/companies").json()["items"] if c["code"] == "C003")
    client.post(
        "/api/crm/companies/tags/bulk",
        json={"company_ids": [target["id"]], "tag_ids": [industry["人工智能"]], "actor": "会员经理"},
    )
    events = client.get("/api/crm/companies/%s/timeline" % target["id"]).json()["events"]
    tag_events = [e for e in events if e["event_type"] == "tag_change"]
    assert tag_events, "a tag change must leave a timeline entry"
    event = tag_events[0]
    assert event["actor"] == "会员经理"
    assert event["before_value"] == []
    assert event["after_value"] == ["人工智能"]
    # The API also renders the pair as operator-readable text, so no consumer has to parse JSON.
    assert event["before_text"] == "空"
    assert event["after_text"] == "人工智能"
    assert "标签" in event["summary"]


def test_ac4_deactivated_tag_hidden_from_options_but_history_readable(client, baseline):
    need = _tag_ids(client, "need_type")
    venue_tag = need["场地"]
    holder = next(c for c in client.get("/api/crm/companies").json()["items"] if c["code"] == "C004")

    before_active = {t["name"] for g in client.get("/api/crm/tag-groups").json()["groups"] for t in g["tags"]}
    assert "场地" in before_active, "active dictionary offers the tag before deactivation"

    res = client.post("/api/crm/tags/%s/deactivate" % venue_tag, json={"actor": "管理员"}).json()
    assert res["active"] is False and res["still_assigned"] is True

    after_active = {t["name"] for g in client.get("/api/crm/tag-groups").json()["groups"] for t in g["tags"]}
    assert "场地" not in after_active, "a deactivated tag is no longer offered"

    # Assignment is refused, but the historical row and its evidence remain readable.
    refused = client.post(
        "/api/crm/companies/tags/bulk",
        json={"company_ids": [holder["id"]], "tag_ids": [venue_tag], "actor": "会员经理"},
    )
    assert refused.status_code == 400

    detail = client.get("/api/crm/companies/%s" % holder["id"]).json()
    assert "场地" in {t["name"] for t in detail["tags"]}, "history keeps the retired tag"
    timeline = client.get("/api/crm/companies/%s/timeline" % holder["id"]).json()["events"]
    assert all(e["event_type"] == "tag_change" for e in timeline)
    usage = client.get("/api/crm/tags/%s/usage" % venue_tag).json()
    assert usage["count"] >= 1, "usage stays countable after retirement"


def test_tag_filter_accepts_repeated_and_comma_separated_forms(client, baseline):
    """The same AND set can be spelled ?tags=a&tags=b or ?tags=a,b; both must yield the same page."""
    industry = _tag_ids(client, "industry_direction")
    need = _tag_ids(client, "need_type")
    pair = [industry["人工智能"], need["融资"]]
    comma = client.get("/api/crm/companies", params={"tags": ",".join(pair)}).json()
    repeated = client.get("/api/crm/companies", params=[("tags", item) for item in pair]).json()
    assert repeated["total"] == comma["total"] >= 1, "both spellings describe the same AND set"
    assert {c["code"] for c in repeated["items"]} == {c["code"] for c in comma["items"]}


def test_keyword_filter_treats_wildcards_literally(client, baseline):
    """A search box must not accept pattern syntax: % and _ are matched as ordinary characters."""
    every = client.get("/api/crm/companies").json()["total"]
    injected = client.get("/api/crm/companies", params={"q": "%"}).json()["total"]
    injected_underscore = client.get("/api/crm/companies", params={"q": "_"}).json()["total"]
    assert injected == 0, "a percent sign is a literal character, not a wildcard"
    assert injected_underscore == 0, "an underscore is a literal character, not a wildcard"
    assert every == 20
    real = client.get("/api/crm/companies", params={"q": "智能"}).json()
    assert real["total"] >= 1, "ordinary keyword search still works"


def test_every_tag_change_records_a_named_actor(client, baseline):
    """Audit entries must always carry an operator, either the supplied one or the configured default."""
    company = next(c for c in client.get("/api/crm/companies").json()["items"] if c["code"] == "C005")
    tag = _tag_ids(client, "resource_capability")["渠道"]
    client.post(
        "/api/crm/companies/tags/bulk",
        json={"company_ids": [company["id"]], "tag_ids": [tag], "actor": "会员经理"},
    )
    client.delete("/api/crm/companies/%s/tags/%s" % (company["id"], tag))
    events = client.get("/api/crm/companies/%s/timeline" % company["id"]).json()["events"]
    assert events, "both operations must leave a timeline entry"
    assert all(e["actor"].strip() for e in events), "no timeline entry may have an empty operator"
    assert all(e["before_text"] and e["after_text"] for e in events), "before/after are always readable"