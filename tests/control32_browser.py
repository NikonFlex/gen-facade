"""gf#854. Повтор примеров из отчёта, двух экспортов и открытия в студии 3.1."""

import json
import sys
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright


def download(page, selector):
    with page.expect_download() as save:
        page.click(selector)
    return save.value.path().read_bytes()


def check_facade(page):
    assert page.locator("#moves span").count() == 4
    wall = json.loads(download(page, "#json"))["input"]["fixed"][0]
    assert [round(o["u"], 6) for o in wall] == [2.68, 5.5, 8.32, 2.68, 8.32]
    assert "2 из 2" in page.inner_text("#right")
    page.select_option("#limit", ".1")
    assert page.locator("#info.warn").count() == 1
    assert not json.loads(download(page, "#json"))["input"].get("fixed")
    page.select_option("#limit", ".5")
    page.uncheck("#mirror")
    assert "2 из 2" in page.inner_text("#right")
    page.check("#mirror")
    assert page.locator("#wallResults tr").count() == 4
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.click("#modes button[value=axis]")
    assert "0,010 м" in page.inner_text("#right")
    page.click("#modes button[value=wall]")
    assert "2 из 2" in page.inner_text("#right")


def check(browser, url, studio):
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto(url)
    page.wait_for_selector("#json[download]")
    project = json.loads(download(page, "#json"))
    assert project["input"]["fixed"]
    assert download(page, "#svg").startswith(b"<svg")
    href = page.get_attribute("#studio", "href")
    view = browser.new_page()
    view.goto(studio + "#" + urlsplit(href).fragment)
    view.wait_for_selector("#save25:enabled")
    assert json.loads(download(view, "#save25"))["input"]["fixed"] == project["input"]["fixed"]
    assert download(view, "#glb").startswith(b"glTF")
    view.close()
    page.set_viewport_size({"width": 390, "height": 860})
    check_facade(page)
    examples = page.request.get(url.rstrip("/") + "/index.json").json()["examples"]
    for i, row in enumerate(examples):
        before = page.get_attribute("#json", "href")
        page.select_option("#examples", str(i))
        page.wait_for_function("old=>document.querySelector('#json').href!==old", arg=before)
        page.wait_for_function("[...document.images].every(img=>img.complete && img.naturalWidth)")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert int(page.input_value("#id")) == row["id"]
        assert bool(page.locator("#info.warn").count()) == (row["status"] != "moved")
        assert (page.get_attribute("#base", "src") != page.get_attribute("#next", "src")) == (
            row["status"] == "moved"
        )
    page.uncheck("#overlay")
    page.click("#modes button[value='2']")
    page.select_option("#style", "24")
    page.wait_for_selector("#json[download^=gf32-24-]")
    assert not errors, errors
    print(len(examples), "examples, mobile, controls, SVG, JSON, 3D and GLB OK")


with sync_playwright() as pw:
    check(pw.chromium.launch(args=["--enable-unsafe-swiftshader"]), *sys.argv[1:])
