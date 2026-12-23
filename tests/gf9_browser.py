"""Playwright E2E check for the static GF9 interactive gallery.

Runs against temporary fixture data (100 houses x 10 variants = 1000 jobs)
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
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

GF9_DIR = Path("tools/hybrid/gf9")
METHOD_KEYS = ("base", "rule", "net", "hybrid", "fixed")
METHOD_LABELS = {
    "base": "Исходный дом",
    "rule": "Правило",
    "net": "Нейросеть",
    "hybrid": "Гибрид",
    "fixed": "Единый порядок",
}
VIEW_KEYS = ("entry", "living", "sheet")
VIEW_LABELS = {
    "entry": "Вход",
    "living": "Гостиная",
    "sheet": "Лист целиком",
}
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
MATERIAL_LABELS = {
    "brick": "кирпич",
    "plaster": "штукатурка",
    "wood": "дерево",
}


def make_svg(title: str, accent: str, detail: str, view_size: tuple[int, int]) -> str:
    width, height = view_size
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}">'
        f'<rect width="{width}" height="{height}" fill="#fafbf8"/>'
        f'<rect x="28" y="32" width="{width - 56}" height="{height - 88}" fill="#eef2ed" '
        f'stroke="{accent}" stroke-width="3"/>'
        f'<rect x="90" y="90" width="120" height="140" fill="#d9e8e4" '
        f'stroke="{accent}" stroke-width="2"/>'
        f'<text x="36" y="{height - 24}" font-family="sans-serif" font-size="22" '
        f'fill="#193334">{title} · {detail}</text>'
        "</svg>"
    )


def build_method(
    views: dict[str, str],
    action: str,
    scores: tuple[float, float, float],
    light: tuple[float, float],
    outside: int,
    attempts: list[str],
) -> dict:
    s_val, a_val, finish = scores
    lux, gain = light
    return {
        "svg": views["sheet"],
        "views": dict(views),
        "action": action,
        "s": s_val,
        "a": a_val,
        "finish": finish,
        "lux": lux,
        "gain": gain,
        "outside": outside,
        "attempts": attempts,
    }


def make_variant_request(goal: int, material: str, locked: bool, house_id: str) -> str:
    scope = " (только гостиные)" if locked else ""
    return (
        f"Увеличить свет на {goal}%, отделка — {MATERIAL_LABELS[material]}"
        f"{scope}. Дом {house_id}."
    )


def build_fixture_jobs(svgs: dict[str, dict[str, str]], house_count: int = 100) -> list[dict]:
    jobs: list[dict] = []
    for house_idx in range(1, house_count + 1):
        house_id = f"70{(house_idx - 1) % 9 + 1}-h{house_idx:03d}"
        for var_idx, (goal, material, locked) in enumerate(HOUSE_VARIANTS, start=1):
            job_id = f"{house_id}/{var_idx}"
            if house_idx == 1 and var_idx == 1:
                rule_s, net_s, hybrid_s, fixed_s = 62.5, 100.0, 100.0, 82.0
                rule_out, hybrid_out, fixed_out = 0, 0, 0
            elif house_idx == 1 and var_idx == 7:
                rule_s, net_s, hybrid_s, fixed_s = 88.0, 54.0, 92.0, 100.0
                rule_out, hybrid_out, fixed_out = 2, 1, 1
            elif house_idx == 2 and var_idx == 1:
                rule_s, net_s, hybrid_s, fixed_s = 100.0, 100.0, 100.0, 100.0
                rule_out, hybrid_out, fixed_out = 0, 0, 0
            else:
                mod = (house_idx + var_idx) % 3
                rule_s = 70.0 if mod == 0 else (90.0 if mod == 1 else 100.0)
                net_s = 100.0 if mod == 0 else (60.0 if mod == 1 else 100.0)
                hybrid_s = max(rule_s, net_s)
                fixed_s = 100.0 if mod != 0 else 85.0
                rule_out = 1 if (house_idx + var_idx) % 19 == 0 else 0
                hybrid_out = 1 if (house_idx + var_idx) % 23 == 0 else 0
                fixed_out = 1 if (house_idx + var_idx) % 11 == 0 else 0

            jobs.append(
                {
                    "id": job_id,
                    "house": house_id,
                    "goal": goal,
                    "material": material,
                    "locked": locked,
                    "request": make_variant_request(goal, material, locked, house_id),
                    "methods": {
                        "base": build_method(
                            svgs["base"], "Без правок.", (0, 100, 100), (320, 0), 0, []
                        ),
                        "rule": build_method(
                            svgs["rule"],
                            "Расширены окна по правилу.",
                            (rule_s, 80.0, 95.0),
                            (320 + goal * 2, goal * 0.7),
                            rule_out,
                            ["Попытка 1: отказ — узкий простенок.", "Попытка 2: принята."],
                        ),
                        "net": build_method(
                            svgs["net"],
                            "Сдвинут ряд окон и уточнена высота.",
                            (net_s, 88.5, 100.0),
                            (320 + goal * 3, goal * 1.0),
                            0,
                            ["Попытка 1: выполнено полностью."],
                        ),
                        "hybrid": build_method(
                            svgs["hybrid"],
                            "Гибридная правка с проверкой отделки.",
                            (hybrid_s, 93.2, 100.0),
                            (320 + goal * 3.1, goal * 1.03),
                            hybrid_out,
                            ["Попытка 1: гибридная доводка."],
                        ),
                        "fixed": build_method(
                            svgs["fixed"],
                            "Четыре одинаковые правки в порядке, подобранном по 96 учебным домам.",
                            (fixed_s, 84.0, 100.0),
                            (320 + goal * 3.2, goal * 1.05),
                            fixed_out,
                            ["Попытка 1: фиксированный порядок правок."],
                        ),
                    },
                }
            )
    return jobs


def write_fixture_site(target: Path, house_count: int = 100) -> None:
    target.mkdir(parents=True, exist_ok=True)
    for name in ("index.html", "style.css", "view.js"):
        src = GF9_DIR / name
        assert src.is_file(), f"Missing required file: {src}"
        shutil.copy2(src, target / name)

    svg_dir = target / "svgs"
    svg_dir.mkdir(exist_ok=True)
    palette = {
        "base": ("Исходный дом", "#536965"),
        "rule": ("Правило", "#8b5e34"),
        "net": ("Нейросеть", "#006655"),
        "hybrid": ("Гибрид", "#1d5b79"),
        "fixed": ("Единый порядок", "#5f4b8b"),
    }
    sizes = {
        "entry": (760, 420),
        "living": (760, 420),
        "sheet": (1600, 360),
    }
    svgs: dict[str, dict[str, str]] = {}
    for key, (title, accent) in palette.items():
        svgs[key] = {}
        for view_key in VIEW_KEYS:
            rel = f"svgs/{key}-{view_key}.svg"
            content = make_svg(title, accent, VIEW_LABELS[view_key], sizes[view_key])
            (target / rel).write_text(content, encoding="utf-8")
            svgs[key][view_key] = rel

    jobs = build_fixture_jobs(svgs, house_count=house_count)
    total_jobs = len(jobs)
    payload = {
        "summary": [
            {
                "key": "rule",
                "label": "Правило",
                "full": 334,
                "consent": 28,
                "total": total_jobs,
                "first": 210,
                "s": 86.7,
                "a": 80.1,
                "calls": 2450,
            },
            {
                "key": "net",
                "label": "Нейросеть",
                "full": 667,
                "consent": 0,
                "total": total_jobs,
                "first": 512,
                "s": 86.7,
                "a": 88.5,
                "calls": 1820,
            },
            {
                "key": "hybrid",
                "label": "Гибрид",
                "full": 740,
                "consent": 31,
                "total": total_jobs,
                "first": 580,
                "s": 94.2,
                "a": 93.2,
                "calls": 1950,
            },
            {
                "key": "fixed",
                "label": "Единый порядок",
                "full": 790,
                "consent": 62,
                "total": total_jobs,
                "first": 430,
                "s": 95.1,
                "a": 84.0,
                "calls": 2610,
            },
        ],
        "jobs": jobs,
    }
    (target / "gallery.json").write_text(
        json.dumps(payload, ensure_ascii=False),
        encoding="utf-8",
    )


def serve_dir(directory: Path) -> tuple[http.server.ThreadingHTTPServer, str]:
    handler = functools.partial(QuietHandler, directory=str(directory))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    host, port = server.server_address
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://{host}:{port}/"


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return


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


def check_summary_and_copy(page: Page, is_fixture: bool) -> None:
    assert page.locator("#summary tbody tr").count() == 4
    labels = [
        page.locator("#summary tbody tr").nth(i).locator("td .row-button").inner_text().strip()
        for i in range(4)
    ]
    assert labels == ["Правило", "Нейросеть", "Гибрид", "Единый порядок"], labels
    assert "доп. проверка" in (
        page.locator("#summary tbody tr[data-key='fixed']").inner_text().lower()
    )

    headers = [
        page.locator("#summary thead th").nth(i).inner_text().strip()
        for i in range(page.locator("#summary thead th").count())
    ]
    assert any("соглас" in h.lower() for h in headers), headers

    for sel in ("#method-left", "#method-right"):
        opts = [
            page.locator(f"{sel} option").nth(i).inner_text().strip()
            for i in range(page.locator(f"{sel} option").count())
        ]
        assert opts == [METHOD_LABELS[k] for k in METHOD_KEYS], opts

    body_text = page.locator("body").inner_text().lower()
    assert "синтетич" in body_text
    assert "100 домов" in body_text
    assert "1000 запросов" in body_text
    assert "свет и отделк" in body_text
    assert "96 учебн" in body_text
    assert "четыре правки" in body_text
    subtitle_text = page.locator(".subtitle").inner_text()
    assert ":" not in subtitle_text
    assert "единого порядка" in subtitle_text.lower()

    if is_fixture:
        assert "1000" in page.locator("#job-counter").inner_text()
        fixed_row = page.locator("#summary tbody tr[data-key='fixed']")
        assert "62" in fixed_row.inner_text()


def check_view_switcher(page: Page, is_fixture: bool) -> None:
    switcher = page.locator("#view-switcher")
    assert switcher.is_visible()
    assert switcher.locator("button[data-view='entry']").get_attribute("aria-pressed") == "true"

    if is_fixture:
        assert page.locator("#svg-left").get_attribute("src") == "svgs/base-entry.svg"
        assert page.locator("#svg-right").get_attribute("src") == "svgs/net-entry.svg"
        assert page.locator("#open-left").get_attribute("href") == "svgs/base-entry.svg"
        assert page.locator("#open-right").get_attribute("href") == "svgs/net-entry.svg"

    for view_key in ("living", "sheet", "entry"):
        switcher.locator(f"button[data-view='{view_key}']").click()
        wait_pair_loaded(page)
        assert (
            switcher.locator(f"button[data-view='{view_key}']").get_attribute("aria-pressed")
            == "true"
        )
        if is_fixture:
            assert page.locator("#svg-left").get_attribute("src") == f"svgs/base-{view_key}.svg"
            assert page.locator("#svg-right").get_attribute("src") == f"svgs/net-{view_key}.svg"
            assert page.locator("#open-left").get_attribute("href") == f"svgs/base-{view_key}.svg"
            assert page.locator("#open-right").get_attribute("href") == f"svgs/net-{view_key}.svg"

    # Lightbox reflects active view
    switcher.locator("button[data-view='sheet']").click()
    wait_pair_loaded(page)
    page.locator("#zoom-right").click()
    assert page.locator("#lightbox").is_visible()
    if is_fixture:
        assert page.locator("#lightbox-img").get_attribute("src") == "svgs/net-sheet.svg"
        assert page.locator("#lightbox-open").get_attribute("href") == "svgs/net-sheet.svg"
    page.locator("#lightbox-close").click()
    assert page.locator("#lightbox").is_hidden()

    switcher.locator("button[data-view='entry']").click()
    wait_pair_loaded(page)


def check_layout(page: Page, mobile: bool) -> None:
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    left_box = page.locator("#panel-left").bounding_box()
    right_box = page.locator("#panel-right").bounding_box()
    assert left_box is not None and right_box is not None
    if mobile:
        assert right_box["y"] >= left_box["y"] + left_box["height"] - 4, (left_box, right_box)
    else:
        assert right_box["x"] > left_box["x"] + left_box["width"] * 0.5, (left_box, right_box)
        # A consent warning on just one side should not displace the drawing.
        tops = page.locator(".drawing-frame").evaluate_all(
            "(frames) => frames.map(f => f.getBoundingClientRect().top)"
        )
        assert len(tops) == 2 and abs(tops[0] - tops[1]) <= 1, tops


def check_interactions(page: Page, is_fixture: bool) -> None:
    initial_id = page.locator("#job-id").inner_text().strip()
    page.locator("#btn-next").click()
    wait_pair_loaded(page)
    assert page.locator("#job-id").inner_text().strip() != initial_id

    page.locator("#btn-prev").click()
    wait_pair_loaded(page)
    assert page.locator("#job-id").inner_text().strip() == initial_id

    if not is_fixture:
        return

    # Single variant selector with 10 combinations for the active house
    variant_sel = page.locator("#variant-select")
    assert variant_sel.locator("option").count() == 10
    variant_labels = [
        variant_sel.locator("option").nth(i).inner_text().strip()
        for i in range(10)
    ]
    assert "+5% · кирпич" in variant_labels
    assert "+10% · штукатурка · только гостиные" in variant_labels
    assert "+15% · дерево" in variant_labels

    # Select wood variant directly
    wood_val = variant_sel.locator("option", has_text="+10% · дерево").get_attribute("value")
    assert wood_val is not None
    variant_sel.select_option(wood_val)
    wait_pair_loaded(page)
    assert "дерево" in page.locator("#job-request").inner_text().lower()

    # Select locked plaster 10% variant -> shows consent warning for rule
    locked_val = variant_sel.locator(
        "option", has_text="+10% · штукатурка · только гостиные"
    ).get_attribute("value")
    assert locked_val is not None
    variant_sel.select_option(locked_val)
    wait_pair_loaded(page)
    assert page.locator("#job-id").inner_text().strip() == "701-h001/7"
    page.select_option("#method-right", "rule")
    wait_pair_loaded(page)
    consent_text = page.locator("#panel-right .consent-warning").inner_text()
    assert "согласи" in consent_text.lower()
    assert ":" not in consent_text
    assert "2" in consent_text
    assert page.locator("#job-consent-badge").is_visible()

    # Hidden method with outside > 0 must NOT trigger #job-consent-badge
    page.select_option("#method-left", "base")
    page.select_option("#method-right", "net")
    wait_pair_loaded(page)
    assert page.locator("#job-consent-badge").is_hidden()

    # Filter labels explicitly state comparison scope
    filter_texts = [
        page.locator("#filter-outcome option").nth(i).inner_text()
        for i in range(page.locator("#filter-outcome option").count())
    ]
    assert any("победы сети над правилом" in t.lower() for t in filter_texts)
    assert any("поражения сети правилу" in t.lower() for t in filter_texts)
    assert any("ничьи сети с правилом" in t.lower() for t in filter_texts)
    assert any("любой метод" in t.lower() for t in filter_texts)

    # Filter by loss / draw / win (network vs rule)
    page.select_option("#method-left", "rule")
    page.select_option("#method-right", "net")
    page.select_option("#filter-outcome", "loss")
    wait_pair_loaded(page)
    assert page.locator("#job-id").inner_text().strip() == "701-h001/3"
    assert "лидер по s — правило" in page.locator("#job-verdict").inner_text().lower()

    page.select_option("#filter-outcome", "draw")
    wait_pair_loaded(page)
    assert page.locator("#job-id").inner_text().strip() == "701-h001/4"
    assert "ничья по s" in page.locator("#job-verdict").inner_text().lower()

    page.select_option("#filter-outcome", "win")
    wait_pair_loaded(page)
    assert page.locator("#job-id").inner_text().strip() == "701-h001/1"
    assert page.locator("#panel-right .consent-warning").is_hidden()

    # Full wins between network and fixed control auto-select fixed (left) vs net (right)
    page.select_option("#filter-outcome", "net_full_over_fixed")
    wait_pair_loaded(page)
    assert page.locator("#job-id").inner_text().strip() == "701-h001/1"
    assert page.locator("#method-left").input_value() == "fixed"
    assert page.locator("#method-right").input_value() == "net"
    assert "лидер по s — нейросеть" in page.locator("#job-verdict").inner_text().lower()

    page.select_option("#filter-outcome", "fixed_full_over_net")
    wait_pair_loaded(page)
    assert page.locator("#job-id").inner_text().strip() == "701-h001/3"
    assert page.locator("#method-left").input_value() == "fixed"
    assert page.locator("#method-right").input_value() == "net"
    assert "лидер по s — единый порядок" in page.locator("#job-verdict").inner_text().lower()

    # Reset filter and switch house + method
    page.select_option("#filter-outcome", "all")
    wait_pair_loaded(page)
    page.select_option("#house-select", "702-h002")
    wait_pair_loaded(page)
    assert page.locator("#job-id").inner_text().strip().startswith("702-h002/")

    page.select_option("#method-left", "fixed")
    page.select_option("#method-right", "hybrid")
    wait_pair_loaded(page)
    assert page.locator("#open-left").get_attribute("href") == "svgs/fixed-entry.svg"
    assert page.locator("#open-right").get_attribute("href") == "svgs/hybrid-entry.svg"


def check_deep_links(page: Page, base_url: str) -> None:
    target = f"{base_url}?bb_keep=1&left=fixed&right=net&view=living#701-h001%2F7"
    page.goto(target, wait_until="domcontentloaded", timeout=30000)
    wait_pair_loaded(page)

    assert page.locator("#job-id").inner_text().strip() == "701-h001/7"
    assert page.locator("#method-left").input_value() == "fixed"
    assert page.locator("#method-right").input_value() == "net"
    assert (
        page.locator("#view-switcher button[data-view='living']").get_attribute("aria-pressed")
        == "true"
    )
    assert page.locator("#svg-left").get_attribute("src") == "svgs/fixed-living.svg"
    assert page.locator("#svg-right").get_attribute("src") == "svgs/net-living.svg"
    assert "bb_keep=1" in page.url

    # Changing view, methods, and job updates query + hash while keeping unknown params
    page.locator("#view-switcher button[data-view='sheet']").click()
    page.select_option("#method-left", "rule")
    page.select_option("#method-right", "hybrid")
    page.locator("#btn-next").click()
    wait_pair_loaded(page)
    updated_url = page.url
    assert "bb_keep=1" in updated_url
    assert "left=rule" in updated_url
    assert "right=hybrid" in updated_url
    assert "view=sheet" in updated_url
    assert updated_url.endswith("#701-h001%2F8")

    # Invalid values fall back to defaults and keep unknown params
    invalid = f"{base_url}?keep=ok&left=bad&right=nope&view=wrong"
    page.goto(invalid, wait_until="domcontentloaded", timeout=30000)
    wait_pair_loaded(page)
    assert page.locator("#method-left").input_value() == "base"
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
        page = browser.new_page(viewport={"width": 1440, "height": 980})
        page.on("pageerror", lambda exc: errors.append(f"pageerror: {exc}"))
        page.on(
            "console",
            lambda msg: errors.append(f"console.error: {msg.text}")
            if msg.type == "error"
            else None,
        )
        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        wait_pair_loaded(page)

        check_summary_and_copy(page, is_fixture=is_fixture)
        check_view_switcher(page, is_fixture=is_fixture)
        check_layout(page, mobile=False)
        if shot_dir:
            shot_dir.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(shot_dir / "desktop.png"), full_page=True)

        check_interactions(page, is_fixture=is_fixture)
        if is_fixture:
            check_deep_links(page, url)

        mobile = browser.new_page(viewport={"width": 390, "height": 844})
        mobile.on("pageerror", lambda exc: errors.append(f"mobile pageerror: {exc}"))
        mobile.on(
            "console",
            lambda msg: errors.append(f"mobile console.error: {msg.text}")
            if msg.type == "error"
            else None,
        )
        mobile.goto(url, wait_until="domcontentloaded", timeout=30000)
        wait_pair_loaded(mobile)
        check_layout(mobile, mobile=True)
        if shot_dir:
            mobile.screenshot(path=str(shot_dir / "mobile.png"), full_page=True)
        mobile.close()

        page.close()
        browser.close()

    assert not errors, errors
    print(f"GF9 browser OK: {url}")


def main() -> int:
    if len(sys.argv) > 1:
        target_url = sys.argv[1]
        shots = Path(sys.argv[2]) if len(sys.argv) > 2 else None
        verify_url(target_url, is_fixture=False, shot_dir=shots)
        return 0

    with tempfile.TemporaryDirectory(prefix="gf9-gallery-test-") as tmp:
        tmp_path = Path(tmp)
        site_dir = tmp_path / "site"
        write_fixture_site(site_dir, house_count=100)
        server, url = serve_dir(site_dir)
        try:
            verify_url(url, is_fixture=True, shot_dir=None)
        finally:
            server.shutdown()
            server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
