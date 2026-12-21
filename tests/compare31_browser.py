"""Проверка двух вопросов, слепоты, повтора после ошибки и выгрузки слепого пилота."""

import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


def trial(page):
    page.wait_for_selector("#pair:not([hidden])")
    assert page.locator("#pair img").count() == 10
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not page.locator("#report").is_visible()
    assert page.locator("#next").is_disabled()
    page.locator("label:has([name=preference][value=tie])").click()
    assert page.locator("#next").is_disabled()
    page.locator("label:has([name=diversity][value=B])").click()
    page.locator("#next").click()


def check(browser, url, width, method="mmr"):
    page = browser.new_page(viewport={"width": width, "height": 900})
    requests = []
    page.on("request", lambda r: requests.append(r.url))
    page.route("**/key-*.json", lambda route: route.abort(), times=1)
    page.goto(url)
    page.wait_for_selector("#pair:not([hidden])")
    count = int(page.locator("progress").get_attribute("max"))
    for _ in range(count):
        assert not any("key-" in path for path in requests)
        trial(page)
    page.locator("#retry").click()
    with page.expect_download() as downloaded:
        page.locator("#report a[download]").click()
    results = json.loads(Path(downloaded.value.path()).read_text())
    if method == "silhouette":
        assert results["study"] == "wave32"
    answers = results["answers"]
    summary = results["summary"]
    assert summary["preference"]["tie"] == count
    assert summary["diversity"][method] == sum(a["methods"][1] == method for a in answers)
    assert summary["same"] == sum(sorted(a) == sorted(b) for a, b in (r["sides"] for r in answers))
    assert page.locator("#summary").is_visible()
    assert len({a["style"] for a in answers}) == count
    for answer in answers:
        assert answer["preference"] == "tie" and answer["diversity"] == "B"
        assert method in answer["methods"] and len(answer["methods"]) == 2
        assert [len(side) for side in answer["sides"]] == [5, 5]
    page.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        chromium = pw.chromium.launch()
        if sys.argv[2:] == ["wave32"]:
            for width in (1360, 390):
                check(chromium, sys.argv[1], width, "silhouette")
        else:
            check(chromium, sys.argv[1], 1360)
            check(chromium, sys.argv[1] + "?block=2", 390)
        chromium.close()
