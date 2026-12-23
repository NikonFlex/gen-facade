"""Playwright E2E check for the static GF10 catalog-limits gallery.

Runs against temporary fixture data (12 houses x 9 variants = 108 jobs)
served on an ephemeral loopback port, plus offline GF10.zip via file://,
or against a real gallery URL passed as argv[1].
"""

from __future__ import annotations

import functools
import http.server
import json
import shutil
import sys
import tempfile
import threading
import zipfile
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

GF10_DIR = Path("tools/hybrid/gf10")
METHOD_KEYS = ("base", "edit", "design", "axes")
SUMMARY_KEYS = ("edit", "design", "axes")
METHOD_LABELS = {
    "base": "Исходный дом",
    "edit": "Правки GF9.1",
    "design": "Раскладки GF10",
    "axes": "Размеры на прежних осях",
}
VIEW_KEYS = ("entry", "living", "sheet")
VIEW_LABELS = {"entry": "Вход", "living": "Гостиная", "sheet": "Лист целиком"}
HOUSE_VARIANTS = tuple(
    (goal, material)
    for goal in (5, 10, 15)
    for material in ("plaster", "brick", "wood")
)
MATERIAL_LABELS = {"plaster": "штукатурка", "brick": "кирпич", "wood": "дерево"}


def make_svg(title: str, accent: str, detail: str, view_size: tuple[int, int]) -> str:
    width, height = view_size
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


def build_method(
    views: dict[str, str],
    *,
    full: bool,
    gain: float,
    finish: float,
    outside: int,
    windows: int,
    action: str,
) -> dict:
    return {
        "full": full,
        "gain": gain,
        "finish": finish,
        "outside": outside,
        "windows": windows,
        "action": action,
        "views": dict(views),
    }


def make_case(house_idx: int, var_idx: int) -> tuple[tuple[bool, int], tuple[bool, int]]:
    """Return ((edit_full, edit_outside), (design_full, design_outside))."""
    if house_idx == 1 and var_idx == 1:
        return (False, 0), (True, 0)  # design_only, no consent
    if house_idx == 1 and var_idx == 2:
        return (True, 0), (False, 0)  # edit_only
    if house_idx == 1 and var_idx == 3:
        return (True, 0), (True, 2)  # both_full, asymmetric consent on right
    if house_idx == 1 and var_idx == 4:
        return (False, 0), (False, 0)  # both_fail
    mod = (house_idx + var_idx) % 4
    if mod == 0:
        return (False, 0), (True, 0)
    if mod == 1:
        return (True, 0), (True, 1 if (house_idx + var_idx) % 5 == 0 else 0)
    if mod == 2:
        return (True, 1), (False, 0)
    return (False, 0), (False, 0)


def build_fixture_jobs(svgs: dict[str, dict[str, str]], house_count: int = 12) -> list[dict]:
    jobs: list[dict] = []
    for house_idx in range(1, house_count + 1):
        house_id = f"73{(house_idx - 1) % 9 + 1}-h{house_idx:02d}"
        for var_idx, (goal, material) in enumerate(HOUSE_VARIANTS, start=1):
            job_id = f"{house_id}/{var_idx}"
            req = f"Свет +{goal}%, отделка — {MATERIAL_LABELS[material]}. Дом {house_id}."
            (e_full, e_out), (d_full, d_out) = make_case(house_idx, var_idx)
            jobs.append(
                {
                    "id": job_id,
                    "request": req,
                    "goal": goal,
                    "material": material,
                    "methods": {
                        "base": build_method(
                            svgs["base"],
                            full=False,
                            gain=0.0,
                            finish=100.0,
                            outside=0,
                            windows=6,
                            action="Исходная раскладка окон без правок.",
                        ),
                        "edit": build_method(
                            svgs["edit"],
                            full=e_full,
                            gain=round(goal * (1.06 if e_full else 0.72), 1),
                            finish=100.0 if e_full else 90.0,
                            outside=e_out,
                            windows=6,
                            action="Лучшая правка GF9.1 после общих проверок GF10.",
                        ),
                        "design": build_method(
                            svgs["design"],
                            full=d_full,
                            gain=round(goal * (1.12 if d_full else 0.8), 1),
                            finish=100.0 if d_full else 95.0,
                            outside=d_out,
                            windows=8 if d_full else 7,
                            action="Лучшая раскладка окон GF10 по плану.",
                        ),
                        "axes": build_method(
                            svgs["axes"],
                            full=d_full and (var_idx % 2 == 1),
                            gain=round(goal * (1.08 if d_full else 0.76), 1),
                            finish=100.0 if d_full else 92.0,
                            outside=0,
                            windows=6,
                            action="Тот же набор профилей размеров GF10 без переноса осей.",
                        ),
                    },
                }
            )
    return jobs


