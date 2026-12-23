"""Playwright E2E check for the static GF11 interactive gallery.

Tests both HTTP mode and direct file:// mode against a temporary fixture
using gallery-data.js (no fetch required), or checks a real URL passed as argv[1].
"""

from __future__ import annotations

import functools
import http.server
import json
import shutil
import sys
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

GF11_DIR = Path("tools/hybrid/gf11")


def make_svg(title: str, accent: str, detail: str, size: tuple[int, int]) -> str:
    width, height = size
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}">'
        f'<rect width="{width}" height="{height}" fill="#fafbf9"/>'
        f'<rect x="24" y="24" width="{width - 48}" height="{height - 76}" fill="#eef3ef" '
        f'stroke="{accent}" stroke-width="3"/>'
        f'<rect x="86" y="76" width="110" height="125" fill="#d9e8e4" '
        f'stroke="{accent}" stroke-width="2"/>'
        f'<text x="32" y="{height - 20}" font-family="sans-serif" font-size="22" '
        f'fill="#193334">{title} · {detail}</text>'
        "</svg>"
    )


def make_card(
    views: dict[str, str],
    *,
    ok: bool,
    reason: str,
    action: str,
    windows: int,
    living: float,
    other: float,
    rays: int,
    dense_rays: int | None = None,
) -> dict:
    card = {
        "ok": ok,
        "reason": reason,
        "action": action,
        "windows": windows,
        "living": living,
        "other": other,
        "rays": rays,
        "views": dict(views),
    }
    if dense_rays is not None:
        card["denseRays"] = dense_rays
    return card


def write_fixture_site(target: Path, *, include_level: bool = True) -> None:
    target.mkdir(parents=True, exist_ok=True)
    for name in ("index.html", "style.css", "view.js"):
        src = GF11_DIR / name
        assert src.is_file(), f"Missing required file: {src}"
        shutil.copy2(src, target / name)

    houses_dir = target / "houses"
    houses_dir.mkdir(exist_ok=True)
    views_map: dict[str, dict[str, str]] = {}
    for key, (label, accent) in {
        "a": ("Схема A", "#006655"),
        "b": ("Схема B", "#1d5b79"),
        "bad": ("Недопуск", "#8b5e34"),
    }.items():
        views_map[key] = {}
        for vkey, vlabel, size in (
            ("wall", "Стена", (760, 420)),
            ("sheet", "Лист целиком", (1500, 360)),
        ):
            rel = f"houses/{key}-{vkey}.svg"
            (target / rel).write_text(make_svg(label, accent, vlabel, size), encoding="utf-8")
            views_map[key][vkey] = rel

    primary_houses = [
        {
            "id": "731-h01",
            "split": "main",
            "count": 12,
            "valid": 2,
            "kind": "pair",
            "left": make_card(
                views_map["a"],
                ok=True,
                reason="",
                action="Базовая раскладка A с увеличенными окнами гостиной.",
                windows=14,
                living=122.3,
                other=99.1,
                rays=3,
            ),
            "right": make_card(
                views_map["b"],
                ok=True,
                reason="",
                action="Альтернативная раскладка B со сдвигом осей.",
                windows=16,
                living=131.0,
                other=104.5,
                rays=2,
            ),
        },
        {
            "id": "732-h02",
            "split": "repeat",
            "count": 10,
            "valid": 1,
            "kind": "single",
            "left": make_card(
                views_map["a"],
                ok=True,
                reason="",
                action="Единственная допустимая схема окон.",
                windows=12,
                living=118.4,
                other=95.2,
                rays=3,
            ),
            "right": make_card(
                views_map["bad"],
                ok=False,
                reason="Нарушен минимум света в спальне (ниже порога).",
                action="Ближайший кандидат отклонён проверкой.",
                windows=10,
                living=110.0,
                other=72.4,
                rays=5,
            ),
        },
        {
            "id": "733-h03",
            "split": "main",
            "count": 8,
            "valid": 0,
            "kind": "none",
            "left": make_card(
                views_map["bad"],
                ok=False,
                reason="Слишком много лучей на спальню.",
                action="Кандидат 1 не прошёл проверку.",
                windows=9,
                living=98.0,
                other=81.0,
                rays=6,
            ),
            "right": None,
        },
    ]

    level_houses = [
        {
            "id": "811-l01",
            "series": "level",
            "split": "main",
            "count": 14,
            "valid": 2,
            "kind": "pair",
            "trade": True,
            "note": "Доп. заметка дома 811-l01 про совмещённый верх.",
            "compare": {
                "left": make_card(
                    views_map["bad"],
                    ok=False,
                    reason="Разные отметки верха на соседних окнах.",
                    action="Та же схема до выравнивания верха.",
                    windows=14,
                    living=121.0,
                    other=98.0,
                    rays=3,
                ),
                "right": make_card(
                    views_map["a"],
                    ok=True,
                    reason="",
                    action="Та же схема после выравнивания верха.",
                    windows=14,
                    living=125.0,
                    other=100.2,
                    rays=2,
                ),
                "note": "Замер одной схемы до и после выравнивания верха.",
            },
            "left": make_card(
                views_map["a"],
                ok=True,
                reason="",
                action="Единый верх, вариант A.",
                windows=14,
                living=125.0,
                other=100.2,
                rays=2,
                dense_rays=0,
            ),
            "right": make_card(
                views_map["b"],
                ok=True,
                reason="",
                action="Единый верх, вариант B.",
                windows=16,
                living=132.0,
                other=105.0,
                rays=2,
                dense_rays=52,
            ),
        },
        {
            "id": "812-l02",
            "series": "level",
            "split": "repeat",
            "count": 11,
            "valid": 1,
            "kind": "single",
            "left": make_card(
                views_map["a"],
                ok=True,
                reason="",
                action="Единственный вариант с единым верхом.",
                windows=12,
                living=119.5,
                other=96.0,
                rays=3,
            ),
            "right": make_card(
                views_map["bad"],
                ok=False,
                reason="Недостаточно света в кухне.",
                action="Кандидат отклонён.",
                windows=10,
                living=112.0,
                other=75.0,
                rays=4,
            ),
        },
    ]

    houses = [*primary_houses, *level_houses] if include_level else primary_houses
    data = {
        "brief": (
            "Условия допуска, минимум света в гостиной и остальных комнатах, "
            "ограничение по числу лучей на спальню и отличие двух схем окон."
        ),
        "houses": houses,
    }
    js_payload = f"globalThis.GF11_DATA = {json.dumps(data, ensure_ascii=False)};\n"
    (target / "gallery-data.js").write_text(js_payload, encoding="utf-8")


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return


