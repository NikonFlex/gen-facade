"""Два ракурса, переключение шкал и методов на данных GF8.5."""

import json
from pathlib import Path

from gf84gallery_browser import start_server, wait_viewports_ready
from playwright.sync_api import sync_playwright


def main():
    root = Path("outputs/gf85")
    data = json.loads((root / "web/data.json").read_text())
    assert len(data["records"]) == 90 and len(data["houses"]) == 30
    errors = []
    server, url = start_server(root / "web")
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                headless=True,
                args=[
                    "--use-gl=angle",
                    "--use-angle=swiftshader",
                    "--enable-webgl",
                    "--ignore-gpu-blocklist",
                ],
            )
            page = browser.new_page(viewport={"width": 1360, "height": 975})
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(url + "/#h11/color/twelve", wait_until="domcontentloaded")

            def ready(key):
                page.wait_for_function(
                    "key=>document.body.dataset.selection===key", arg=key, timeout=90000
                )
                wait_viewports_ready(page, 90000)
                assert page.locator("#diagnostics .row").count() == 12
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                assert "#gf25=" in page.locator("#afterLink").get_attribute("href")

            ready("h11/color/twelve")
            assert page.locator("#summary button").count() == 5
            assert "Новое замечание" in page.locator("#diagnostics").inner_text()
            previous = page.locator("#afterLink").get_attribute("href")
            page.screenshot(path=str(root / "twelve.png"))
            page.locator('[data-mode="keep"]').click()
            ready("h11/color/keep")
            assert previous != page.locator("#afterLink").get_attribute("href")
            page.locator(".pair").screenshot(path=str(root / "keep.png"))
            page.locator('[data-mode="visual"]').click()
            ready("h11/color/visual")
            assert "CLIP" in page.locator("#vision").inner_text()
            assert page.locator("#trail .row").count() == 4
            page.wait_for_function("""() => {
                const imgs = [...document.querySelectorAll('#vision img')];
                return imgs.length === 8 && imgs.every(img => img.naturalWidth === 224)
            }""")
            page.locator("#vision").screenshot(path=str(root / "clip.png"))
            page.evaluate("location.hash='h01/roof/rules'")
            ready("h01/roof/rules")
            assert "undefined" not in page.locator("#label").inner_text()
            page.evaluate("location.hash='h11/color/visual'")
            ready("h11/color/visual")
            page.set_viewport_size({"width": 390, "height": 844})
            page.locator("#tasks button").nth(2).click()
            ready("h11/garden/visual")
            assert page.locator("#plot").is_checked()
            page.locator('[data-mode="rules"]').click()
            ready("h11/garden/rules")
            page.locator("#home").select_option("h01")
            ready("h01/garden/rules")
            page.screenshot(path=str(root / "mobile.png"))
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
    assert not errors, errors
    print("GF8.5 PLAYWRIGHT OK")


if __name__ == "__main__":
    main()
