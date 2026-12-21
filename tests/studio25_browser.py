"""Проверка готовой локальной сборки. Запуск с URL страницы в первом аргументе."""

import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


def ready(page):
    page.wait_for_selector("#save25:enabled")
    assert page.locator("#drawing svg").count()


def save(page):
    with page.expect_download() as download:
        page.click("#save25")
    return json.loads(Path(download.value.path()).read_text())


def check_link(page):
    page.click("#link25")
    original = page.url
    page.select_option("#plot25", "2")
    page.click("#near25")
    page.select_option("#material", "wood")
    ready(page)
    expected = save(page)
    assert expected["yard"]["plot"] == 2 and expected["focus"]
    assert expected["input"]["material"] == "wood"
    assert page.url != original
    page.reload()
    ready(page)
    assert save(page) == expected


def scene(page):
    # Субпиксельный сдвиг формы при появлении ошибки меняет округление границ
    # снимка в Chromium. Сравниваем целые пиксели внутри скруглённых углов.
    canvas = page.locator("#stage canvas")
    canvas.evaluate("c => c.scrollIntoView({block:'center'})")
    box = canvas.bounding_box()
    clip = {key: round(value) + (16 if key in ("x", "y") else -32) for key, value in box.items()}
    return page.screenshot(
        clip=clip, style="#error,#stage>:not(canvas){visibility:hidden!important}"
    )


def check_rejection(page):
    page.select_option("#part21", "1")
    page.click("#items21")
    ready(page)
    before = save(page)
    view = scene(page)
    page.fill("#width", "-1")
    page.locator("#width").dispatch_event("change")
    assert page.is_enabled("#save25") and page.is_enabled("#glb")
    assert page.locator("#drawing svg").count()
    assert page.locator("#width").input_value() == str(before["input"]["width"])
    assert save(page) == before
    assert page.is_visible("#error")
    assert scene(page) == view
    assert page.is_enabled("#undo21")
    page.click("#undo21")
    ready(page)
    assert save(page)["input"]["decor"] != before["input"]["decor"]


def check_missing(page):
    assert page.is_hidden("#links21")
    if not page.is_visible("#compare25"):
        page.locator("details").filter(has=page.locator("#compare25")).locator("summary").click()
    page.eval_on_selector("#style25", "s => s.selectedIndex = -1")
    page.click("#compare25")
    page.click("#start25")
    assert not page.is_visible("#peers25")
    assert "карточ" in page.inner_text("#message25").lower()


def check_demos(page, url):
    page.goto(url + "?demo=loggia")
    ready(page)
    assert save(page)["input"]["decks"][0]["loggia"]
    page.select_option("#material", "wood")
    ready(page)
    edited = save(page)["input"]
    assert edited["material"] == "wood" and edited["decks"][0]["loggia"]
    page.goto(url + "?demo=neighbour")
    ready(page)
    page.select_option("#front25", "90")
    ready(page)
    project = save(page)
    assert project["input"]["plot"]["front"] == project["yard"]["front"] == 90
    assert "без соседей" in page.inner_text("#result25")


def main(url):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--enable-unsafe-swiftshader"])
        page = browser.new_page(viewport={"width": 960, "height": 720})
        page.set_default_timeout(60000)
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.goto(url + "?house=missing&plot=oops")
        ready(page)
        if "2.4" not in page.inner_text("#message25"):
            errors.append("Нет предупреждения о замене")
        for check in (check_missing, check_link, check_rejection):
            check(page)
        check_demos(page, url)
        browser.close()
        assert not errors, errors
        print("Ссылка 2.4, выбор, F5, сохранение и откат проверены")


if __name__ == "__main__":
    main(sys.argv[1])
