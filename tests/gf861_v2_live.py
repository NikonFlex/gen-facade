"""Inspect real v0.2 projects and their 3D snapshots over HTTP and from the offline ZIP."""

import json
import sys
import tempfile
import zipfile
from pathlib import Path
from urllib.parse import urljoin

import gf861_browser
import gf861_live
from playwright.sync_api import sync_playwright


def verify_card(page, task, shots):
    cards = page.locator("#concepts-grid [data-concept-card]")
    assert cards.count() == len(task["portfolio"]) >= 2
    for card in cards.all():
        slot = int(card.get_attribute("data-concept-card"))
        trial = task["trials"][slot - 1]
        href = card.locator("a.studio-link").get_attribute("href")
        assert gf861_browser.check_studio_href(href) == trial["result"]["project"]
        assert trial["result"]["hash"][:16] in card.locator("img").get_attribute("src")
    card = cards.first
    box = card.locator("a.studio-link").bounding_box()
    if page.viewport_size["width"] == 1440:
        assert box["y"] + box["height"] <= 900, box
    else:
        assert card.locator("img").bounding_box()["y"] < 760
    card.locator("[data-floor]").first.click()
    gf861_live.loaded(page, "#modal-img")
    assert "-floor-1.svg" in page.locator("#modal-img").get_attribute("src")
    page.screenshot(path=shots / "plan.png")
    page.locator("#modal-close").click()
    card.get_by_text("Покомнатный паспорт", exact=True).click()
    assert card.locator("[data-room-id]").count() > 0
    assert "/201" in card.inner_text() and "[object Object]" not in card.inner_text()
    gf861_browser.assert_no_overflow(page, "passport")
    return card.locator("a.studio-link").get_attribute("href")


def verify_views(page, shots):
    page.locator('[data-view-mode="rounds"]').click()
    assert page.locator(".patch-row").count() == 9
    assert page.locator("#rounds-container .patch-preview").count() > 0
    gf861_browser.assert_no_overflow(page, "rounds")
    page.screenshot(path=shots / "rounds.png", full_page=True)
    page.locator('[data-view-mode="graph"]').click()
    assert "1-1" in page.locator("#graph-container").inner_text()
    gf861_browser.assert_no_overflow(page, "graph")
    page.screenshot(path=shots / "graph.png")
    gf861_live.compare(page, shots)
    page.locator('[data-subset="all"]').click()
    assert page.locator("#concepts-grid [data-concept-card]").count() == 9
    assert page.locator("#concepts-grid [data-failure-diag]").count()
    gf861_browser.assert_no_overflow(page, "failures")
    if page.evaluate("!!GF861_INDEX.summary"):
        page.locator("#estimates summary").click()
        assert page.locator("#estimates tbody tr").count() == 14
        assert page.locator("#estimates tbody tr.joint").inner_text().count("[") == 7
        gf861_browser.assert_no_overflow(page, "estimates")


def gallery(page, url, root, shots):
    page.goto(url + "?house=q02&brief=light&method=agent")
    gf861_browser.wait_house_ready(page)
    assert page.input_value("#house-select") == "q02"
    assert not page.locator("#hash-warning-banner").is_visible()
    assert page.locator("#v1-switch-link").count() == int(url.startswith("http"))
    data = json.loads((root / "raw/q02.json").read_bytes())
    task = next(t for t in data["tasks"] if t["brief"] == "light" and t["method"] == "agent")
    gf861_browser.assert_no_overflow(page, "portfolio")
    gf861_live.loaded(page, "#concepts-grid .svg-frame img")
    page.screenshot(path=shots / "portfolio.png")
    href = verify_card(page, task, shots)
    verify_views(page, shots)
    page.goto(url + "?house=q02&brief=private&method=once&view=graph")
    gf861_browser.wait_house_ready(page)
    for selector in ("brief-btn=private", "method-btn=once", "view-mode=graph"):
        assert page.locator(f"[data-{selector}][aria-pressed=true]").count()
    return urljoin(url, href)


def check(context, url, root, shots):
    shots.mkdir(parents=True, exist_ok=True)
    errors = []
    page = context.new_page()
    page.set_default_timeout(60000)
    gf861_browser.attach_guards(page, errors, errors, errors)
    href = gallery(page, url, root, shots)
    assert not errors, errors
    page.goto(href, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_function("Array.from(document.querySelectorAll('canvas')).some(c=>c.width>100)")
    page.wait_for_timeout(2500)
    page.screenshot(path=shots / "studio.png")
    assert not errors, errors
    context.close()
    print("PASS", shots, flush=True)


def run(root, http):
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        browser = pw.chromium.launch(args=gf861_live.FLAGS)
        with zipfile.ZipFile(root / "gallery/GF861.zip") as archive:
            archive.extractall(tmp)
        local = (Path(tmp) / "index.html").as_uri()
        for protocol, url in [("http", http), ("file", local)]:
            if not url:
                continue
            for width, height in [(1440, 900), (390, 844)]:
                context = browser.new_context(
                    viewport={"width": width, "height": height},
                    is_mobile=width == 390,
                    has_touch=width == 390,
                )
                check(context, url, root, root / "shots" / f"{protocol}-{width}")
        browser.close()


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else None)
