"""Playwright E2E check for the static GF9.1 interactive gallery.

Runs against temporary fixture data (120 houses x 10 variants = 1200 jobs)
served on an ephemeral loopback port, or against a real gallery URL passed as argv[1].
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

GF91_DIR = Path("tools/hybrid/gf91")
METHOD_KEYS = ("base", "fixed", "net", "top", "global", "old")
SUMMARY_KEYS = ("fixed", "net", "top", "global", "old")
METHOD_LABELS = {
    "base": "Исходный дом",
    "fixed": "Единый порядок",
    "net": "Сеть · набор",
    "top": "Сеть · топ-4",
    "global": "Сеть · без выбора стен",
    "old": "Порядок GF9",
}
VIEW_KEYS = ("entry", "living", "sheet")
VIEW_LABELS = {"entry": "Вход", "living": "Гостиная", "sheet": "Лист целиком"}
HOUSE_VARIANTS = (
    (5, "brick", False),
    (5, "plaster", False),
    (5, "wood", False),
    (10, "brick", False),
    (10, "plaster", False),
    (10, "wood", False),
    (10, "plaster", True),
    (15, "brick", False),
    (15, "plaster", False),
    (15, "wood", False),
)
MATERIAL_LABELS = {"brick": "кирпич", "plaster": "штукатурка", "wood": "дерево"}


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
    action: str,
    scores: tuple[float, float, float, float],
    light: tuple[float, float],
    meta: tuple[int, int],
    attempts: list[str],
) -> dict:
    s_val, a_val, finish, light_pct = scores
    lux, gain = light
    outside, windows = meta
    return {
        "svg": views["sheet"],
        "views": dict(views),
        "action": action,
        "s": s_val,
        "a": a_val,
        "finish": finish,
        "light": light_pct,
        "lux": lux,
        "gain": gain,
        "outside": outside,
        "windows": windows,
        "attempts": attempts,
    }


def make_scores(house_idx: int, var_idx: int) -> dict[str, tuple[float, int]]:
    """Return {method_key: (s, outside)} covering every filter case cleanly."""
    if house_idx == 1 and var_idx == 1:
        # net 100 no consent, fixed < 100, top < 100, global < 100
        return {
            "fixed": (82.0, 0),
            "net": (100.0, 0),
            "top": (88.0, 0),
            "global": (79.0, 1),
            "old": (74.0, 0),
        }
    if house_idx == 1 and var_idx == 2:
        # fixed 100, net < 100
        return {
            "fixed": (100.0, 1),
            "net": (76.0, 0),
            "top": (80.0, 0),
            "global": (72.0, 0),
            "old": (68.0, 0),
        }
    if house_idx == 1 and var_idx == 3:
        # both 100, net with consent
        return {
            "fixed": (100.0, 0),
            "net": (100.0, 2),
            "top": (100.0, 1),
            "global": (94.0, 1),
            "old": (84.0, 0),
        }
    if house_idx == 1 and var_idx == 4:
        # both < 100
        return {
            "fixed": (71.0, 0),
            "net": (83.0, 0),
            "top": (69.0, 0),
            "global": (65.0, 0),
            "old": (60.0, 0),
        }
    mod = (house_idx + var_idx) % 4
    return {
        "fixed": (100.0 if mod in (1, 2) else 80.0, 1 if mod == 2 else 0),
        "net": (100.0 if mod in (0, 2) else 78.0, 1 if (house_idx + var_idx) % 13 == 0 else 0),
        "top": (100.0 if mod == 2 else 82.0, 0),
        "global": (100.0 if mod == 2 else 76.0, 0),
        "old": (100.0 if mod == 2 else 70.0, 0),
    }


def build_fixture_jobs(svgs: dict[str, dict[str, str]], house_count: int = 120) -> list[dict]:
    jobs: list[dict] = []
    for house_idx in range(1, house_count + 1):
        house_id = f"73{(house_idx - 1) % 9 + 1}-h{house_idx:02d}"
        for var_idx, (goal, material, locked) in enumerate(HOUSE_VARIANTS, start=1):
            job_id = f"{house_id}/{var_idx}"
            scope = " (только гостиные)" if locked else ""
            req = (
                f"Увеличить свет на {goal}%, отделка — {MATERIAL_LABELS[material]}"
                f"{scope}. Дом {house_id}."
            )
            scores = make_scores(house_idx, var_idx)
            methods: dict[str, dict] = {
                "base": build_method(
                    svgs["base"], "Без правок.", (0, 100, 100, 0), (310, 0), (0, 6), []
                )
            }
            for key in SUMMARY_KEYS:
                s_val, out = scores[key]
                light_pct = 100.0 if s_val == 100 else round(s_val * 0.85, 1)
                finish_pct = 100.0 if s_val >= 80 else 90.0
                methods[key] = build_method(
                    svgs[key],
                    f"{METHOD_LABELS[key]} · набор из 4 взаимодополняющих правок.",
                    (s_val, 88.0 if key == "net" else 82.0, finish_pct, light_pct),
                    (310 + goal * 3, round(goal * (1.05 if s_val == 100 else 0.7), 1)),
                    (out, 4 if key != "global" else 6),
                    [
                        "Попытка 1: отказ — узкий простенок.",
                        "Попытка 2: выполнено." if s_val == 100 else "Попытка 2: не хватает света.",
                    ],
                )
            jobs.append(
                {
                    "id": job_id,
                    "house": house_id,
                    "goal": goal,
                    "material": material,
                    "locked": locked,
                    "request": req,
                    "methods": methods,
                }
            )
    return jobs


def write_fixture_site(target: Path, house_count: int = 120) -> None:
    target.mkdir(parents=True, exist_ok=True)
    for name in ("index.html", "style.css", "view.js"):
        src = GF91_DIR / name
        assert src.is_file(), f"Missing required file: {src}"
        shutil.copy2(src, target / name)

    svg_dir = target / "houses"
    svg_dir.mkdir(exist_ok=True)
    accents = {
        "base": "#536965",
        "fixed": "#5f4b8b",
        "net": "#006655",
        "top": "#1d5b79",
        "global": "#8b5e34",
        "old": "#6d7477",
    }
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
            "full": sum(1 for j in jobs if j["methods"][key]["s"] == 100),
            "consent": sum(
                1
                for j in jobs
                if j["methods"][key]["s"] == 100 and j["methods"][key]["outside"] > 0
            ),
            "total": total,
            "first": total // 3,
            "s": round(sum(j["methods"][key]["s"] for j in jobs) / total, 1),
            "a": round(sum(j["methods"][key]["a"] for j in jobs) / total, 1),
            "calls": total * 2,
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
    assert page.locator("#summary tbody tr").count() == 5
    labels = [
        page.locator("#summary tbody tr").nth(i).locator(".row-button").inner_text().strip()
        for i in range(5)
    ]
    assert labels == [METHOD_LABELS[k] for k in SUMMARY_KEYS], labels
    assert page.locator("#method-left").input_value() == "fixed"
    assert page.locator("#method-right").input_value() == "net"
    assert (
        page.locator("#view-switcher button[data-view='entry']").get_attribute("aria-pressed")
        == "true"
    )
    body = page.locator("body").inner_text().lower()
    assert "96 учебн" in body
    assert "s === 100" not in body
    assert "повторение успехов" in body
    assert "по вероятности" in body
    assert "связанные окна" in body
    assert "наибольшим остеклением гостиных" in body
    assert "120 домов" in body if is_fixture else "домов" in body
    if is_fixture:
        assert "1200" in page.locator("#job-counter").inner_text()
        zip_link = page.locator("#download-zip")
        assert zip_link.is_visible()
        assert zip_link.get_attribute("href") == "GF91.zip"
    # Drawings sit compactly near the top on desktop
    frame_box = page.locator("#panel-left .drawing-frame").bounding_box()
    assert frame_box is not None and frame_box["y"] < 520, frame_box


def check_layout(page: Page, mobile: bool) -> None:
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    left_box = page.locator("#panel-left").bounding_box()
    right_box = page.locator("#panel-right").bounding_box()
    assert left_box is not None and right_box is not None
    if mobile:
        assert right_box["y"] >= left_box["y"] + left_box["height"] - 4, (left_box, right_box)
    else:
        assert right_box["x"] > left_box["x"] + left_box["width"] * 0.5, (left_box, right_box)


def check_filters_and_views(page: Page, is_fixture: bool) -> None:
    if not is_fixture:
        return
    expected_first = {
        "net_over_fixed": ("731-h01/1", "fixed", "net"),
        "fixed_over_net": ("731-h01/2", "fixed", "net"),
        "both_full": ("731-h01/3", "fixed", "net"),
        "both_fail": ("731-h01/4", "fixed", "net"),
        "net_no_consent": ("731-h01/1", "fixed", "net"),
        "net_consent": ("731-h01/3", "fixed", "net"),
        "net_over_top": ("731-h01/1", "top", "net"),
        "net_over_global": ("731-h01/1", "global", "net"),
    }
    for key, (job_id, left_k, right_k) in expected_first.items():
        page.select_option("#filter-outcome", key)
        wait_pair_loaded(page)
        assert page.locator("#job-id").inner_text().strip() == job_id, key
        if key in ("net_over_fixed", "fixed_over_net", "net_over_top", "net_over_global"):
            assert page.locator("#method-left").input_value() == left_k
            assert page.locator("#method-right").input_value() == right_k

    # View switch updates both images, links, and lightbox
    page.locator("#view-switcher button[data-view='living']").click()
    wait_pair_loaded(page)
    assert page.locator("#svg-left").get_attribute("src") == "houses/global-living.svg"
    assert page.locator("#svg-right").get_attribute("src") == "houses/net-living.svg"
    assert page.locator("#open-right").get_attribute("href") == "houses/net-living.svg"

    page.locator("#zoom-right").click()
    assert page.locator("#lightbox").is_visible()
    assert page.locator("#lightbox-img").get_attribute("src") == "houses/net-living.svg"
    page.locator("#lightbox-close").click()
    assert page.locator("#lightbox").is_hidden()

    # Asymmetric consent (only right panel warns) must NOT shift drawings vertically on desktop
    page.select_option("#filter-outcome", "both_full")
    page.select_option("#method-left", "fixed")
    page.select_option("#method-right", "net")
    wait_pair_loaded(page)
    assert page.locator("#job-id").inner_text().strip() == "731-h01/3"
    assert page.locator("#consent-left").is_hidden()
    assert page.locator("#consent-right").is_visible()
    assert page.locator("#job-consent").is_visible()
    lf = page.locator("#panel-left .drawing-frame").bounding_box()
    rf = page.locator("#panel-right .drawing-frame").bounding_box()
    assert lf is not None and rf is not None
    assert abs(lf["y"] - rf["y"]) <= 1.0, (lf, rf)

    # Reset filter and verify variant selector (10 options)
    page.select_option("#filter-outcome", "all")
    wait_pair_loaded(page)
    assert page.locator("#variant-select option").count() == 10


def check_deep_links(page: Page, base_url: str) -> None:
    target = f"{base_url}?bb_keep=1&left=fixed&right=net&view=living#731-h01%2F2"
    page.goto(target, wait_until="domcontentloaded", timeout=30000)
    wait_pair_loaded(page)
    assert page.locator("#job-id").inner_text().strip() == "731-h01/2"
    assert page.locator("#method-left").input_value() == "fixed"
    assert page.locator("#method-right").input_value() == "net"
    assert page.locator("#svg-left").get_attribute("src") == "houses/fixed-living.svg"
    assert "bb_keep=1" in page.url

    page.locator("#view-switcher button[data-view='sheet']").click()
    page.select_option("#method-left", "top")
    page.locator("#btn-next").click()
    wait_pair_loaded(page)
    assert "bb_keep=1" in page.url
    assert "left=top" in page.url
    assert "view=sheet" in page.url
    assert page.url.endswith("#731-h01%2F3")

    page.goto(f"{base_url}?keep=ok&left=bad&right=nope&view=wrong", wait_until="domcontentloaded")
    wait_pair_loaded(page)
    assert page.locator("#method-left").input_value() == "fixed"
    assert page.locator("#method-right").input_value() == "net"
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
        check_filters_and_views(page, is_fixture=is_fixture)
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
    print(f"GF9.1 browser OK: {url}")


def verify_portable_zip(site_dir: Path, tmp_dir: Path) -> None:
    repo_root = str(Path(__file__).resolve().parent.parent)
    if repo_root not in sys.path:
        sys.path.insert(0, repo_root)
    from tools.hybrid.gf91 import portable  # noqa: PLC0415

    # Plant an unreferenced file to verify ZIP includes only referenced assets
    (site_dir / "houses" / "unused.svg").write_text("<svg/>", encoding="utf-8")
    zip_path = tmp_dir / "GF91.zip"
    portable.build_zip(site_dir, zip_path)
    assert zip_path.is_file()

    with zipfile.ZipFile(zip_path) as zf:
        names = set(zf.namelist())
    required = {"index.html", "style.css", "view.js", "gallery-data.js"}
    assert required.issubset(names), names
    assert "gallery.json" not in names
    assert "GF91.zip" not in names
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
        assert page.locator("#summary tbody tr").count() == 5
        assert "1200" in page.locator("#job-counter").inner_text()
        page.locator("#view-switcher button[data-view='living']").click()
        wait_pair_loaded(page)
        assert page.locator("#svg-right").get_attribute("src") == "houses/net-living.svg"
        page.select_option("#filter-outcome", "net_over_fixed")
        wait_pair_loaded(page)
        assert page.locator("#job-id").inner_text().strip() == "731-h01/1"
        page.close()
        browser.close()
    assert not errors, errors
    print(f"GF9.1 portable ZIP file:// OK: {zip_path.name} ({len(names)} files)")


def main() -> int:
    if len(sys.argv) > 1:
        target_url = sys.argv[1]
        shots = Path(sys.argv[2]) if len(sys.argv) > 2 else None
        verify_url(target_url, is_fixture=False, shot_dir=shots)
        return 0
    with tempfile.TemporaryDirectory(prefix="gf91-gallery-test-") as tmp:
        tmp_path = Path(tmp)
        site_dir = tmp_path / "site"
        write_fixture_site(site_dir, house_count=120)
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
