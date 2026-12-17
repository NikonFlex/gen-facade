"""Сопоставление проёмов с эталоном по двум порогам IoU (gf#692).

    python3 -m tools.opening_matches --references FILE_OR_DIR --answers FILE_OR_DIR --out JSON

Здесь только ввод-вывод: поиск файлов, разбор листов через `tools.house_card`, защита входов и
запись отчёта. Счётчики и формат отчёта — в `genfacade.metrics.opening_matches`.
"""

import argparse
import json
import sys
from pathlib import Path

from genfacade.metrics.house_card import CardStatus
from genfacade.metrics.opening_matches import (
    HouseResult,
    MatchStatus,
    build_report,
    has_duplicate_sides,
    house_counts,
)
from genfacade.schema import FacadeSheet
from tools.house_card import dir_files, read_answer, read_reference

_STATUS = {
    CardStatus.MISSING: MatchStatus.MISSING,
    CardStatus.REFUSED: MatchStatus.REFUSED,
    CardStatus.UNREADABLE: MatchStatus.UNREADABLE,
}


def _parse(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Сопоставление проёмов с эталоном по порогам IoU 0.50 и 0.75")
    parser.add_argument("--references", type=Path, required=True,
                        help="файл или каталог эталонных листов FacadeSheet")
    parser.add_argument("--answers", type=Path, required=True,
                        help="файл или каталог листов FacadeSheet с ответом")
    parser.add_argument("--out", type=Path, required=True,
                        help="путь JSON-отчёта")
    return parser.parse_args(argv)


def _fail(message: str) -> int:
    print(message, file=sys.stderr)
    return 1


def _reference_sources(path: Path) -> dict[str, Path]:
    if path.is_dir():
        return dir_files(path)
    if path.is_file():
        return {path.stem: path}
    return {}


def _answer_sources(path: Path, reference_ids: list[str]) -> dict[str, Path]:
    if path.is_dir():
        return dir_files(path)
    if not path.is_file():
        return {}
    if path.stem in reference_ids or len(reference_ids) != 1:
        return {path.stem: path}
    return {reference_ids[0]: path}


def _input_dirs(references: Path, answers: Path) -> list[Path]:
    dirs = []
    for path in (references, answers):
        if path.is_dir():
            dirs.append(path.resolve())
        elif path.is_file():
            dirs.append(path.resolve().parent)
    return dirs


def _conflict(out: Path, input_files: set[Path], input_dirs: list[Path]) -> str | None:
    target = out.resolve()
    if out.exists() and out.is_dir():
        return f"путь отчёта — каталог: {out}"
    for source in input_files:
        if target == source.resolve() or (out.exists() and out.samefile(source)):
            return f"путь отчёта совпадает с входом: {out}"
    for directory in input_dirs:
        if target == directory or target.parent.is_relative_to(directory):
            return f"отчёт нельзя писать в каталог входных листов: {out}"
    return None


def _load_references(sources: dict[str, Path]) -> tuple[dict[str, FacadeSheet], str | None]:
    loaded: dict[str, FacadeSheet] = {}
    for house_id, path in sorted(sources.items()):
        sheet, error = read_reference(path)
        if error is not None:
            return {}, f"эталон {house_id}: {error}"
        if sheet is None:
            return {}, f"эталон {house_id}: лист не прочитан"
        if has_duplicate_sides(sheet):
            return {}, f"эталон {house_id}: сторона повторяется"
        loaded[house_id] = sheet
    return loaded, None


def _evaluate_house(house_id: str, reference: FacadeSheet,
                    answer_path: Path | None) -> HouseResult:
    answer = read_answer(answer_path)
    if answer.sheet is not None and has_duplicate_sides(answer.sheet):
        return HouseResult(house_id, MatchStatus.UNREADABLE, house_counts(reference, None))
    if answer.status is not None:
        return HouseResult(house_id, _STATUS[answer.status], house_counts(reference, None))
    if answer.sheet is None:
        return HouseResult(house_id, MatchStatus.UNREADABLE, house_counts(reference, None))
    return HouseResult(house_id, MatchStatus.READABLE, house_counts(reference, answer.sheet))


def _write(path: Path, report: dict) -> int:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False),
            encoding="utf-8",
        )
    except (OSError, ValueError) as error:
        return _fail(f"не записать отчёт {path}: {error}")
    return 0


def main(argv: list[str]) -> int:
    try:
        args = _parse(argv)
    except SystemExit as error:
        return int(error.code) if isinstance(error.code, int) else 1
    if not args.references.exists():
        return _fail(f"нет эталонов: {args.references}")
    if not args.answers.exists():
        return _fail(f"нет ответов: {args.answers}")
    reference_map = _reference_sources(args.references)
    if not reference_map:
        return _fail(f"нет эталонных листов: {args.references}")
    answer_map = _answer_sources(args.answers, sorted(reference_map))
    input_files = {*reference_map.values(), *answer_map.values()}
    conflict = _conflict(args.out, input_files, _input_dirs(args.references, args.answers))
    if conflict is not None:
        return _fail(conflict)
    references, error = _load_references(reference_map)
    if error is not None:
        return _fail(error)
    results = [_evaluate_house(house_id, sheet, answer_map.get(house_id))
               for house_id, sheet in sorted(references.items())]
    return _write(args.out, build_report(results))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
