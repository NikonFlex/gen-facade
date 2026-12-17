"""CPU-тест чувствительности FacadeBench 0.2.1 и Карточки дома v2 к внесённым дефектам (gf#731).

Запуск:
    python3 tools/facadebench_defects.py --selftest
    python3 tools/facadebench_defects.py --dir <manual> --tasks <task> --inputs <input> --markdown
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
from enum import StrEnum
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import facadebench  # noqa: E402
from facadebench import Status  # noqa: E402
from genfacade import config  # noqa: E402
from genfacade.metrics.house_card import (  # noqa: E402
    CardRequest,
    CardStatus,
    Profile,
    evaluate_card,
)
from genfacade.schema import (  # noqa: E402
    ElementClass,
    FacadeSheet,
    Mode,
    RoofKind,
)
from tools import dev_measure  # noqa: E402


class DefectKind(StrEnum):
    SHIFT_OUT_OF_BOUNDS = "shift_out_of_bounds"
    OPENING_OVERLAP = "opening_overlap"
    DROP_PLAN_OPENING = "drop_plan_opening"
    WRONG_FLOOR_LABEL = "wrong_floor_label"
    DETACH_SILL = "detach_sill"
    MICRO_WINDOW_1CM = "micro_window_1cm"
    DOOR_ON_FLOOR2 = "door_on_floor2"
    EXTEND_WALL_100M = "extend_wall_100m"
    DROP_ALL_ZONES = "drop_all_zones"


class Detection(StrEnum):
    HARD = "hard"
    SOFT = "soft"
    BLIND = "blind"


DEFECT_LABELS: dict[DefectKind, str] = {
    DefectKind.SHIFT_OUT_OF_BOUNDS: "Сдвиг окна за контур стены",
    DefectKind.OPENING_OVERLAP: "Наложение проёмов",
    DefectKind.DROP_PLAN_OPENING: "Пропуск проёма плана",
    DefectKind.WRONG_FLOOR_LABEL: "Сбой метки этажа окна",
    DefectKind.DETACH_SILL: "Отрыв подоконника от окна",
    DefectKind.MICRO_WINDOW_1CM: "Микро-окно 1×1 см",
    DefectKind.DOOR_ON_FLOOR2: "Дверь на 2-м этаже",
    DefectKind.EXTEND_WALL_100M: "Удлинение стены на +100 м",
    DefectKind.DROP_ALL_ZONES: "Удаление всех зон отделки",
}


def _find_free_x(face: dict, width: float, y0: float, y1: float) -> float | None:
    length = float(face["side"]["length_m"])
    elems = face.get("elements") or []
    x = 0.6
    while x + width <= length - 0.6:
        clash = any(
            x < e["x_m"] + e["w_m"] + 0.1
            and x + width > e["x_m"] - 0.1
            and y0 < e["y_m"] + e["h_m"] + 0.1
            and y1 > e["y_m"] - 0.1
            for e in elems
        )
        if not clash:
            return round(x, 3)
        x += 0.25
    return None


def _inject_shift(data: dict) -> bool:
    for face in data["facades"]:
        for elem in face.get("elements") or []:
            if elem["cls"] == ElementClass.WINDOW.value:
                elem["x_m"] = -0.5
                return True
    return False


def _inject_overlap(data: dict) -> bool:
    for face in data["facades"]:
        elems = face.get("elements") or []
        for elem in elems:
            if elem["cls"] == ElementClass.WINDOW.value:
                dup = copy.deepcopy(elem)
                dup["id"] = "defect_overlap"
                dup["x_m"] = elem["x_m"] + min(0.2, elem["w_m"] / 2)
                elems.append(dup)
                return True
    return False


def _inject_drop_plan(data: dict) -> bool:
    for face in data["facades"]:
        openings = face["side"].get("openings") or []
        elems = face.get("elements") or []
        for opening in openings:
            ox = opening["x_m"]
            for idx, elem in enumerate(elems):
                if elem.get("floor") == 1 and abs(elem["x_m"] - ox) <= 0.05:
                    elems.pop(idx)
                    return True
    return False


def _inject_wrong_floor(data: dict) -> bool:
    for face in data["facades"]:
        for elem in face.get("elements") or []:
            if elem["cls"] == ElementClass.WINDOW.value and elem.get("floor") is not None:
                elem["floor"] = 2 if elem["floor"] == 1 else 1
                return True
    return False


def _inject_detach_sill(data: dict) -> bool:
    for face in data["facades"]:
        elems = face.get("elements") or []
        for elem in elems:
            if elem["cls"] == ElementClass.WINDOW.value:
                elems.append(
                    {
                        "id": "defect_sill",
                        "cls": ElementClass.SILL.value,
                        "x_m": elem["x_m"],
                        "y_m": round(max(0.0, elem["y_m"] - 0.5), 3),
                        "w_m": elem["w_m"],
                        "h_m": 0.08,
                        "floor": elem.get("floor"),
                        "parent": elem["id"],
                    }
                )
                return True
    return False


def _inject_micro_window(data: dict) -> bool:
    plinth = float(data["spec"].get("plinth_m") or 0.0)
    eaves = float(data["spec"]["eaves_m"])
    y0 = min(plinth + 1.0, eaves - 0.2)
    if y0 < plinth:
        return False
    for face in data["facades"]:
        x = _find_free_x(face, 0.01, y0, y0 + 0.01)
        if x is not None:
            face.setdefault("elements", []).append(
                {
                    "id": "defect_micro",
                    "cls": ElementClass.WINDOW.value,
                    "x_m": x,
                    "y_m": round(y0, 3),
                    "w_m": 0.01,
                    "h_m": 0.01,
                    "floor": 1,
                }
            )
            return True
    return False


def _inject_door_floor2(data: dict) -> bool:
    spec = data["spec"]
    if int(spec.get("floors") or 1) < 2:
        return False
    sheet = FacadeSheet.model_validate(data)
    levels = sheet.spec.floor_levels()
    y0 = levels[1]
    h = min(2.0, levels[2] - y0 - 0.1)
    if h < 1.8:
        return False
    for face in data["facades"]:
        x = _find_free_x(face, 0.9, y0, y0 + h)
        if x is not None:
            face.setdefault("elements", []).append(
                {
                    "id": "defect_door_f2",
                    "cls": ElementClass.DOOR.value,
                    "x_m": x,
                    "y_m": round(y0, 3),
                    "w_m": 0.9,
                    "h_m": round(h, 3),
                    "floor": 2,
                }
            )
            return True
    return False


def _inject_extend_wall(data: dict) -> bool:
    face = data["facades"][0]
    old_len = float(face["side"]["length_m"])
    face["side"]["length_m"] = old_len + 100.0
    if face.get("silhouette"):
        face["silhouette"] = [
            [pt[0] + 100.0 if pt[0] >= old_len - 0.01 else pt[0], pt[1]]
            for pt in face["silhouette"]
        ]
    for zone in face.get("zones") or []:
        zone["shape"] = [
            [pt[0] + 100.0 if pt[0] >= old_len - 0.01 else pt[0], pt[1]]
            for pt in zone["shape"]
        ]
    return True


def _inject_drop_zones(data: dict) -> bool:
    had = any(face.get("zones") for face in data["facades"])
    for face in data["facades"]:
        face["zones"] = []
    return had


INJECTORS = {
    DefectKind.SHIFT_OUT_OF_BOUNDS: _inject_shift,
    DefectKind.OPENING_OVERLAP: _inject_overlap,
    DefectKind.DROP_PLAN_OPENING: _inject_drop_plan,
    DefectKind.WRONG_FLOOR_LABEL: _inject_wrong_floor,
    DefectKind.DETACH_SILL: _inject_detach_sill,
    DefectKind.MICRO_WINDOW_1CM: _inject_micro_window,
    DefectKind.DOOR_ON_FLOOR2: _inject_door_floor2,
    DefectKind.EXTEND_WALL_100M: _inject_extend_wall,
    DefectKind.DROP_ALL_ZONES: _inject_drop_zones,
}


def inject(raw: dict, kind: DefectKind) -> dict | None:
    """Вернуть копию листа с внесённым дефектом или None, если дефект неприменим."""
    corrupted = copy.deepcopy(raw)
    return corrupted if INJECTORS[kind](corrupted) else None


def classify_facadebench(raw: dict, task: dict) -> tuple[Detection, list[str]]:
    """Классифицировать реакцию FacadeBench 0.2.1: hard / soft / blind."""
    report = facadebench.evaluate(raw, task=task, profile="0.2.1")
    hard_fails = [
        c.id for c in report.definitions if c.hard and report.checks[c.id].status is Status.FAIL
    ]
    if report.status is not Status.PASS or hard_fails:
        return Detection.HARD, hard_fails or [report.status.value]
    soft_fails = [
        c.id for c in report.definitions if not c.hard and report.checks[c.id].status is Status.FAIL
    ]
    if soft_fails:
        return Detection.SOFT, soft_fails
    return Detection.BLIND, []


def classify_card(
    raw: dict, reference: FacadeSheet, cfg: config.Config, mode: Mode = Mode.WITH_OPENINGS
) -> tuple[Detection, str]:
    """Классифицировать реакцию Карточки дома v2: hard (не passed) или blind (passed)."""
    try:
        answer = FacadeSheet.model_validate(raw)
    except ValueError:
        return Detection.HARD, CardStatus.UNREADABLE.value
    card = evaluate_card(
        CardRequest(
            task_id="probe",
            profile=Profile.V2,
            mode=mode,
            answer_status=None,
            answer=answer,
            answer_reason=None,
            reference=reference,
            reference_error=None,
            supplied_svg=None,
            svg_error=None,
            cfg=cfg,
        )
    )
    status = card["status"]
    det = Detection.BLIND if status == CardStatus.PASSED.value else Detection.HARD
    return det, status


def evaluate_corpus(
    houses: list[tuple[str, dict, dict, FacadeSheet]],
    cfg: config.Config,
    mode: Mode = Mode.WITH_OPENINGS,
) -> dict[str, dict]:
    """Прогнать все контролируемые дефекты на домах, прошедших базовую проверку."""
    fb_base = [
        h
        for h in houses
        if facadebench.evaluate(h[1], task=h[2], profile="0.2.1").status is Status.PASS
    ]
    card_base = [h for h in houses if classify_card(h[1], h[3], cfg, mode)[0] is Detection.BLIND]
    rows: dict[str, dict] = {}
    for kind in DefectKind:
        fb_counts = {Detection.HARD: 0, Detection.SOFT: 0, Detection.BLIND: 0}
        fb_checks: set[str] = set()
        for _, raw, task, _ in fb_base:
            corrupted = inject(raw, kind)
            if corrupted is None:
                continue
            det, names = classify_facadebench(corrupted, task)
            fb_counts[det] += 1
            fb_checks.update(names)
        card_counts = {Detection.HARD: 0, Detection.BLIND: 0}
        card_statuses: set[str] = set()
        for _, raw, _, ref in card_base:
            corrupted = inject(raw, kind)
            if corrupted is None:
                continue
            det, status = classify_card(corrupted, ref, cfg, mode)
            card_counts[det] += 1
            if det is Detection.HARD:
                card_statuses.add(status)
        rows[kind.value] = {
            "label": DEFECT_LABELS[kind],
            "fb_applicable": sum(fb_counts.values()),
            "fb_hard": fb_counts[Detection.HARD],
            "fb_soft": fb_counts[Detection.SOFT],
            "fb_blind": fb_counts[Detection.BLIND],
            "fb_checks": sorted(fb_checks),
            "card_applicable": sum(card_counts.values()),
            "card_hard": card_counts[Detection.HARD],
            "card_blind": card_counts[Detection.BLIND],
            "card_statuses": sorted(card_statuses),
        }
    return {
        "total_houses": len(houses),
        "fb_baseline_pass": len(fb_base),
        "card_baseline_pass": len(card_base),
        "defects": rows,
    }


def _demo_house() -> tuple[str, dict, dict, FacadeSheet]:
    """Чистый двухэтажный прямоугольный дом для --selftest и юнит-тестов."""
    cfg = config.load()
    from genfacade import baselines, pipeline
    from genfacade.models import stub
    from genfacade.plan import preprocess

    plan = preprocess.preprocess(
        ROOT / "tests" / "fixtures" / "simple_house.svg", Mode.WITH_OPENINGS, cfg.plan
    )
    spec = stub.spec_model("A two-storey house with a flat roof.", cfg.models.spec)
    spec.roof.kind = RoofKind.FLAT
    bare = pipeline.walls(spec, plan)
    sheet = baselines.genplan(bare, cfg)
    raw = sheet.model_dump(mode="json")
    brief = dev_measure.task(bare, Mode.WITH_OPENINGS).model_dump(exclude_defaults=True)
    return "demo", raw, brief, bare


def format_markdown(summary: dict) -> str:
    header = (
        "| Дефект | FacadeBench 0.2.1 (жёстко / мягко / слепая зона) "
        "| Сработавшие проверки FB | Карточка v2 (поймано / всего) | Статусы Карточки v2 |"
    )
    lines = [
        f"База: всего {summary['total_houses']} домов "
        f"(PASS FacadeBench 0.2.1: {summary['fb_baseline_pass']}, "
        f"PASS Карточка v2: {summary['card_baseline_pass']}).",
        "",
        header,
        "|---|---:|---|---:|---|",
    ]
    for row in summary["defects"].values():
        fb_n = row["fb_applicable"]
        fb_cell = f"{row['fb_hard']}/{fb_n} · {row['fb_soft']}/{fb_n} · {row['fb_blind']}/{fb_n}"
        card_cell = f"{row['card_hard']}/{row['card_applicable']}"
        checks = ", ".join(row["fb_checks"]) or "—"
        statuses = ", ".join(row["card_statuses"]) or "—"
        lines.append(f"| {row['label']} | {fb_cell} | {checks} | {card_cell} | {statuses} |")
    return "\n".join(lines)


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def selftest() -> int:
    cfg = config.load()
    summary = evaluate_corpus([_demo_house()], cfg)
    _require(summary["fb_baseline_pass"] == 1, "demo house failed FacadeBench 0.2.1")
    _require(summary["card_baseline_pass"] == 1, "demo house failed Card v2")
    d = summary["defects"]
    for must_catch in (
        DefectKind.SHIFT_OUT_OF_BOUNDS,
        DefectKind.OPENING_OVERLAP,
        DefectKind.DROP_PLAN_OPENING,
        DefectKind.WRONG_FLOOR_LABEL,
    ):
        _require(d[must_catch.value]["fb_hard"] == 1, f"missed hard defect: {must_catch}")
    _require(d[DefectKind.DETACH_SILL.value]["fb_soft"] == 1, "missed soft detach_sill")
    for fb_blind in (
        DefectKind.MICRO_WINDOW_1CM,
        DefectKind.DOOR_ON_FLOOR2,
        DefectKind.EXTEND_WALL_100M,
        DefectKind.DROP_ALL_ZONES,
    ):
        _require(d[fb_blind.value]["fb_blind"] == 1, f"unexpected FB catch: {fb_blind}")
    _require(d[DefectKind.EXTEND_WALL_100M.value]["card_hard"] == 1, "card missed extend_wall")
    _require(d[DefectKind.DROP_ALL_ZONES.value]["card_hard"] == 1, "card missed drop_all_zones")
    return 0


def _load_dir(
    sheets_dir: Path, tasks_dir: Path, inputs_dir: Path
) -> list[tuple[str, dict, dict, FacadeSheet]]:
    items = []
    for path in sorted(tasks_dir.glob("*.json")):
        house_id = path.stem
        sheet_path = sheets_dir / f"{house_id}.json"
        if not sheet_path.exists():
            continue
        raw = json.loads(sheet_path.read_text(encoding="utf-8"))
        if "facades" not in raw:
            continue
        task = json.loads(path.read_text(encoding="utf-8"))
        ref_raw = json.loads((inputs_dir / f"{house_id}.json").read_text(encoding="utf-8"))
        items.append((house_id, raw, task, FacadeSheet.model_validate(ref_raw)))
    return items


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--dir", type=Path, help="папка JSON-листов ответа")
    parser.add_argument("--tasks", type=Path, help="папка JSON-заданий FacadeBench")
    parser.add_argument("--inputs", type=Path, help="папка входных JSON-листов для Карточки v2")
    parser.add_argument("--out", type=Path, help="куда записать JSON-отчёт")
    parser.add_argument("--markdown", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    cfg = config.load()
    if args.dir and args.tasks and args.inputs:
        houses = _load_dir(args.dir, args.tasks, args.inputs)
    else:
        houses = [_demo_house()]
    summary = evaluate_corpus(houses, cfg)
    text = (
        format_markdown(summary)
        if args.markdown
        else json.dumps(summary, indent=2, ensure_ascii=False)
    )
    if args.out:
        args.out.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