def serve_dir(directory: Path) -> tuple[http.server.ThreadingHTTPServer, str]:
    handler = functools.partial(QuietHandler, directory=str(directory))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    host, port = server.server_address
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://{host}:{port}/"


def wait_imgs_ready(page: Page, timeout_ms: int = 15000) -> None:
    page.wait_for_function(
        """() => {
            const imgs = [...document.querySelectorAll('.drawing-frame img:not([hidden])')];
            return imgs.every(img => img.complete && img.naturalWidth > 0);
        }""",
        timeout=timeout_ms,
    )


def check_core(page: Page, *, is_fixture: bool, is_file: bool, has_level: bool) -> None:
    zip_link = page.locator("#download-zip")
    if is_file:
        assert zip_link.is_hidden(), "ZIP link must be hidden on file://"
    else:
        assert zip_link.is_visible(), "ZIP link must be visible over HTTP"
        assert zip_link.get_attribute("href") == "GF11.zip"

    assert page.locator("h1").inner_text().strip() == "Выбор окон по плану"
    body = page.locator("body").inner_text().lower()
    assert "условия допуска" in body if is_fixture else len(body) > 50
    if not is_fixture:
        return

    series_note = page.locator("#series-note").inner_text()
    assert ":" not in series_note
    assert "разные выборки" in series_note.lower()
    if has_level:
        assert (
            page.locator("#series-switcher button[data-series='level']").get_attribute(
                "aria-pressed"
            )
            == "true"
        )
        assert page.locator("#kpi-total").inner_text().strip() == "2"
        assert page.locator("#kpi-pair").inner_text().strip() == "1"
        assert page.locator("#kpi-single").inner_text().strip() == "1"
        assert page.locator("#kpi-none").inner_text().strip() == "0"
        assert page.locator("#house-id").inner_text().strip() == "811-l01"
        assert "совмещённый верх" in page.locator("#house-note").inner_text().lower()
    else:
        assert page.locator("#kpi-total").inner_text().strip() == "3"
        assert page.locator("#kpi-pair").inner_text().strip() == "1"
        assert page.locator("#kpi-single").inner_text().strip() == "1"
        assert page.locator("#kpi-none").inner_text().strip() == "1"
        assert page.locator("#house-id").inner_text().strip() == "731-h01"


