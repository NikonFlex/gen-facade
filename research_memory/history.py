"""CLI и публичный API локального переноса истории исследований (gf#944)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from research_memory.history_models import DEFAULT_MAX_DB_MB
from research_memory.history_service import (
    build_history_report,
    export_history_manifest,
    export_history_review_queue,
    get_history_source,
    import_history,
    search_history,
)
from research_memory.state import MemoryRefusal


def _emit(payload: Any, output: Path | None = None) -> None:
    text = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)
    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text + "\n", encoding="utf-8")
        return
    print(text)


def add_report_and_search_parsers(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    rep = sub.add_parser("report", help="Компактный воспроизводимый отчёт")
    rep.add_argument("--state-dir", type=Path, required=True)
    rep.add_argument("--json", action="store_true", dest="as_json")

    srch = sub.add_parser("search", help="Поиск по карточкам")
    srch.add_argument("--state-dir", type=Path, required=True)
    srch.add_argument("--query", required=True)
    srch.add_argument("--limit", type=int, default=5)
    srch.add_argument("--json", action="store_true", dest="as_json")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python3 -m research_memory.history",
        description="Локальный детерминированный перенос истории исследований (gf#944)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    imp = sub.add_parser("import", help="Инвентаризация и извлечение истории в history.sqlite3")
    imp.add_argument("--state-dir", type=Path, required=True)
    imp.add_argument("--repo-root", type=Path, default=None)
    imp.add_argument("--pilot", type=Path, default=None)
    imp.add_argument("--archive", type=Path, action="append", default=[])
    imp.add_argument("--max-db-mb", type=int, default=DEFAULT_MAX_DB_MB)
    imp.add_argument("--json", action="store_true", dest="as_json")

    add_report_and_search_parsers(sub)

    show = sub.add_parser("show", help="Показать источник истории по идентификатору")
    show.add_argument("--state-dir", type=Path, required=True)
    show.add_argument("--id", required=True, dest="source_id")
    show.add_argument("--json", action="store_true", dest="as_json")

    man = sub.add_parser("manifest", help="Машиночитаемый реестр источников и исключений")
    man.add_argument("--state-dir", type=Path, required=True)
    man.add_argument("--output", type=Path, default=None)
    man.add_argument("--limit", type=int, default=None)

    rev = sub.add_parser("review", help="Очередь ручной/модельной проверки карточек")
    rev.add_argument("--state-dir", type=Path, required=True)
    rev.add_argument("--output", type=Path, default=None)
    rev.add_argument("--limit", type=int, default=None)

    return parser


def _default_limit(args: argparse.Namespace) -> int | None:
    if args.limit is not None:
        return args.limit
    return None if args.output is not None else 50


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        if args.command == "import":
            res = import_history(
                state_dir=args.state_dir,
                repo_root=args.repo_root,
                pilot_path=args.pilot,
                archives=args.archive or None,
                max_db_mb=args.max_db_mb,
            )
            _emit(res.model_dump(mode="json"))
            return 0
        if args.command == "report":
            _emit(build_history_report(args.state_dir).model_dump(mode="json"))
            return 0
        if args.command == "search":
            hits = search_history(args.state_dir, args.query, limit=args.limit)
            _emit([h.model_dump(mode="json") for h in hits])
            return 0
        if args.command == "show":
            _emit(get_history_source(args.state_dir, args.source_id))
            return 0
        if args.command == "manifest":
            _emit(export_history_manifest(args.state_dir, limit=_default_limit(args)), args.output)
            return 0
        if args.command == "review":
            data = export_history_review_queue(args.state_dir, limit=_default_limit(args))
            _emit(data, args.output)
            return 0
    except MemoryRefusal as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 1


__all__ = [
    "build_history_report",
    "export_history_manifest",
    "export_history_review_queue",
    "get_history_source",
    "import_history",
    "main",
    "search_history",
]

if __name__ == "__main__":
    raise SystemExit(main())
