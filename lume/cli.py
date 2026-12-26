"""Командная строка пакета lume с обработкой `--version` и `--help`."""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from lume import __version__


def build_parser() -> argparse.ArgumentParser:
    """Создать парсер аргументов CLI lume."""
    parser = argparse.ArgumentParser(
        prog="lume",
        description="Конвейер генерации и верификации векторных фасадов зданий.",
        add_help=False,
    )
    parser.add_argument("-h", "--help", action="store_true", help="Показать справку и выйти.")
    parser.add_argument("-V", "--version", action="store_true", help="Показать версию и выйти.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Запустить CLI lume и вернуть код выхода."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.version:
        print(f"lume {__version__}")
        return 0
    print(parser.format_help(), end="")
    return 0


__all__ = ["build_parser", "main"]
