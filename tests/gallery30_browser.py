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


def check_touch(browser, url):
    page = browser.new_page(viewport={"width": 390, "height": 800}, has_touch=True, is_mobile=True)
    page.goto(url + "?style=8")
    scene = page.locator(".scene").first
    scene.scroll_into_view_if_needed()
    box = scene.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    session = page.context.new_cdp_session(page)

    def swipe(dx, dy):
        for i in range(7):
            session.send(
                "Input.dispatchTouchEvent",
                {
                    "type": "touchMove" if i else "touchStart",
                    "touchPoints": [{"x": x + dx * i / 6, "y": y + dy * i / 6}],
                },
            )
        session.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})

    swipe(100, 0)
    frame = scene.locator("iframe")
    frame.wait_for(state="visible", timeout=60000)
    assert page.url == url + "?style=8"
    offset = page.evaluate("window.scrollY")
    swipe(0, -90)
    page.wait_for_function("offset => window.scrollY > offset", arg=offset)
    page.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--enable-unsafe-swiftshader"])
        check(browser, sys.argv[1])
        check_touch(browser, sys.argv[1])
        browser.close()
