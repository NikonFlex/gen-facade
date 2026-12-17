"""Пилот шаблонных заданий разработки по домам manual/train+val (gf#679)."""

from __future__ import annotations

from collections import defaultdict
from enum import StrEnum
from typing import NamedTuple, Never

from genfacade import config
from genfacade.edit import ROOF_LABELS
from genfacade.schema import (
    HouseSpec,
    Mode,
    OpeningKind,
    PaletteRole,
    Sample,
    Source,
    Split,
    WindowGrid,
    ZoneRole,
)

PILOT_HOUSES = 20
PILOT_TASKS = 60
STYLE_FIELD = "style"


class TaskKind(StrEnum):
    FREE = "free"
    EXACT = "exact"
    LOCAL_EDIT = "local_edit"


class TaskOrigin(StrEnum):
    TEMPLATE = "template"


class _Target(NamedTuple):
    side: int
    index: int


def _is_stepped(sample: Sample) -> bool:
    return any(facade.runs for facade in sample.sheet.facades)


def _features(sample: Sample) -> dict[tuple, int]:
    spec = sample.sheet.spec
    feats: dict[tuple, int] = {("roof", spec.roof.kind.value): 8}
    if spec.floors >= 2:
        feats[("multi",)] = 12
    if len(sample.sheet.facades) > 4:
        feats[("many_sides",)] = 12
    if sample.split is Split.VAL:
        feats[("val",)] = 20
    for material in spec.materials:
        feats[("material", material.kind)] = 2
    if _is_stepped(sample):
        feats[("stepped",)] = 100
    return feats


def _novelty(sample: Sample, covered: set) -> int:
    return sum(weight for token, weight in _features(sample).items() if token not in covered)


def _select_houses(candidates: list[Sample]) -> list[Sample]:
    selected = [sample for sample in candidates if _is_stepped(sample)][:PILOT_HOUSES]
    chosen = {sample.id for sample in selected}
    covered: set = set()
    for sample in selected:
        covered.update(_features(sample))
    while len(selected) < PILOT_HOUSES:
        remaining = [sample for sample in candidates if sample.id not in chosen]
        if not remaining:
            break
        best = min(remaining, key=lambda sample: (-_novelty(sample, covered), sample.id))
        selected.append(best)
        chosen.add(best.id)
        covered.update(_features(best))
    return selected


def _visible_sides(sample: Sample) -> list:
    if sample.plan is not None:
        return sample.plan.sides
    return [facade.side for facade in sample.sheet.facades]


def _plan_openings(sample: Sample) -> list[dict]:
    if sample.plan is None:
        return []
    return [
        {
            "side": side.index,
            "opening_index": index,
            "kind": opening.kind.value,
            "width_m": round(opening.width_m, 3),
        }
        for side in sample.plan.sides
        for index, opening in enumerate(side.openings)
    ]


def _visible_plan(sample: Sample) -> dict:
    sides = _visible_sides(sample)
    return {
        "sides": len(sides),
        "wall_lengths_m": [round(side.length_m, 2) for side in sides],
        "openings": _plan_openings(sample),
    }


def _edit_target(sample: Sample) -> _Target | None:
    if sample.plan is None:
        return None
    windows = [
        _Target(side.index, index)
        for side in sample.plan.sides
        for index, opening in enumerate(side.openings)
        if opening.kind is OpeningKind.WINDOW
    ]
    if not windows:
        return None
    return windows[_variant(sample, len(windows))]


def _variant(sample: Sample, count: int) -> int:
    return sum(ord(ch) for ch in sample.id) % count


def _main_color(sample: Sample) -> str:
    materials = sample.sheet.spec.materials
    if not materials:
        raise ValueError(f"дом {sample.id}: нет материалов для цвета основной зоны")
    main = next(
        (m for m in materials if m.id == PaletteRole.MAIN.value), materials[0]
    )
    if main.color:
        return main.color
    return config.load().library.kinds[main.kind]


def _fallback_edit(sample: Sample) -> dict:
    sides = sample.plan.sides if sample.plan is not None and sample.plan.sides else None
    side = sides[_variant(sample, len(sides))].index if sides else 0
    return {
        "side": side,
        "opening_index": None,
        "zone": ZoneRole.MAIN.value,
        "zone_color": "#547681" if _main_color(sample).lower() != "#547681" else "#ae704b",
    }


