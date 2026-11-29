"""Playwright + pytest: the whole journey in one browser session, with screenshots as evidence."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

from e2e_flow import VIEWPORT, Recorder, run_journey


@pytest.fixture(scope="module")
def journey(baseline, shot_dir, check_dir):
    """Run the flow once and share its numbers with every assertion below."""
    recorder = Recorder()
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport=VIEWPORT, device_scale_factor=2, locale="zh-CN")
        page = context.new_page()
        console_errors: list[str] = []
        page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
        page.on("pageerror", lambda err: console_errors.append(str(err)))
        facts = run_journey(page, baseline, Path(shot_dir), recorder)
        context.close()
        browser.close()

    (check_dir / "ac-evidence.json").write_text(
        json.dumps(recorder.rows, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    lines = ["AC编号｜状态项｜期望值｜实测值｜证据文件"]
    for row in recorder.rows:
        lines.append(
            "｜".join([row["ac"], row["item"], row["expect"], row["actual"], row["evidence"]])
        )
    (check_dir / "ac-evidence.log").write_text("\n".join(lines) + "\n", encoding="utf-8")

    yield {"facts": facts, "rows": recorder.rows, "console_errors": console_errors}

    failed = [r for r in recorder.rows if not r["pass"]]
    assert not failed, "evidence rows that did not match: " + json.dumps(failed, ensure_ascii=False)


def test_journey_completed_and_consistent(journey):
    facts = journey["facts"]
    assert facts["page_total"] == facts["after_total"] + 1
    assert facts["removed_row"] == "C012"
    assert facts["holders"] >= 1


def test_all_four_screenshots_exist(shot_dir):
    expected = [
        "01-filter.png",
        "02-filter-after-remove.png",
        "03-timeline.png",
        "04-before-deactivate.png",
        "05-after-deactivate.png",
        "06-bulk-select-after-deactivate.png",
    ]
    for name in expected:
        path = Path(shot_dir) / name
        assert path.exists() and path.stat().st_size > 20_000, "missing or empty screenshot: " + name


def test_no_console_errors(journey):
    assert journey["console_errors"] == [], "browser console errors: " + str(journey["console_errors"][:3])


def test_evidence_log_covers_every_requirement(check_dir):
    text = (Path(check_dir) / "ac-evidence.log").read_text(encoding="utf-8")
    rows = text.strip().splitlines()[1:]
    assert len(rows) >= 10
    for ac in ("AC1", "AC2", "AC3", "AC4"):
        assert any(row.startswith(ac) for row in rows), "no evidence row for " + ac
    assert all(row.count("｜") == 4 for row in rows), "every row must carry exactly five fields"
