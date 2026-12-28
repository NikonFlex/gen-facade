"""Проверка локального HTML через Chromium без доступа к реализации."""

import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

EXPECTED = {2: "эркер", 3: "пристройка", 10: "эркер", 14: "эркер"}


def exercise(path: Path) -> None:
    with sync_playwright() as driver:
        browser = driver.chromium.launch()
        page = browser.new_page()
        page.goto(path.resolve().as_uri())
        for number in range(1, 15):
            text = page.locator("body").inner_text()
            if number in EXPECTED:
                if EXPECTED[number] not in text:
                    raise ValueError((number, text[:170]))
            if not page.evaluate(
                "document.images.length === 2 && [...document.images].every(x=>x.naturalWidth>0)"
            ):
                raise ValueError(f"Недоступна иллюстрация пары {number}")
            page.get_by_text("Дом А", exact=True).click()
            page.wait_for_load_state()
            page.evaluate("Promise.all(Array.from(document.images,x=>x.decode()))")
        with page.expect_download() as download:
            page.get_by_text("Скачать ответы", exact=True).click()
        rows = json.loads(download.value.path().read_text())
        if len(rows) != 14 or not all(r["pick"] == "A" for r in rows):
            raise ValueError("Неполная анкета")
        if not all(r["selected"] == r["order"][0] and r["version"] for r in rows):
            raise ValueError("Неверный выбор или отсутствует версия")
        if len({image for row in rows for image in row["images"]}) != 28:
            raise ValueError("Повтор иллюстраций")
        if sum(r["selected"] == "LUME" for r in rows) != 7:
            raise ValueError("Дисбаланс положения материала")
        browser.close()


if __name__ == "__main__":
    exercise(Path(sys.argv[1]))