def write_fixture_site(target: Path, house_count: int = 12) -> None:
    target.mkdir(parents=True, exist_ok=True)
    for name in ("index.html", "style.css", "view.js"):
        src = GF10_DIR / name
        assert src.is_file(), f"Missing required file: {src}"
        shutil.copy2(src, target / name)

    svg_dir = target / "houses"
    svg_dir.mkdir(exist_ok=True)
    accents = {"base": "#536965", "edit": "#5f4b8b", "design": "#006655", "axes": "#1d5b79"}
    sizes = {"entry": (760, 420), "living": (760, 420), "sheet": (1600, 360)}
    svgs: dict[str, dict[str, str]] = {}
    for key in METHOD_KEYS:
        svgs[key] = {}
        for view_key in VIEW_KEYS:
            rel = f"houses/{key}-{view_key}.svg"
            content = make_svg(
                METHOD_LABELS[key], accents[key], VIEW_LABELS[view_key], sizes[view_key]
            )
            (target / rel).write_text(content, encoding="utf-8")
            svgs[key][view_key] = rel

    jobs = build_fixture_jobs(svgs, house_count=house_count)
    total = len(jobs)
    summary = [
        {
            "key": key,
            "label": METHOD_LABELS[key],
            "full": sum(1 for j in jobs if j["methods"][key]["full"]),
            "total": total,
            "consent": sum(
                1
                for j in jobs
                if j["methods"][key]["full"] and j["methods"][key]["outside"] > 0
            ),
        }
        for key in SUMMARY_KEYS
    ]
    payload = {"summary": summary, "jobs": jobs}
    (target / "gallery.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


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


def wait_pair_loaded(page: Page, timeout_ms: int = 15000) -> None:
    page.wait_for_function(
        """() => {
            const imgs = [
                document.getElementById('svg-left'),
                document.getElementById('svg-right'),
            ];
            return imgs.every(img => img && img.complete && img.naturalWidth > 0);
        }""",
        timeout=timeout_ms,
    )


def check_summary_and_defaults(page: Page, is_fixture: bool) -> None:
    assert page.locator("#summary tbody tr").count() == 3
    labels = [
        page.locator("#summary tbody tr").nth(i).locator(".row-button").inner_text().strip()
        for i in range(3)
    ]
    assert labels == ["Правки GF9.1", "Раскладки GF10", "Размеры на прежних осях"], labels
    assert page.locator("#method-left").input_value() == "edit"
    assert page.locator("#method-right").input_value() == "design"
    assert page.locator("#method-left option").count() == 4
    assert page.locator("#method-right option").count() == 4
    assert (
        page.locator("#view-switcher button[data-view='entry']").get_attribute("aria-pressed")
        == "true"
    )
    body = page.locator("body").inner_text().lower()
    assert "предел" in body
    assert "верхняя граница" in body
    assert "все допустимые варианты" in body
    assert "без переноса осей" in body
    assert "только gf10 справился" not in body
    assert "только gf9.1 справился" not in body
    if is_fixture:
        assert "108" in page.locator("#job-counter").inner_text()
        assert "12 домов" in body
        zip_link = page.locator("#download-zip")
        assert zip_link.is_visible()
        assert zip_link.get_attribute("href") == "GF10.zip"
    frame_box = page.locator("#panel-left .drawing-frame").bounding_box()
    assert frame_box is not None and frame_box["y"] < 520, frame_box


def check_layout(page: Page, mobile: bool) -> None:
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    left_box = page.locator("#panel-left").bounding_box()
    right_box = page.locator("#panel-right").bounding_box()
    assert left_box is not None and right_box is not None
    if mobile:
        assert page.locator(".table-wrap").evaluate("el => el.scrollWidth <= el.clientWidth")
        assert right_box["y"] >= left_box["y"] + left_box["height"] - 4, (left_box, right_box)
    else:
        assert right_box["x"] > left_box["x"] + left_box["width"] * 0.5, (left_box, right_box)


def check_filters_views_alignment(page: Page, is_fixture: bool) -> None:
    if not is_fixture:
        return
    expected = {
        "design_only": "731-h01/1",
        "edit_only": "731-h01/2",
        "both_full": "731-h01/3",
        "both_fail": "731-h01/4",
        "design_no_consent": "731-h01/1",
    }
    for key, job_id in expected.items():
        if key in ("design_only", "edit_only", "both_full", "both_fail"):
            page.select_option("#method-left", "axes")
            page.select_option("#method-right", "base")
        page.select_option("#filter-outcome", key)
        wait_pair_loaded(page)
        assert page.locator("#job-id").inner_text().strip() == job_id, key
        if key in ("design_only", "edit_only"):
            side = "справа" if key == "design_only" else "слева"
            assert page.locator("#job-verdict").inner_text() == f"Выполнено только {side}"
        if key in ("design_only", "edit_only", "both_full", "both_fail"):
            assert page.locator("#method-left").input_value() == "edit"
            assert page.locator("#method-right").input_value() == "design"

    # Asymmetric consent on 731-h01/3 must keep left & right drawing frames aligned
    page.select_option("#filter-outcome", "both_full")
    page.select_option("#method-left", "edit")
    page.select_option("#method-right", "design")
    wait_pair_loaded(page)
    assert page.locator("#consent-left").is_hidden()
    assert page.locator("#consent-right").is_visible()
    assert page.locator("#job-consent").is_visible()
    lf = page.locator("#panel-left .drawing-frame").bounding_box()
    rf = page.locator("#panel-right .drawing-frame").bounding_box()
    assert lf is not None and rf is not None
    assert abs(lf["y"] - rf["y"]) <= 1.0, (lf, rf)

    # View switcher updates both drawings, links, and lightbox
    page.locator("#view-switcher button[data-view='living']").click()
    wait_pair_loaded(page)
    assert page.locator("#svg-left").get_attribute("src") == "houses/edit-living.svg"
    assert page.locator("#svg-right").get_attribute("src") == "houses/design-living.svg"
    assert page.locator("#open-right").get_attribute("href") == "houses/design-living.svg"

    page.locator("#zoom-right").click()
    assert page.locator("#lightbox").is_visible()
    assert page.locator("#lightbox-img").get_attribute("src") == "houses/design-living.svg"
    page.locator("#lightbox-close").click()
    assert page.locator("#lightbox").is_hidden()

    page.select_option("#filter-outcome", "all")
    wait_pair_loaded(page)
    assert page.locator("#variant-select option").count() == 9


def check_deep_links(page: Page, base_url: str) -> None:
    target = f"{base_url}?bb_keep=1&left=edit&right=design&view=living#731-h01%2F1"
    page.goto(target, wait_until="domcontentloaded", timeout=30000)
    wait_pair_loaded(page)
    assert page.locator("#job-id").inner_text().strip() == "731-h01/1"
    assert page.locator("#method-left").input_value() == "edit"
    assert page.locator("#method-right").input_value() == "design"
    assert page.locator("#svg-right").get_attribute("src") == "houses/design-living.svg"
    assert "bb_keep=1" in page.url

    page.locator("#view-switcher button[data-view='sheet']").click()
    page.select_option("#method-left", "base")
    page.locator("#btn-next").click()
    wait_pair_loaded(page)
    assert "bb_keep=1" in page.url
    assert "left=base" in page.url
    assert "view=sheet" in page.url
    assert page.url.endswith("#731-h01%2F2")

    page.goto(f"{base_url}?keep=ok&left=bad&right=nope&view=wrong", wait_until="domcontentloaded")
    wait_pair_loaded(page)
    assert page.locator("#method-left").input_value() == "edit"
    assert page.locator("#method-right").input_value() == "design"
    assert (
        page.locator("#view-switcher button[data-view='entry']").get_attribute("aria-pressed")
        == "true"
    )
    assert "keep=ok" in page.url


def verify_url(url: str, *, is_fixture: bool, shot_dir: Path | None = None) -> None:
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
        wait_pair_loaded(page)
        check_summary_and_defaults(page, is_fixture=is_fixture)
        check_layout(page, mobile=False)
        if shot_dir:
            shot_dir.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(shot_dir / "desktop.png"), full_page=True)
        check_filters_views_alignment(page, is_fixture=is_fixture)
        if is_fixture:
            check_deep_links(page, url)

        mobile = browser.new_page(viewport={"width": 390, "height": 844})
        mobile.on("pageerror", lambda exc: errors.append(f"mobile pageerror: {exc}"))
        mobile.goto(url, wait_until="domcontentloaded", timeout=30000)
        wait_pair_loaded(mobile)
        check_layout(mobile, mobile=True)
        if shot_dir:
            mobile.screenshot(path=str(shot_dir / "mobile.png"), full_page=True)
        mobile.close()
        page.close()
        browser.close()
    assert not errors, errors
    print(f"GF10 browser OK: {url}")


