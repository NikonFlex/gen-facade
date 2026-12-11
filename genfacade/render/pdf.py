"""Векторный PDF листа через системный headless Chrome (gf#535).

SVG листа — уже готовый вектор; Chrome печатает его в PDF без растеризации, с кириллицей и
размерами страницы из `width`/`height` корня (у листа АР — A3 альбомный 420 × 297 мм). Если
Chrome не найден или упал, модуль бросает `Refused` с кодом отказа: смотрелка переводит его в
ответ человеку, а не в 500.
"""

import shutil
import subprocess
import tempfile
from pathlib import Path
from xml.etree import ElementTree

from genfacade.schema import Refusal, Refused

# Где искать Chrome: сначала системные бинарники, затем chromium от Playwright.
BROWSERS = ("/usr/bin/google-chrome", "google-chrome", "chromium", "chromium-browser")
PLAYWRIGHT_ROOTS = (Path.home() / ".cache" / "ms-playwright",
                    Path("/root/.cache/ms-playwright"))
PLAYWRIGHT_PATTERNS = ("chromium-*/chrome-linux/chrome",
                       "chromium_headless_shell-*/chrome-linux/headless_shell")
DEFAULT_PAGE = (420.0, 297.0)  # A3 альбомный: лист АР, если в SVG нет width/height
TIMEOUT_S = 90
HTML = """<!doctype html><html><head><meta charset="utf-8"><style>
@page {{ size: {w}mm {h}mm; margin: 0; }}
html, body {{ margin: 0; padding: 0; }}
svg {{ display: block; width: {w}mm; height: {h}mm; }}
</style></head><body>{svg}</body></html>"""


def browser_path() -> str | None:
    """Системный Chrome или chromium от Playwright; None — печатать нечем."""
    for name in BROWSERS:
        if (found := shutil.which(name)) is not None:
            return found
    for root in PLAYWRIGHT_ROOTS:
        for pattern in PLAYWRIGHT_PATTERNS:
            if (matches := sorted(root.glob(pattern), reverse=True)):
                return str(matches[0])
    return None


def svg_to_pdf(svg_text: str) -> bytes:
    """Напечатать SVG в векторный PDF листом из его width/height; отказ — кодом из Refusal."""
    program = browser_path()
    if program is None:
        raise Refused(Refusal.NO_PDF_BROWSER,
                      "поставьте google-chrome или chromium: PDF печатает браузер")
    with tempfile.TemporaryDirectory(prefix="genfacade-pdf-") as folder:
        page = Path(folder)
        html = page / "sheet.html"
        html.write_text(_html(svg_text), encoding="utf-8")
        out = page / "sheet.pdf"
        _print(program, html, out)
        return _read(out)


def _html(svg_text: str) -> str:
    """HTML размером ровно со страницу: поля нулевые, SVG на весь лист."""
    width, height = _page_size(svg_text)
    return HTML.format(w=f"{width:g}", h=f"{height:g}", svg=svg_text)


def _page_size(svg_text: str) -> tuple[float, float]:
    """Размер страницы из width/height корня SVG в мм; нет их — A3 альбомный."""
    root = ElementTree.fromstring(svg_text)  # noqa: S314 — SVG собран тем же render/
    width = _mm(root.get("width"))
    height = _mm(root.get("height"))
    return (width, height) if width and height else DEFAULT_PAGE


def _mm(value: str | None) -> float:
    """«420mm» → 420; единиц нет или не миллиметры — 0 (размер не задан)."""
    if not value or not value.endswith("mm"):
        return 0.0
    try:
        return float(value.removesuffix("mm"))
    except ValueError:
        return 0.0


def _print(program: str, html: Path, out: Path) -> None:
    """Запустить headless Chrome и напечатать HTML в PDF; любая неудача — отказ PDF_FAILED."""
    command = [program, "--headless=new", "--disable-gpu", "--no-sandbox",
               "--disable-dev-shm-usage", "--hide-scrollbars", "--no-pdf-header-footer",
               f"--print-to-pdf={out}", html.as_uri()]
    try:
        done = subprocess.run(  # noqa: S603 — путь из списка браузеров
            command, capture_output=True, text=True, timeout=TIMEOUT_S, check=False)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Refused(Refusal.PDF_FAILED, f"Chrome не ответил: {e}") from e
    if done.returncode != 0:
        raise Refused(Refusal.PDF_FAILED,
                      f"Chrome вернул {done.returncode}: {done.stderr[-300:]}")


def _read(out: Path) -> bytes:
    """Байты PDF; пустой или не PDF файл — отказ, а не битая загрузка."""
    if not out.is_file():
        raise Refused(Refusal.PDF_FAILED, "Chrome не записал PDF")
    data = out.read_bytes()
    if not data.startswith(b"%PDF-"):
        raise Refused(Refusal.PDF_FAILED, "Chrome записал не PDF")
    return data
