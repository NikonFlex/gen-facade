"""Карточка одного дома и пакетный отчёт по ID (`evaluation: Метрики одной командой`, gf#677).

    python -m tools.house_card --answers FILE_OR_DIR [--inputs FILE_OR_DIR] \
        --mode with_openings|blind --profile v1|v2 --out JSON

Здесь только ввод-вывод: файлы ответов/входов и .svg рядом, разбор JSON, запись отчёта.
Вычисления и реестр проверок — в `genfacade.metrics.house_card`.
"""

import argparse
import json
import sys
from pathlib import Path
from typing import NamedTuple

from pydantic import ValidationError

from genfacade import config
from genfacade.metrics.house_card import (
    CardRequest,
    CardStatus,
    Profile,
    build_report,
    evaluate_card,
)
from genfacade.schema import FacadeSheet, Mode


class _Answer(NamedTuple):
    status: CardStatus | None
    sheet: FacadeSheet | None
    reason: str | None


def _parse(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--answers", type=Path, required=True)
    parser.add_argument("--inputs", type=Path)
    parser.add_argument("--mode", choices=[mode.value for mode in Mode], required=True)
    parser.add_argument("--profile", choices=[profile.value for profile in Profile], required=True)
    parser.add_argument("--out", type=Path, required=True)
    return parser.parse_args(argv)


def dir_files(path: Path) -> dict[str, Path]:
    return {item.stem: item for item in sorted(path.glob("*.json")) if item.is_file()}


def _sources(answers: Path, inputs: Path | None) -> tuple[dict[str, Path], dict[str, Path]]:
    if answers.is_dir():
        input_map: dict[str, Path] = {}
        if inputs is not None:
            if inputs.is_dir():
                input_map = dir_files(inputs)
            elif inputs.is_file():
                input_map = {inputs.stem: inputs}
        return dir_files(answers), input_map
    key = inputs.stem if inputs is not None and inputs.is_file() else answers.stem
    answer_map = {key: answers}
    input_map: dict[str, Path] = {}
    if inputs is not None:
        if inputs.is_file():
            input_map[key] = inputs
        elif inputs.is_dir():
            candidate = inputs / f"{key}.json"
            if candidate.is_file():
                input_map[key] = candidate
    return answer_map, input_map


def _task_ids(args: argparse.Namespace, answer_map: dict[str, Path],
              input_map: dict[str, Path]) -> list[str]:
    if args.inputs is not None:
        return sorted(input_map)
    return sorted(answer_map)


def _conflict(out: Path, answer_map: dict[str, Path],
              input_map: dict[str, Path]) -> bool:
    target = out.resolve()
    sources = {path.resolve() for path in (*answer_map.values(), *input_map.values())}
    svgs = {path.with_suffix(".svg").resolve() for path in answer_map.values()}
    return target in sources or target in svgs or (out.exists() and out.is_dir())


def _refusal_reason(refusal: dict) -> str:
    parts = []
    for key, label in (("code", "код"), ("detail", "подробность"), ("text", "текст")):
        value = refusal.get(key)
        if isinstance(value, str) and value.strip():
            parts.append(f"{label}: {value.strip()}")
    return "; ".join(parts) if parts else f"отказ: {json.dumps(refusal, ensure_ascii=False)}"


def _read_payload(path: Path, label: str) -> tuple[object | None, str | None]:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        return None, f"{label} не читается: {error}"
    try:
        return json.loads(text), None
    except json.JSONDecodeError as error:
        return None, f"{label} не разобран как JSON: {error}"


def _parse_sheet(payload: object, label: str) -> tuple[FacadeSheet | None, str | None]:
    try:
        sheet = FacadeSheet.model_validate(payload)
    except (ValidationError, TypeError) as error:
        return None, f"{label} не соответствует формату: {error}"
    try:
        json.dumps(sheet.model_dump(mode="python"), allow_nan=False, default=str)
    except (TypeError, ValueError) as error:
        return None, f"{label} содержит неконечные числа: {error}"
    return sheet, None


def read_answer(path: Path | None) -> _Answer:
    if path is None or not path.is_file():
        return _Answer(CardStatus.MISSING, None, "файл ответа не найден")
    payload, error = _read_payload(path, "ответ")
    if error is not None:
        return _Answer(CardStatus.UNREADABLE, None, error)
    if isinstance(payload, dict) and "refusal" in payload:
        refusal = payload["refusal"]
        if isinstance(refusal, dict):
            return _Answer(CardStatus.REFUSED, None, _refusal_reason(refusal))
        return _Answer(CardStatus.UNREADABLE, None, "отказ без объекта refusal")
    sheet, error = _parse_sheet(payload, "ответ")
    if error is not None:
        return _Answer(CardStatus.UNREADABLE, None, error)
    return _Answer(None, sheet, None)


def read_reference(path: Path | None) -> tuple[FacadeSheet | None, str | None]:
    if path is None:
        return None, None
    if not path.is_file():
        return None, f"вход не найден: {path}"
    payload, error = _read_payload(path, "вход")
    if error is not None:
        return None, error
    return _parse_sheet(payload, "вход")


def _read_svg(answer_path: Path | None) -> tuple[str | None, str | None]:
    if answer_path is None:
        return None, None
    svg_path = answer_path.with_suffix(".svg")
    if not svg_path.exists():
        return None, None
    try:
        return svg_path.read_text(encoding="utf-8"), None
    except (OSError, UnicodeDecodeError) as error:
        return None, str(error)


def write_report(path: Path, report: dict) -> bool:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False),
            encoding="utf-8",
        )
    except (OSError, ValueError) as error:
        print(f"не записать отчёт {path}: {error}", file=sys.stderr)
        return False
    return True


def _evaluate(task_id: str, answer_path: Path | None,
              input_path: Path | None, args: argparse.Namespace) -> dict:
    answer = read_answer(answer_path)
    reference, reference_error = read_reference(input_path)
    svg_text, svg_error = _read_svg(answer_path)
    request = CardRequest(task_id, Profile(args.profile), Mode(args.mode),
                          answer.status, answer.sheet, answer.reason,
                          reference, reference_error, svg_text, svg_error, args.cfg)
    return evaluate_card(request)


def main(argv: list[str]) -> int:
    try:
        args = _parse(argv)
    except SystemExit as error:
        return int(error.code) if isinstance(error.code, int) else 1
    if not args.answers.exists():
        print(f"нет ответов: {args.answers}", file=sys.stderr)
        return 1
    if args.inputs is not None and not args.inputs.exists():
        print(f"нет входов: {args.inputs}", file=sys.stderr)
        return 1
    answer_map, input_map = _sources(args.answers, args.inputs)
    if _conflict(args.out, answer_map, input_map):
        print(f"--out совпадает с входом: {args.out}", file=sys.stderr)
        return 1
    task_ids = _task_ids(args, answer_map, input_map)
    if not task_ids:
        print("нет заданий для проверки: пустой знаменатель", file=sys.stderr)
        return 1
    args.cfg = config.load()
    cards = [_evaluate(task_id, answer_map.get(task_id), input_map.get(task_id), args)
             for task_id in task_ids]
    profile, mode = Profile(args.profile), Mode(args.mode)
    return 0 if write_report(args.out, build_report(cards, profile, mode)) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
