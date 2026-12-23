"""Browser acceptance for an actual frozen gf861 run (not the mock fixture)."""

import json
import sys
import tempfile
import zipfile
from pathlib import Path
from urllib.parse import urljoin

import gf861_browser
from playwright.sync_api import sync_playwright

FLAGS = [
    "--use-gl=angle",
    "--use-angle=swiftshader-webgl",
    "--enable-unsafe-swiftshader",
    "--ignore-gpu-blocklist",
]


def loaded(page, selector):
    page.wait_for_function(
        """q => { const img = document.querySelector(q);
            return img && img.complete && img.naturalWidth > 0; }""",
        arg=selector,
    )


def inspect_card(page, card, task, shots):
    slot = int(card.get_attribute("data-concept-card"))
    trial = task["trials"][slot - 1]
    result = trial["result"]
    href = card.locator("a.studio-link").get_attribute("href")
    assert gf861_browser.check_studio_href(href) == result["project"]
    assert result["hash"][:16] in card.locator("img").get_attribute("src")
    card.locator("[data-floor]").first.click()
    loaded(page, "#modal-img")
    assert "-floor-1.svg" in page.locator("#modal-img").get_attribute("src")
    page.screenshot(path=shots / "plan.png")
    page.locator("#modal-close").click()
    card.locator("summary").click()
    text = card.inner_text()
    assert "[object Object]" not in text
    assert all(room in text for room in result["lux"])
    assert all(f"{n}/201" in text for n in result["rays201"].values())
    return href


def compare(page, shots):
    page.locator('[data-view-mode="compare"]').click()
    if page.locator("#compare-left-img").get_attribute("hidden") is not None:
        assert page.locator("#compare-left-empty").is_visible()
        page.select_option("#compare-left-method", "agent")
        page.select_option("#compare-left-slot", page.locator("#compare-right-slot").input_value())
    for wall, area in enumerate(("wall-tabs", "plan-wall-links")):
        page.locator(f'#{area} [data-wall-btn="{wall}"]').click()
        for side in ("left", "right"):
            selector = f"#compare-{side}-img"
            loaded(page, selector)
            assert page.locator(selector).get_attribute("src").endswith(f"-w{wall}.svg")
    gf861_browser.assert_no_overflow(page, "compare")
    page.screenshot(path=shots / "compare.png", full_page=True)
    page.locator('[data-view-mode="portfolio"]').click()


def inspect_controls(page, shots):
    page.locator('[data-brief-btn="private"]').click()
    page.select_option("#filter-select", "valid_only")
    gf861_browser.wait_house_ready(page)
    page.select_option("#house-select", "p01")
    gf861_browser.wait_house_ready(page)
    assert page.locator("#empty-portfolio-banner").is_visible()
    assert not page.locator(".is-recommended").count()
    page.locator("#show-valid-btn").click()
    assert page.locator("[data-concept-card]").count() > 0
    page.locator('[data-subset="all"]').click()
    assert page.locator("[data-concept-card]").count() == 9
    assert page.locator("[data-failure-diag]").count() > 0
    page.screenshot(path=shots / "empty.png")
    gf861_browser.assert_no_overflow(page, "refusals")
    page.fill("#search-input", "impossible")
    assert page.locator("#empty-filter-box").is_visible()
    assert not page.locator("#concepts-grid").is_visible()
    page.fill("#search-input", "")
    page.select_option("#filter-select", "all")
    gf861_browser.wait_house_ready(page)
    page.locator('[data-method-btn="b0"]').click()
    gf861_browser.wait_house_ready(page)
    assert 7 <= page.locator("[data-concept-card]").count() <= 9


def gallery(page, url, root, shots):
    page.goto(url)
    gf861_browser.wait_house_ready(page)
    key = page.input_value("#house-select")
    data = json.loads((root / "raw" / (key + ".json")).read_bytes())
    task = next(t for t in data["tasks"] if t["brief"] == "light" and t["method"] == "agent")
    assert page.locator("#decision").count() == 1
    assert task["history"][0]["text"] in page.text_content("#decision")
    assert not page.locator("#hash-warning-banner").is_visible()
    assert page.locator("[data-concept-card]").count() == len(task["portfolio"])
    if not task["portfolio"]:
        page.locator("#show-valid-btn").click()
    gf861_browser.assert_no_overflow(page, "portfolio")
    loaded(page, "#concepts-grid .svg-frame img")
    page.screenshot(path=shots / "portfolio.png", full_page=True)
    card = page.locator("[data-concept-card]").first
    if page.viewport_size["width"] == 1440:
        box = card.locator("a.studio-link").bounding_box()
        assert box["y"] + box["height"] <= 900, box
    else:
        box = card.locator("img").bounding_box()
        assert box["y"] < 730, box
    href = inspect_card(page, card, task, shots)
    compare(page, shots)
    inspect_controls(page, shots)
    return urljoin(url, href)


def archive(page, url, shots):
    page.goto(urljoin(url, "reference.html"))
    assert page.locator("#code option").count() == 93
    page.select_option("#code", "5")
    loaded(page, "#sheet img")
    assert page.locator("#features [aria-pressed=true]").inner_text().startswith("№5 ")
    gf861_browser.check_studio_href(page.locator("#open-studio").get_attribute("href"))
    gf861_browser.assert_no_overflow(page, "reference")
    page.screenshot(path=shots / "reference.png")
    page.goto(url + "?house=p01&method=once&brief=classic")
    gf861_browser.wait_house_ready(page)
    assert page.input_value("#house-select") == "p01"
    assert page.locator("[data-method-btn=once][aria-pressed=true]").count()
    assert page.locator("[data-brief-btn=classic][aria-pressed=true]").count()
    if page.evaluate("!!GF861_INDEX.summary"):
        page.locator("#estimates summary").click()
        assert page.locator("#estimates tbody tr").count() == 14
        assert page.locator("#estimates tbody tr").first.inner_text().count("[") == 7
        gf861_browser.assert_no_overflow(page, "estimates")


def check(context, url, root, shots):
    shots.mkdir(parents=True, exist_ok=True)
    errors = []
    page = context.new_page()
    gf861_browser.attach_guards(page, errors, errors, errors)
    studio_url = gallery(page, url, root, shots)
    assert not errors, errors
    archive(page, url, shots)
    page.goto(studio_url, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_selector("canvas", timeout=45000)
    page.wait_for_timeout(1800)
    assert page.evaluate("Array.from(document.querySelectorAll('canvas')).some(c=>c.width>100)")
    page.screenshot(path=shots / "studio.png")
    assert not errors, errors
    context.close()
    print("PASS", shots, flush=True)


def run(root, http):
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        browser = pw.chromium.launch(args=FLAGS)
        with zipfile.ZipFile(root / "gallery/GF861.zip") as archive:
            archive.extractall(tmp)
        local = (Path(tmp) / "index.html").as_uri()
        for protocol, url in [("http", http), ("file", local)]:
            for width, height in [(1440, 900), (390, 844)]:
                context = browser.new_context(
                    viewport={"width": width, "height": height},
                    is_mobile=width == 390,
                    has_touch=width == 390,
                )
                check(context, url, root, root / "shots" / f"{protocol}-{width}")
        browser.close()


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2])
