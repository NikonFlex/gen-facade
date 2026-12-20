"""Exercise the local offline bundle, including response export and SVG download."""

import json
import shutil
import subprocess

from defusedxml import ElementTree
from playwright.sync_api import sync_playwright

from tools.hybrid.fresh import vocab
from tools.hybrid.fresh.d36_sweep import ROOT


def check(ok, message):
    if not ok:
        raise ValueError(message)


def open_page(browser, path, width):
    page = browser.new_page(offline=True, viewport={"width": width, "height": 1024})
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)[:300]))
    page.goto(path.as_uri())
    page.set_default_timeout(20000)
    return page, errors


def width_ok(page):
    check(page.evaluate("document.body.scrollWidth <= innerWidth"), "Горизонтальная прокрутка")


def visible(page, selector):
    page.locator(selector).evaluate("async img=>await img.decode()")
    check(page.locator(selector).evaluate("img=>img.naturalWidth===1152"), selector)


def visit(page):
    for i in range(6):
        page.locator("#houses button").nth(i).click()
        visible(page, "#ib")
        page.locator("#series button").last.click()
        for key in ["source", "center", "bottom", "free", "sparse", "dense", "chalk", "timber"]:
            page.select_option("#b", key)
            visible(page, "#ib")
            check(page.is_disabled("#gray") == (key in ("chalk", vocab.TIMBER_TONE)), key)
        page.select_option("#b", "free")
        page.click("#gray")
        for j in range(7):
            page.locator("#views button").nth(j).click()
            visible(page, "#ia")
            visible(page, "#ib")
        for label in page.locator("#levels button").all():
            label.click()
        width_ok(page)


def live(page):
    page.click("#live", timeout=60000)
    page.locator("#ca").wait_for(timeout=60000)
    check(page.locator("#cb").is_visible(), "3D")
    page.click("#plus")
    page.locator("#views button").first.click()
    page.screenshot(path=ROOT / "three.png")
    page.click("#live")


def gallery(browser, path, width):
    page, errors = open_page(browser, path, width)
    page.locator("#ib").wait_for()
    visible(page, "#ib")
    page.screenshot(path=ROOT / f"atlas-{width}.png", full_page=True)
    width_ok(page)
    with page.expect_download() as downloaded:
        page.click("#svg")
    svg = ElementTree.fromstring(downloaded.value.path().read_bytes())
    check(len(svg) == 2, "Обе развёртки")
    if width > 1000:
        visit(page)
        live(page)
    else:
        page.locator("#houses button").nth(3).click()
        visible(page, "#ia")
        width_ok(page)
    page.close()
    check(not errors, errors)


def answers(page):
    page.click("#pro")
    for i in range(12):
        if i == 1:
            page.click("#back")
            page.locator("#actions button").nth(0).click()
        page.locator("#actions button").first.wait_for()
        page.wait_for_function("!document.querySelector('#actions button').disabled")
        visible(page, "#left")
        visible(page, "#right")
        if not i:
            page.screenshot(path=ROOT / f"pairs-{page.viewport_size['width']}.png")
        page.locator("#angles button").nth(1).click()
        page.locator("#actions button").nth(i % 5).click()
        width_ok(page)


def voting(browser, path, width):
    page, errors = open_page(browser, path, width)
    answers(page)
    with page.expect_download() as downloaded:
        page.click("#save")
    data = json.loads(downloaded.value.path().read_text())
    check(len(data["responses"]) == 12, "12 ответов")
    check(all(len(item["views"]) >= 2 for item in data["responses"]), "история видов")
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Нужен Node.js")
    subprocess.run(  # noqa: S603 - fixed local program and Playwright download
        [node, "tools/hybrid/fresh/d36_votes.mjs", downloaded.value.path()],
        stdout=subprocess.DEVNULL,
        check=True,
    )
    page.close()
    check(not errors, errors)


def run(folder=ROOT / "gallery"):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--enable-unsafe-swiftshader"])
        for width, start, pairs in [
            (1380, folder / "index.html", folder / "pairs.html"),
            (390, ROOT / "D36-index.html", ROOT / "D36-pairs.html"),
        ]:
            gallery(browser, start, width)
            voting(browser, pairs, width)
            print("Offline gallery and voting passed", width, flush=True)
        browser.close()


if __name__ == "__main__":
    run()