def check_layout(page: Page, *, mobile: bool) -> None:
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    left_frame = page.locator("#panel-left .drawing-frame").bounding_box()
    right_frame = page.locator("#panel-right .drawing-frame").bounding_box()
    assert left_frame is not None and right_frame is not None
    if mobile:
        assert right_frame["y"] >= left_frame["y"] + left_frame["height"] - 4
    else:
        assert right_frame["x"] > left_frame["x"] + left_frame["width"] * 0.5
        assert abs(left_frame["y"] - right_frame["y"]) <= 1.0, (left_frame, right_frame)


def check_interactions(page: Page, *, has_level: bool) -> None:
    if has_level:
        # denseRays=0 is shown without warning; denseRays=52 shows threshold warning
        assert page.locator("#dense-left").is_visible()
        assert "0 из 201" in page.locator("#dense-left").inner_text()
        assert "превышен порог видимости" not in page.locator("#dense-left").inner_text().lower()
        assert page.locator("#dense-right").is_visible()
        assert "52 из 201" in page.locator("#dense-right").inner_text()
        assert "превышен порог видимости" in page.locator("#dense-right").inner_text().lower()
        assert page.locator("#status-right").inner_text().strip() == "Допущено"

        # House 811-l01 has compare & trade=True (compare cards have no denseRays -> hidden)
        assert page.locator("#mode-switcher").is_visible()
        page.locator("#mode-switcher button[data-mode='before']").click()
        wait_imgs_ready(page)
        assert page.locator("#dense-left").is_hidden()
        assert page.locator("#dense-right").is_hidden()
        assert page.locator("#title-left").inner_text().strip() == "До выравнивания"
        assert page.locator("#title-right").inner_text().strip() == "После выравнивания"
        assert "до и после выравнивания" in page.locator("#house-note").inner_text().lower()
        assert "найд" not in page.locator("#house-note").inner_text().lower()
        assert page.locator("#kpi-total").inner_text().strip() == "2"
        check_layout(page, mobile=False)

        # Switching to house without compare restores normal pair mode & hides mode switcher
        page.locator("#btn-next").click()
        wait_imgs_ready(page)
        assert page.locator("#house-id").inner_text().strip() == "812-l02"
        assert page.locator("#mode-switcher").is_hidden()
        assert page.locator("#title-left").inner_text().strip() == "Вариант A"
        assert page.locator("#title-right").inner_text().strip() == "Вариант B"

        # Filter trade selects compromise subset (overlapping with pair)
        page.select_option("#filter-kind", "trade")
        wait_imgs_ready(page)
        assert page.locator("#house-id").inner_text().strip() == "811-l01"
        assert page.locator("#kpi-pair").inner_text().strip() == "1"
        page.select_option("#filter-kind", "all")

        # Switch to primary series explicitly; KPIs and houses update independently
        page.locator("#series-switcher button[data-series='primary']").click()
        wait_imgs_ready(page)
        assert page.locator("#kpi-total").inner_text().strip() == "3"
        assert page.locator("#kpi-none").inner_text().strip() == "1"
        assert page.locator("#house-id").inner_text().strip() == "731-h01"

    # Legend mentions Pareto compromise rule and 21 / 47 / 201 without colons
    legend_text = page.locator(".foot").inner_text()
    assert ":" not in legend_text
    assert "10 лк" in legend_text.lower()
    assert "1 луч" in legend_text.lower()
    assert "21" in legend_text
    assert "47 из 201" in legend_text

    # Synchronous wall -> sheet switch + zoom lightbox
    page.locator("#view-switcher button[data-view='sheet']").click()
    wait_imgs_ready(page)
    assert page.locator("#svg-left").get_attribute("src") == "houses/a-sheet.svg"
    assert page.locator("#svg-right").get_attribute("src") == "houses/b-sheet.svg"
    assert page.locator("#open-right").get_attribute("href") == "houses/b-sheet.svg"

    page.locator("#zoom-right").click()
    assert page.locator("#lightbox").is_visible()
    assert page.locator("#lightbox-img").get_attribute("src") == "houses/b-sheet.svg"
    page.keyboard.press("ArrowRight")
    assert page.locator("#house-id").inner_text().strip() == "731-h01"
    page.locator("#lightbox-close").click()
    assert page.locator("#lightbox").is_hidden()

    page.locator("#view-switcher button[data-view='wall']").click()
    wait_imgs_ready(page)

    # Filter kind=single: asymmetric refusal reason must NOT shift drawing frames
    page.select_option("#filter-kind", "single")
    wait_imgs_ready(page)
    assert page.locator("#house-id").inner_text().strip() == "732-h02"
    assert "нарушен минимум света" in page.locator("#reason-right").inner_text().lower()
    assert page.locator("#reason-left").is_hidden()
    check_layout(page, mobile=False)

    # Filter kind=none: right card is null, left has reason
    page.select_option("#filter-kind", "none")
    wait_imgs_ready(page)
    assert page.locator("#house-id").inner_text().strip() == "733-h03"
    assert "лучей на спальню" in page.locator("#reason-left").inner_text().lower()
    assert page.locator("#empty-right").is_visible()
    check_layout(page, mobile=False)

    # Reset kind, test split=repeat
    page.select_option("#filter-kind", "all")
    page.select_option("#filter-split", "repeat")
    wait_imgs_ready(page)
    assert page.locator("#house-id").inner_text().strip() == "732-h02"

    # Reset split, test next/prev and #id deep link
    page.select_option("#filter-split", "all")
    wait_imgs_ready(page)
    page.locator("#btn-next").click()
    wait_imgs_ready(page)
    assert page.locator("#house-id").inner_text().strip() == "732-h02"
    page.locator("#btn-prev").click()
    wait_imgs_ready(page)
    assert page.locator("#house-id").inner_text().strip() == "731-h01"