def _edit(sample: Sample) -> dict:
    target = _edit_target(sample)
    if target is None:
        return _fallback_edit(sample)
    return {
        "side": target.side,
        "opening_index": target.index,
        "window_pattern": WindowGrid.COLONIAL.value,
    }


def _count_word(n: int, one: str, few: str, many: str) -> str:
    n = abs(n)
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


def _house_parts(sample: Sample) -> tuple[HouseSpec, str, str, str]:
    spec = sample.sheet.spec
    floors = spec.floors
    sides = len(_visible_sides(sample))
    floors_ru = _count_word(floors, "этаж", "этажа", "этажей")
    sides_ru = _count_word(sides, "сторона", "стороны", "сторон")
    counts = f"{floors} {floors_ru}, {sides} {sides_ru}"
    return spec, counts, ROOF_LABELS[spec.roof.kind], spec.style.strip()


def _task_text(sample: Sample, kind: TaskKind) -> str:
    if kind is TaskKind.LOCAL_EDIT:
        return _local_edit_text(sample)
    spec, counts, roof, style = _house_parts(sample)
    if kind is TaskKind.FREE:
        variants = (
            f"Нарисуй все фасады дома по плану. У дома {counts}. Крыша {roof}.",
            f"Нужны фасады для дома с такой планировкой. У него {counts} и {roof} крыша.",
        )
        text = variants[_variant(sample, len(variants))]
    else:
        text = (f"Построй фасады по плану. У дома {counts}. Крыша {roof}. "
                f"Отметка карниза {spec.eaves_m:.3f} м, высота цоколя {spec.plinth_m:.3f} м. "
                "Сохрани все проёмы первого этажа.")
    return f"{text} Стиль — {style}." if style else text


def _local_edit_text(sample: Sample) -> str:
    target = _edit_target(sample)
    if target is None:
        edit = _fallback_edit(sample)
        return (f"На стороне {edit['side']} измени цвет только основной зоны стены "
                f"на {edit['zone_color']}. Остальное сохрани.")
    # Индекс считается среди проёмов стороны, включая двери.
    return (f"На стороне {target.side} у окна в проёме №{target.index + 1} сделай "
            "колониальный переплёт. Сохрани размеры окна и всё остальное.")


def _task_input(sample: Sample, kind: TaskKind) -> dict:
    style = sample.sheet.spec.style.strip()
    data = {
        "mode": Mode.WITH_OPENINGS,
        "plan": _visible_plan(sample),
        STYLE_FIELD: style,
        "unknown_fields": [STYLE_FIELD] if not style else [],
        "text": _task_text(sample, kind),
    }
    if kind is TaskKind.LOCAL_EDIT:
        data["base_task_id"] = f"{sample.id}__{TaskKind.EXACT.value}"
        data["edit"] = _edit(sample)
    return data


def _base_checks(sample: Sample) -> list[dict]:
    spec = sample.sheet.spec
    return [
        {"predicate": "floors", "expected": spec.floors},
        {"predicate": "sides", "expected": len(_visible_sides(sample))},
        {"predicate": "roof_kind", "expected": spec.roof.kind.value},
        {"predicate": "plan_openings", "expected": _plan_openings(sample)},
    ]


def _local_checks(sample: Sample) -> list[dict]:
    target = _edit_target(sample)
    if target is None:
        edit = _fallback_edit(sample)
        return [
            {
                "predicate": "zone_color",
                "side": edit["side"],
                "zone": ZoneRole.MAIN.value,
                "expected": edit["zone_color"],
            },
            {"predicate": "preserve_rest", "expected": "only addressed zone changes"},
        ]
    return [
        {
            "predicate": "window_pattern",
            "side": target.side,
            "opening_index": target.index,
            "expected": WindowGrid.COLONIAL.value,
        },
        {"predicate": "preserve_rest", "expected": "only addressed opening pattern changes"},
    ]


def _checks(sample: Sample, kind: TaskKind) -> list[dict]:
    checks = _base_checks(sample)
    if kind is TaskKind.EXACT:
        spec = sample.sheet.spec
        checks += [
            {"predicate": "eaves_m", "expected": round(spec.eaves_m, 3)},
            {"predicate": "plinth_m", "expected": round(spec.plinth_m, 3)},
        ]
    elif kind is TaskKind.LOCAL_EDIT:
        checks += _local_checks(sample)
    return checks


