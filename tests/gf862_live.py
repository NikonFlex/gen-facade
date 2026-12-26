"""Desktop/mobile navigation, interactive SVGs, HTTP and offline ZIP."""

import sys
import tempfile
import zipfile
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path("outputs/gf862")


def capture(page, tag, tab):
    page.wait_for_selector(f"article[data-stage='{tab}']")
    page.wait_for_timeout(160)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1"), (tag, tab)
    page.screenshot(path=str(OUT / "shots" / f"{tag}-{tab}.png"))


def run(browser, location, tag, w):
    page = browser.new_page(viewport={"width": w, "height": 900})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("requestfailed", lambda req: errors.append(str(req.url)))
    page.goto(location)
    page.set_default_timeout(10000)
    capture(page, tag, 2)
    assert page.locator(".drawing svg").count() == 2
    for i in [3, 2, 4, 5]:
        page.locator("[data-niche]").nth(i).click()
        assert page.locator(".drawing svg [data-shape]").count()
    page.select_option("#method", "box")
    page.select_option("#home", "1")
    page.wait_for_selector('[data-plan="exam1"]')
    page.locator('[data-wall="1"]').first.click()
    for i in [1, 3, 4, 5, 6, 7]:
        page.locator(f'[data-tab="{i}"]').click()
        capture(page, tag, i)
        if i == 3:
            page.select_option("#strategy", "random")
            page.select_option("#pool", "natural")
            page.wait_for_selector('[data-pool="natural"]')
            page.select_option("#pool", "real")
            page.wait_for_selector('[data-pool="real"]')
            page.select_option("#strategy", "cause")
        if i == 5:
            page.select_option("#judge", "local")
            page.select_option("#hack", "8")
            assert "9/34" in page.locator("article").inner_text()
            assert page.locator(".study svg").count() == 3
        if i == 6:
            page.select_option("#transfer", "ar")
            assert "AR-Grid" in page.locator(".cap").last.inner_text()
        if i == 7:
            page.select_option("#slot", "0")
    assert page.locator("#download").count() == int(tag.startswith("web"))
    page.click('a[href="results.html"]')
    page.wait_for_selector(".report h1")
    assert page.locator(".report h2").count() >= 7
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1"), tag
    page.screenshot(path=str(OUT / "shots" / f"{tag}-report.png"))
    page.click('a[href="morphology.html"]')
    assert page.locator(".report tbody tr").count() == 23
    assert not errors, errors
    page.close()


def main():
    (OUT / "shots").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as driver:
        with zipfile.ZipFile(OUT / "gallery/GF862.zip") as z:
            z.extractall(tmp)
        local = Path(tmp, "index.html").as_uri()
        browser = driver.chromium.launch(args=["--no-sandbox"])
        for url, prefix in ((sys.argv[1], "web"), (local, "zip")):
            for width in (1440, 390):
                run(browser, url, prefix + str(width), width)
                print(prefix, width, "ok", flush=True)
        browser.close()


if __name__ == "__main__":
    main()
