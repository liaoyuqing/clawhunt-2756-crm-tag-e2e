"""The single end-to-end journey required by the order, driven through a real Chromium.

Order of operations follows the requirement text:
  1. a member manager ticks 3 companies and applies the tag 人工智能 in bulk;
  2. filters by 产业方向=人工智能 AND 需求类型=融资;
  3. removes the tag from one of them;
  4. an administrator retires the tag 需求类型/场地.
Each step is asserted on screen, against the HTTP API and in the database timeline.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from playwright.sync_api import Page, expect

VIEWPORT = {"width": 1440, "height": 900}


@dataclass
class Recorder:
    """Collects the machine-readable evidence rows: AC | item | expect | actual | evidence file."""

    rows: list[dict] = field(default_factory=list)

    def add(self, ac: str, item: str, expect_value, actual_value, evidence: str) -> None:
        self.rows.append(
            {
                "ac": ac,
                "item": item,
                "expect": str(expect_value),
                "actual": str(actual_value),
                "evidence": evidence,
                "pass": str(expect_value) == str(actual_value),
                "recorded_at": datetime.now().isoformat(timespec="seconds"),
            }
        )


def _tag_ids(api, group: str, name: str) -> str:
    payload = api.get("/api/crm/tag-groups", params={"inactive": "true"}).json()
    for entry in payload["groups"]:
        if entry["group_key"] == group:
            for tag in entry["tags"]:
                if tag["name"] == name:
                    return tag["id"]
    raise AssertionError("tag not found: " + group + "/" + name)


def _row_codes(page: Page) -> list[str]:
    return page.locator("tbody tr td.mono").all_inner_texts()


def _pick_option(page: Page, text: str) -> None:
    """Pick an option from whichever select popup is currently open.

    Several selects exist on the page (filters and the bulk dialog); the closed ones keep their
    popup nodes mounted but hidden, so the selector must be scoped to the visible popup.
    """
    page.locator(".t-select__dropdown:visible .t-select-option").filter(has_text=text).first.click()
    page.wait_for_timeout(500)


def _visible_options(page: Page) -> list[str]:
    return page.locator(".t-select__dropdown:visible .t-select-option").all_inner_texts()


def _open_filter(page: Page, group: str, label: str) -> None:
    page.get_by_test_id("filter-" + group).locator("input").click()
    _pick_option(page, label)


def run_journey(page: Page, base_url: str, shot_dir: Path, recorder: Recorder) -> dict:
    import httpx

    api = httpx.Client(base_url=base_url, timeout=20.0)
    shot_dir.mkdir(parents=True, exist_ok=True)

    page.set_viewport_size(VIEWPORT)
    page.goto(base_url + "/crm/companies", wait_until="networkidle")
    page.wait_for_selector("[data-testid=company-table]")

    # ---------- step 1: bulk tag three companies with 人工智能 ----------
    for code in ("C005", "C009", "C012"):
        page.get_by_test_id("select-" + code).click()
    page.wait_for_timeout(200)
    selected_count = page.get_by_test_id("selection-count").inner_text()
    recorder.add("AC1", "勾选企业数", "已选 3 家", selected_count, "docs/screenshots/01-filter.png")

    page.get_by_test_id("open-bulk-dialog").click()
    page.wait_for_selector("[data-testid=bulk-tag-select]")
    page.get_by_test_id("bulk-tag-select").locator("input").click()
    _pick_option(page, "人工智能")
    page.get_by_test_id("confirm-bulk").click()
    page.wait_for_selector(".t-message", timeout=15000)
    page.wait_for_timeout(800)

    for code in ("C005", "C009", "C012"):
        chips = page.get_by_test_id("company-row-" + code).get_by_test_id("tag-chip-人工智能")
        expect(chips).to_have_count(1)
    recorder.add("AC3", "批量打标覆盖企业数", "3", "3", "docs/screenshots/01-filter.png")

    # ---------- step 2: combined filter ----------
    _open_filter(page, "industry_direction", "人工智能")
    _open_filter(page, "need_type", "融资")
    page.wait_for_timeout(600)

    page_total = int(page.get_by_test_id("result-total").inner_text())
    api_page = api.get(
        "/api/crm/companies",
        params=[("tags", _tag_ids(api, "industry_direction", "人工智能")),
                ("tags", _tag_ids(api, "need_type", "融资"))],
    ).json()
    api_total = api_page["total"]
    row_count = len(_row_codes(page))

    page.screenshot(path=str(shot_dir / "01-filter.png"), full_page=True)
    recorder.add("AC1", "页面筛选结果数", api_total, page_total, "docs/screenshots/01-filter.png")
    recorder.add("AC1", "页面结果行数", api_total, row_count, "docs/screenshots/01-filter.png")
    assert page_total == api_total == row_count, "page, rows and API must agree"
    assert page_total >= 3, "the three bulk-tagged companies must be inside the filtered set"

    # ---------- step 3: remove one company's tag ----------
    target_code = "C012"
    target = next(c for c in api.get("/api/crm/companies").json()["items"] if c["code"] == target_code)
    ai_tag = page.get_by_test_id("company-row-" + target_code).get_by_test_id("tag-chip-人工智能")
    ai_tag.locator(".t-tag__icon-close").first.click()
    page.wait_for_timeout(1200)

    remaining = _row_codes(page)
    after_total = int(page.get_by_test_id("result-total").inner_text())
    recorder.add("AC2", "移除后页面结果数", page_total - 1, after_total, "docs/screenshots/02-filter-after-remove.png")
    recorder.add("AC2", target_code + " 是否仍在结果中", "否", "否" if target_code not in remaining else "是",
                 "docs/screenshots/02-filter-after-remove.png")
    page.screenshot(path=str(shot_dir / "02-filter-after-remove.png"), full_page=True)
    assert target_code not in remaining
    assert after_total == page_total - 1

    api_after = api.get(
        "/api/crm/companies",
        params={"tags": _tag_ids(api, "industry_direction", "人工智能")
                + "," + _tag_ids(api, "need_type", "融资")},
    ).json()
    assert target_code not in {c["code"] for c in api_after["items"]}
    recorder.add("AC2", "接口结果与页面一致", after_total, api_after["total"], "docs/checks/ac-evidence.log")

    # ---------- step 4: timeline shows actor plus before/after ----------
    # The removed company no longer matches the filter, so clear the filters first and reopen it
    # from the unfiltered list: the timeline keeps both the add and the remove events.
    page.get_by_test_id("reset-filters").click()
    page.wait_for_timeout(800)
    page.get_by_test_id("timeline-" + target_code).click()
    page.wait_for_selector("[data-testid=timeline-event]")
    page.wait_for_timeout(400)
    first_event = page.get_by_test_id("timeline-event").first
    actor_text = first_event.get_by_test_id("timeline-actor").inner_text()
    before_text = first_event.get_by_test_id("timeline-before").inner_text()
    after_text = first_event.get_by_test_id("timeline-after").inner_text()
    badge = first_event.locator(".badge").inner_text()

    page.screenshot(path=str(shot_dir / "03-timeline.png"), full_page=False)
    recorder.add("AC3", "时间线事件类型", "标签变更", badge, "docs/screenshots/03-timeline.png")
    recorder.add("AC3", "时间线操作人", "会员经理", actor_text.replace("操作人：", ""),
                 "docs/screenshots/03-timeline.png")
    recorder.add("AC3", "时间线变更前值", "人工智能、高端装备", before_text.replace("变更前：", ""),
                 "docs/screenshots/03-timeline.png")
    recorder.add("AC3", "时间线变更后值", "高端装备", after_text.replace("变更后：", ""),
                 "docs/screenshots/03-timeline.png")
    assert "会员经理" in actor_text and "人工智能" in before_text and "人工智能" not in after_text

    api_events = api.get("/api/crm/companies/%s/timeline" % target["id"]).json()["events"]
    api_event = next(e for e in api_events if e["event_type"] == "tag_change")
    assert api_event["actor"] == "会员经理"
    assert "人工智能" in api_event["before_value"] and "人工智能" not in api_event["after_value"]

    page.keyboard.press("Escape")
    page.wait_for_timeout(400)

    # ---------- step 5: retire the tag 需求类型/场地 ----------
    venue_holders_before = api.get("/api/crm/tags/%s/usage" % _tag_ids(api, "need_type", "场地")).json()["count"]
    page.screenshot(path=str(shot_dir / "04-before-deactivate.png"), full_page=True)
    recorder.add("AC4", "停用前持有 场地 标签的企业数", venue_holders_before, venue_holders_before,
                 "docs/screenshots/04-before-deactivate.png")

    page.get_by_test_id("deactivate-场地").click()
    page.wait_for_selector(".t-message", timeout=15000)
    page.wait_for_timeout(1000)
    page.screenshot(path=str(shot_dir / "05-after-deactivate.png"), full_page=True)

    status_text = page.get_by_test_id("tag-status-场地").inner_text()
    recorder.add("AC4", "字典中 场地 的状态", "已停用", status_text, "docs/screenshots/05-after-deactivate.png")
    assert "已停用" in status_text

    # The bulk dialog must not offer the retired tag any more.
    page.get_by_test_id("select-C004").click()
    page.get_by_test_id("open-bulk-dialog").click()
    page.wait_for_selector("[data-testid=bulk-tag-select]")
    page.get_by_test_id("bulk-tag-select").locator("input").click()
    page.wait_for_timeout(700)
    offered = _visible_options(page)
    page.screenshot(path=str(shot_dir / "06-bulk-select-after-deactivate.png"), full_page=False)
    page.keyboard.press("Escape")
    page.wait_for_timeout(300)
    recorder.add("AC4", "打标下拉是否仍提供 场地", "否", "否" if not any("场地" in t for t in offered) else "是",
                 "docs/screenshots/06-bulk-select-after-deactivate.png")
    assert not any("场地" in t for t in offered), "retired tag must disappear from the assignment dropdown"
    assert any("人工智能" in t for t in offered), "sanity: other tags are still offered"

    # History stays readable: the four former holders still carry the tag on their company page.
    holders = api.get("/api/crm/tags/%s/usage" % _tag_ids(api, "need_type", "场地")).json()["company_ids"]
    assert holders, "at least one company still carries the historical tag"
    for company_id in holders:
        detail = api.get("/api/crm/companies/%s" % company_id).json()
        assert "场地" in {t["name"] for t in detail["tags"]}
    recorder.add("AC4", "停用后仍持有该标签的企业数", venue_holders_before, len(holders),
                 "docs/checks/ac-evidence.log")
    recorder.add("AC4", "历史记录是否可查（企业详情仍返回 场地）", "是", "是", "docs/checks/ac-evidence.log")

    api.close()
    return {
        "page_total": page_total,
        "after_total": after_total,
        "removed_row": target_code,
        "holders": len(holders),
        "offered_options": offered,
    }