def verify_portable_zip(site_dir: Path, tmp_dir: Path) -> None:
    repo_root = str(Path(__file__).resolve().parent.parent)
    if repo_root not in sys.path:
        sys.path.insert(0, repo_root)
    from tools.hybrid.gf10 import portable  # noqa: PLC0415

    (site_dir / "houses" / "unused.svg").write_text("<svg/>", encoding="utf-8")
    zip_path = tmp_dir / "GF10.zip"
    portable.build_zip(site_dir, zip_path)
    assert zip_path.is_file()

    with zipfile.ZipFile(zip_path) as zf:
        names = set(zf.namelist())
    required = {"index.html", "style.css", "view.js", "gallery-data.js"}
    assert required.issubset(names), names
    assert "gallery.json" not in names
    assert "GF10.zip" not in names
    assert "houses/unused.svg" not in names
    extra = names - required
    assert extra and all(n.startswith("houses/") and n.endswith(".svg") for n in extra), extra

    extract_dir = tmp_dir / "unzipped"
    with zipfile.ZipFile(zip_path) as zf:
        zf.extractall(extract_dir)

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
        page.goto((extract_dir / "index.html").as_uri(), wait_until="domcontentloaded")
        wait_pair_loaded(page)
        assert page.locator("#download-zip").count() == 0
        assert page.locator("#summary tbody tr").count() == 3
        assert "108" in page.locator("#job-counter").inner_text()
        page.locator("#view-switcher button[data-view='living']").click()
        wait_pair_loaded(page)
        assert page.locator("#svg-right").get_attribute("src") == "houses/design-living.svg"
        page.close()
        browser.close()
    assert not errors, errors
    print(f"GF10 portable ZIP file:// OK: {zip_path.name} ({len(names)} files)")


def main() -> int:
    if len(sys.argv) > 1:
        target_url = sys.argv[1]
        shots = Path(sys.argv[2]) if len(sys.argv) > 2 else None
        verify_url(target_url, is_fixture=False, shot_dir=shots)
        return 0
    with tempfile.TemporaryDirectory(prefix="gf10-gallery-test-") as tmp:
        tmp_path = Path(tmp)
        site_dir = tmp_path / "site"
        write_fixture_site(site_dir, house_count=12)
        server, url = serve_dir(site_dir)
        try:
            verify_url(url, is_fixture=True, shot_dir=None)
        finally:
            server.shutdown()
            server.server_close()
        verify_portable_zip(site_dir, tmp_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
