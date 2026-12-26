"""Playwright exercises the identical public and unpacked application."""

import sys
import tempfile
import zipfile
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path("outputs/gf863")


def capture(page, tag, block):
    page.wait_for_timeout(120)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1"), (tag, block)
    assert page.locator(".drawing svg").count() == [2, 4, 3, 3][block - 1]
    assert not page.locator("body").get_by_text("NaN").count()
    page.screenshot(path=str(OUT / "shots" / f"{tag}-{block}.png"))


def run(browser, location, tag, w):
    page = browser.new_page(viewport={"width": w, "height": 900})
    errors = []
    page.on("pageerror", lambda e: errors.append(e.stack))
    page.on("requestfailed", lambda r: errors.append(r.url))
    page.on("response", lambda r: errors.append(r.url) if r.status >= 400 else None)
    if location.startswith("file"):
        page.on(
            "request", lambda r: errors.append(r.url) if not r.url.startswith("file:") else None
        )
    page.set_default_timeout(6000)
    page.goto(location)
    assert page.locator("#download").count() == int(location.startswith("http"))
    assert page.locator("#home option").count() == 167
    capture(page, tag, 1)
    page.fill("#level", "10")
    assert "17 из 17" in page.inner_text("#curves")
    page.click("#drop")
    assert "снизилось" in page.inner_text("#curves")
    page.select_option("#home", "166")
    page.click('[data-tab="1"]')
    capture(page, tag, 2)
    page.select_option("#home", "47")
    page.select_option("#ref", "1")
    page.select_option("#wall", "1")
    page.click('[data-key="slot"][value="3"]')
    assert page.locator(".card").nth(3).get_by_text("FGW").count()
    page.click('[data-tab="2"]')
    capture(page, tag, 3)
    for n, total in [(8, "27 / 34"), (3, "2 / 1"), (4, "4 / 7")]:
        page.click(f'[data-key="n"][value="{n}"]')
        assert page.inner_text(".kpi strong") == total
        page.click(f'[data-key="slot"][value="{n - 1}"]')
    page.select_option("#home", "47")
    page.click('[data-tab="3"]')
    capture(page, tag, 4)
    assert page.locator("#home option").count() == 219
    page.select_option("#home", "218")
    for key, count in [("pure_zero", 145), ("trained_cegar", 148), ("trained_zero_ablation", 152)]:
        page.select_option("#method", key)
        page.click("#change")
        assert page.inner_text(".kpi strong") == f"{count} / 219"
    for doc in ("protocol", "results"):
        page.click(f'a[href="{doc}.html"]')
        page.wait_for_selector("article h1")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
        page.click('article a[href="index.html"]')
        page.wait_for_selector("#level")
        page.wait_for_load_state("load")
    assert not errors, errors
    page.close()


def main():
    (OUT / "shots").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as driver:
        with zipfile.ZipFile(OUT / "gallery/GF863.zip") as z:
            assert z.testzip() is None
            z.extractall(tmp)
        local = Path(tmp, "index.html").as_uri()
        browser = driver.chromium.launch(args=["--no-sandbox"])
        for url, prefix in ((sys.argv[1], "web"), (local, "zip")):
            for w in (1440, 390):
                run(browser, url, prefix + str(w), w)
                print(prefix, w, "ok", flush=True)
        browser.close()


if __name__ == "__main__":
    main()
