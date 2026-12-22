"""Exercise the local report, including rejected trials and interventions."""

from pathlib import Path

from playwright.sync_api import sync_playwright

root = Path("outputs/gf818").resolve()
with sync_playwright() as pw:
    browser = pw.chromium.launch(args=["--no-sandbox"])
    for width in (1160, 390):
        page = browser.new_page(viewport={"width": width, "height": 940})
        errors = []
        page.on("pageerror", lambda exc, sink=errors: sink.append(str(exc)))
        page.goto((root / "index.html").as_uri())
        assert page.locator("#job option").count() == 144
        assert page.locator("#style option").count() == 4
        assert "остекления" in page.locator("#result").inner_text()
        for key in ("initial", "style", "partial", "diagnosis"):
            if key == "style":
                page.select_option("#style", index=2)
                assert "закрывает" in page.locator("#eye").inner_text()
                page.locator("#pilot").scroll_into_view_if_needed()
            if key in ("partial", "diagnosis"):
                page.select_option("#job", "571-h37/15" if key == "partial" else "561-h05/10")
                if key == "partial":
                    assert "4,71%" in page.locator("#result").inner_text()
                    assert page.locator("#issues li").count()
                assert page.locator("#wall option").count()
                page.select_option("#wall", index=0)
            page.evaluate("Promise.all(Array.from(document.images,img=>img.decode()))")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            if key in ("initial", "style"):
                page.screenshot(path=root / f"{key}-{width}.png")
        assert not errors, errors
        page.close()
    browser.close()
print("GF818 PLAYWRIGHT OK")
