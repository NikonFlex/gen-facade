"""Упаковщик автономной демонстрации GF7 в show.zip (только stdlib)."""

from __future__ import annotations

import argparse
import zipfile
from pathlib import Path

import tools.hybrid.gf6.pack

DEFAULT_SITE = Path("outputs/gf7/web")
DEFAULT_OUT = DEFAULT_SITE / "show.zip"
SUBSITES = ("transfer", "fine")
REFERENCE_SUBSITES = ("reference", "reference/transfer", "reference/fine")
OPTIONAL_REFERENCE_PDFS = ("comparison.pdf", "example.pdf")

START_PY = tools.hybrid.gf6.pack.START_PY.replace("GF6", "GF7")

README_TEXT = """\
Автономный показ галереи GF7
===========================

Требования: локальный Python 3.9+ и браузер с WebGL.
Интернет и внешние пакеты не нужны — локальная галерея автономна.
Примечание: ссылки из brief.pdf ведут в онлайн-версию через вход владельца.

Содержимое архива:
- site/index.html — основная выборка (12 домов × 3 просьбы, Qwen3-4B · INT8).
- site/transfer/index.html — перенос на 36 остальных домов (h13…h48).
- site/fine/index.html — диагностика тонкого шага (h01…h48).
- site/brief.pdf — первичный результат (одностраничная сводка).
- site/comparison.pdf — сравнение INT8 и версии без INT8 (если есть при --reference).
- site/example.pdf — один слайд для показа (если есть при --reference).
- site/reference/ (при сборке с --reference) — дополнительные записанные панели
  без INT8 (запуск весов локально не требуется).

Конкретный пример в автономной галерее:
Откройте версию без INT8 → мелкие сдвиги → дом h09 (подтверждённый пилот)
и переключайте три карточки заказчика.

Как запустить:
1. Полностью распакуйте этот архив в любую папку.
2. Откройте терминал в распакованной папке (где лежат start.py и папка site).
3. Выполните:
   python3 start.py
   (в Windows можно: py start.py или python start.py)

Скрипт запустит локальный сервер только для папки site по адресу
127.0.0.1 на свободном порту и откроет главную страницу галереи
в браузере. Чтобы остановить сервер, нажмите Ctrl+C в терминале.
"""


def _collect_all_files(
    site_dir: Path,
    *,
    include_reference: bool = False,
) -> list[tuple[Path, str]]:
    files = tools.hybrid.gf6.pack.collect_site_files(site_dir)
    if not any(arc == "site/brief.pdf" for _, arc in files):
        raise FileNotFoundError(f"Не найден обязательный файл сайта: {site_dir / 'brief.pdf'}")
    subs = (*SUBSITES, *REFERENCE_SUBSITES) if include_reference else SUBSITES
    for sub in subs:
        sub_dir = site_dir / sub
        sub_files = tools.hybrid.gf6.pack.collect_site_files(sub_dir)
        for src, arcname in sub_files:
            rel = arcname.removeprefix("site/")
            files.append((src, f"site/{sub}/{rel}"))
    if include_reference:
        for pdf_name in OPTIONAL_REFERENCE_PDFS:
            pdf_path = site_dir / pdf_name
            if pdf_path.is_file() and not pdf_path.is_symlink():
                files.append((pdf_path, f"site/{pdf_name}"))
    return sorted(files, key=lambda item: item[1])


def build_archive(
    site_dir: Path = DEFAULT_SITE,
    out_path: Path = DEFAULT_OUT,
    *,
    include_reference: bool = False,
) -> Path:
    """Атомарно собирает ZIP-архив для показа GF7 без сети."""
    files = _collect_all_files(site_dir, include_reference=include_reference)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_name(f"{out_path.name}.tmp")
    try:
        with zipfile.ZipFile(tmp_path, mode="w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("README.txt", README_TEXT.encode("utf-8"))
            archive.writestr("start.py", START_PY.encode("utf-8"))
            for src, arcname in files:
                archive.write(src, arcname=arcname)
        tmp_path.replace(out_path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink()
        raise
    return out_path


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Сборка офлайн-архива демонстрации GF7")
    parser.add_argument("--site", type=Path, default=DEFAULT_SITE)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--reference", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = _parse_args(argv)
    written = build_archive(args.site, args.out, include_reference=args.reference)
    print(f"Создан архив: {written}")


if __name__ == "__main__":
    main()
