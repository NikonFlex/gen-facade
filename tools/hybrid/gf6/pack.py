"""Упаковщик автономной демонстрации GF6 в show.zip (только stdlib)."""

import argparse
import zipfile
from pathlib import Path

DEFAULT_SITE = Path("outputs/gf6/web")
DEFAULT_OUT = DEFAULT_SITE / "show.zip"
REQUIRED_FILES = (
    "index.html",
    "styles.css",
    "data.json",
    "app.mjs",
    "schema.mjs",
    "state.mjs",
    "trajectory.mjs",
    "viewport.mjs",
    "windiff.mjs",
    "studio/index.html",
)
OPTIONAL_FILES = ("brief.pdf",)

README_TEXT = """\
Автономный показ галереи GF6
===========================

Требования: локальный Python 3.9+ и браузер с WebGL.
Интернет и внешние пакеты не нужны — локальная галерея автономна.
Примечание: ссылки из PDF ведут в онлайн-версию через вход владельца.

Как запустить:
1. Полностью распакуйте этот архив в любую папку.
2. Откройте терминал в распакованной папке (где лежат start.py и папка site).
3. Выполните:
   python3 start.py
   (в Windows можно: py start.py или python start.py)

Скрипт запустит локальный сервер только для папки site по адресу
127.0.0.1 на свободном порту и сам откроет первую страницу галереи
в браузере. Чтобы остановить сервер, нажмите Ctrl+C в терминале.
"""

START_PY = """\
\"\"\"Локальный запуск офлайн-галереи GF6 только для подпапки site.\"\"\"

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import mimetypes
from pathlib import Path
import webbrowser

HOST = "127.0.0.1"
EXTENSIONS = {
    ".mjs": "text/javascript",
    ".js": "text/javascript",
    ".css": "text/css",
    ".html": "text/html; charset=utf-8",
    ".json": "application/json",
    ".pdf": "application/pdf",
}


class SiteHandler(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, **EXTENSIONS}


def create_server(site_dir: Path) -> ThreadingHTTPServer:
    for ext, mime in EXTENSIONS.items():
        mimetypes.add_type(mime, ext)
    handler = partial(SiteHandler, directory=str(site_dir.resolve()))
    return ThreadingHTTPServer((HOST, 0), handler)


def main() -> None:
    site_dir = Path(__file__).resolve().parent / "site"
    if not site_dir.is_dir():
        raise FileNotFoundError(f"Не найдена папка site: {site_dir}")
    server = create_server(site_dir)
    port = server.server_address[1]
    url = f"http://{HOST}:{port}/index.html"
    print(f"Галерея GF6: {url} (остановка — Ctrl+C)", flush=True)
    webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
"""


def _has_symlink_parent(site_dir: Path, rel: str) -> bool:
    parent = Path(rel).parent
    current = site_dir
    for part in parent.parts:
        current = current / part
        if current.is_symlink():
            return True
    return False


def collect_site_files(site_dir: Path) -> list[tuple[Path, str]]:
    """Собирает строгий белый список файлов сайта без pilot, сырых данных и show.zip."""
    if not site_dir.is_dir() or site_dir.is_symlink():
        raise FileNotFoundError(f"Папка сайта не найдена или является ссылкой: {site_dir}")
    entries: dict[str, Path] = {}
    for rel in REQUIRED_FILES:
        candidate = site_dir / rel
        if _has_symlink_parent(site_dir, rel) or not candidate.is_file() or candidate.is_symlink():
            raise FileNotFoundError(f"Не найден обязательный файл сайта: {rel}")
        entries[rel] = candidate
    for rel in OPTIONAL_FILES:
        candidate = site_dir / rel
        if (
            not _has_symlink_parent(site_dir, rel)
            and candidate.is_file()
            and not candidate.is_symlink()
        ):
            entries[rel] = candidate
    return [(entries[rel], f"site/{rel}") for rel in sorted(entries)]


def build_archive(site_dir: Path, out_path: Path) -> Path:
    """Атомарно собирает ZIP-архив для показа без сети."""
    files = collect_site_files(site_dir)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_name(f"{out_path.name}.tmp")
    with zipfile.ZipFile(tmp_path, mode="w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("README.txt", README_TEXT.encode("utf-8"))
        archive.writestr("start.py", START_PY.encode("utf-8"))
        for src, arcname in files:
            archive.write(src, arcname=arcname)
    tmp_path.replace(out_path)
    return out_path


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Сборка офлайн-архива демонстрации GF6")
    parser.add_argument("--site", type=Path, default=DEFAULT_SITE)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = _parse_args(argv)
    written = build_archive(args.site, args.out)
    print(f"Создан архив: {written}")


if __name__ == "__main__":
    main()
