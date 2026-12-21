"""Проверка вращения в опубликованной галерее и перехода к исходному проекту."""

import sys

from playwright.sync_api import sync_playwright


def drag(page, scene, dx):
    box = scene.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + dx, y, steps=6)
    page.mouse.up()


def check(browser, url):
    page = browser.new_page(viewport={"width": 1360, "height": 900})
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto(url)
    scenes = page.locator(".scene")
    scenes.first.wait_for()
    assert page.locator("iframe").count() == 0
    link = page.locator(".card").first.evaluate("a => a.href")
    drag(page, scenes.first, 90)
    assert page.url == url and page.locator(".scene iframe").count() == 1
    frame = page.locator(".scene iframe")
    frame.wait_for(state="visible", timeout=60000)
    first = frame.screenshot()
    drag(page, scenes.first, -130)
    page.wait_for_timeout(300)
    assert frame.screenshot() != first
    drag(page, scenes.nth(1), 100)
    assert frame.count() == 1 and not scenes.first.locator("iframe").count()
    page.select_option("[name=style]", "8")
    assert not frame.count()
    page.select_option("[name=style]", "")
    scenes.first.click()
    assert page.url == link
    assert not errors, errors
    page.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--enable-unsafe-swiftshader"])
        check(browser, sys.argv[1])
        browser.close()