def _task(sample: Sample, kind: TaskKind) -> dict:
    return {
        "id": f"{sample.id}__{kind.value}",
        "house_id": sample.id,
        "source": sample.source,
        "split": sample.split,
        "kind": kind,
        "origin": TaskOrigin.TEMPLATE,
        "input": _task_input(sample, kind),
        "checks": _checks(sample, kind),
    }


def generate(samples: list[Sample]) -> list[dict]:
    """Детерминированно выбрать 20 домов manual/train+val и построить 60 заданий."""
    candidates = sorted(
        (
            sample for sample in samples
            if sample.source is Source.MANUAL and sample.split in (Split.TRAIN, Split.VAL)
        ),
        key=lambda sample: sample.id,
    )
    if len(candidates) < PILOT_HOUSES:
        raise ValueError(
            f"пилот: домов manual train/val {len(candidates)}, нужно {PILOT_HOUSES}"
        )
    chosen = sorted(_select_houses(candidates), key=lambda sample: sample.id)
    return [_task(sample, kind) for sample in chosen for kind in TaskKind]


def _refuse(task_id: str, house_id: str, reason: str) -> Never:
    raise ValueError(f"задание {task_id} (дом {house_id}): {reason}")


def _check_task(task: dict, sample: Sample, tid: str, hid: str) -> TaskKind:
    try:
        kind = TaskKind(task["kind"])
        source = Source(task["source"])
        split = Split(task["split"])
        origin = TaskOrigin(task["origin"])
    except (KeyError, ValueError) as exc:
        _refuse(tid, hid, f"неизвестное значение поля: {exc}")
    if origin is not TaskOrigin.TEMPLATE:
        _refuse(tid, hid, "происхождение задания не шаблонное")
    if tid != f"{hid}__{kind.value}":
        _refuse(tid, hid, "идентификатор не совпадает с домом и видом")
    if sample.split is Split.TEST or split is Split.TEST:
        _refuse(tid, hid, "утечка test: дом или задание из тестовой части")
    if split is not sample.split:
        _refuse(tid, hid, "часть задания не совпадает с частью дома")
    if source is not sample.source or sample.source is not Source.MANUAL:
        _refuse(tid, hid, "источник задания не manual")
    if task != _task(sample, kind):
        _refuse(tid, hid, "задание подменено: не совпадает с шаблоном дома")
    return kind


def _validate_one(
    task: dict, by_id: dict[str, Sample], test_ids: set[str], seen_ids: set[str]
) -> tuple[str, TaskKind]:
    if "id" not in task or "house_id" not in task:
        raise ValueError("задание без id или house_id")
    tid, hid = task["id"], task["house_id"]
    if tid in seen_ids:
        _refuse(tid, hid, "дубликат идентификатора задания")
    seen_ids.add(tid)
    if hid in test_ids:
        _refuse(tid, hid, "утечка test: у дома есть запись из тестовой части")
    if hid not in by_id:
        _refuse(tid, hid, "потеряна связь с домом корпуса")
    return hid, _check_task(task, by_id[hid], tid, hid)


def _validate_all(
    tasks: list[dict], by_id: dict[str, Sample], test_ids: set[str]
) -> dict[str, set]:
    seen_ids: set[str] = set()
    by_house: dict[str, set] = defaultdict(set)
    for task in tasks:
        hid, kind = _validate_one(task, by_id, test_ids, seen_ids)
        by_house[hid].add(kind)
    for hid in sorted(by_house):
        for kind in TaskKind:
            expected = f"{hid}__{kind.value}"
            if expected not in seen_ids:
                _refuse(expected, hid, "неполная тройка видов на дом")
    if len(by_house) != PILOT_HOUSES:
        raise ValueError(f"пилот: домов {len(by_house)} из {PILOT_HOUSES}")
    if len(tasks) != PILOT_TASKS:
        raise ValueError(f"пилот: заданий {len(tasks)} из {PILOT_TASKS}")
    return by_house


def validate_pilot(tasks: list[dict], samples: list[Sample]) -> None:
    """Проверить связь заданий с домами, виды, происхождение и отсутствие скрытых полей."""
    test_ids = {sample.id for sample in samples if sample.split is Split.TEST}
    by_id = {sample.id: sample for sample in samples if sample.split is not Split.TEST}
    _validate_all(tasks, by_id, test_ids)
