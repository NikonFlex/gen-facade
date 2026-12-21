"""gf#853. Проверка того же интерфейса, что в галерее."""

import json
import sys

from playwright.sync_api import sync_playwright


def saved(page):
    with page.expect_download() as download:
        page.click("#save25")
    return json.loads(download.value.path().read_text())


def pick(page, mode):
    page.select_option("#mode31", mode)
    page.select_option("#style31", "8")
    page.fill("#seed31", "42")
    page.click("#find31")
    page.wait_for_selector("#pick31[open] #choices31 button", timeout=120000)
    assert page.locator("#choices31 button").count() == 5
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    for method in ["random", "rules", "score", "mmr", "showcase"]:
        page.select_option("#method31", method)
        assert page.locator("#choices31 button").count() == 5
    page.wait_for_function(
        "[...document.querySelectorAll('#choices31 img')].every(i=>i.naturalWidth)"
    )
    page.locator("#choices31 button").first.click()
    page.wait_for_selector("#save25:enabled")
    assert not page.locator("#result25.warning").count()
    return saved(page)


def check(browser, url):
    page = browser.new_page(viewport={"width": 1280, "height": 850})
    page.set_default_timeout(90000)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto(url + "?house=bar-2-1-8")
    page.wait_for_selector("#save25:enabled")
    assert page.locator("#find31").count() == 1
    before = saved(page)
    fixed = pick(page, "fixed")
    assert fixed["input"]["fixed"] and before["input"]["fixed"] == fixed["input"]["fixed"]
    assert fixed["yard"] == before["yard"]
    for element, prefix in [("#svg", b"<svg"), ("#glb", b"glTF")]:
        with page.expect_download() as download:
            page.click(element)
        data = download.value.path().read_bytes()
        assert data.startswith(prefix) and len(data) > 1024
        if element == "#glb":
            assert int.from_bytes(data[8:12], "little") == len(data)
    page.set_viewport_size({"width": 390, "height": 860})
    free = pick(page, "free")
    assert not free["input"].get("fixed")
    assert not errors, errors
    print("Fixed, free, save, mobile OK")


with sync_playwright() as pw:
    check(pw.chromium.launch(args=["--enable-unsafe-swiftshader"]), sys.argv[1])