def verify_url(
    url: str,
    *,
    is_fixture: bool,
    is_file: bool = False,
    has_level: bool = True,
    shot_dir: Path | None = None,
) -> None:
    errors: list[str] = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.on("pageerror", lambda exc: errors.append(f"pageerror: {exc}"))
        page.on(
            "console",
            lambda msg: errors.append(f"console.error: {msg.text}")
            if msg.type == "error"
            else None,
        )
        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        wait_imgs_ready(page)
        check_core(page, is_fixture=is_fixture, is_file=is_file, has_level=has_level)
        check_layout(page, mobile=False)
        if shot_dir:
            shot_dir.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(shot_dir / "desktop.png"), full_page=True)
        if is_fixture:
            check_interactions(page, has_level=has_level)
            # Hashchange with active filters must switch series and clear filter if needed
            page.select_option("#filter-kind", "none")
            wait_imgs_ready(page)
            page.evaluate("() => { location.hash = '#732-h02'; }")
            wait_imgs_ready(page)
            assert page.locator("#house-id").inner_text().strip() == "732-h02"
            if has_level:
                page.select_option("#filter-kind", "single")
                page.evaluate("() => { location.hash = '#811-l01'; }")
                wait_imgs_ready(page)
                assert page.locator("#house-id").inner_text().strip() == "811-l01"
                assert (
                    page.locator("#series-switcher button[data-series='level']").get_attribute(
                        "aria-pressed"
                    )
                    == "true"
                )
                # Direct link ?mode=before#811-l01 opens directly in before/after mode
                page.goto(f"{url}?mode=before#811-l01", wait_until="domcontentloaded")
                wait_imgs_ready(page)
                assert page.locator("#title-left").inner_text().strip() == "До выравнивания"
                assert page.locator("#title-right").inner_text().strip() == "После выравнивания"

        mobile = browser.new_page(viewport={"width": 390, "height": 844})
        mobile.on("pageerror", lambda exc: errors.append(f"mobile pageerror: {exc}"))
        mobile.goto(url, wait_until="domcontentloaded", timeout=30000)
        wait_imgs_ready(mobile)
        check_layout(mobile, mobile=True)
        if shot_dir:
            mobile.screenshot(path=str(shot_dir / "mobile.png"), full_page=True)
        mobile.close()
        page.close()
        browser.close()
    assert not errors, errors
    mode = "file://" if is_file else "http"
    print(f"GF11 browser OK ({mode}, level={has_level}): {url}")


def main() -> int:
    if len(sys.argv) > 1:
        target = sys.argv[1]
        shots = Path(sys.argv[2]) if len(sys.argv) > 2 else None
        verify_url(target, is_fixture=False, is_file=target.startswith("file://"), shot_dir=shots)
        return 0
    with tempfile.TemporaryDirectory(prefix="gf11-gallery-test-") as tmp:
        tmp_path = Path(tmp)
        site_new = tmp_path / "site-new"
        write_fixture_site(site_new, include_level=True)
        server, url = serve_dir(site_new)
        try:
            verify_url(url, is_fixture=True, is_file=False, has_level=True)
        finally:
            server.shutdown()
            server.server_close()
        verify_url(
            (site_new / "index.html").as_uri(),
            is_fixture=True,
            is_file=True,
            has_level=True,
        )

        # Backward compatibility: legacy fixture without `series` field
        site_old = tmp_path / "site-old"
        write_fixture_site(site_old, include_level=False)
        verify_url(
            (site_old / "index.html").as_uri(), is_fixture=True, is_file=True, has_level=False
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
