"""Сопоставление проёмов с независимой разметкой (gf#692, evaluation: Метрики одной командой).

Сравниваются только окна и двери: на одной стороне и одном этаже, при IoU рамок не ниже порога
`0.50` и `0.75` независимо, максимальным взаимно однозначным паросочетанием. Ввод-вывод — в
`tools.opening_matches`, здесь чистые счётчики и отчёт.
"""

from collections.abc import Mapping
from enum import StrEnum
from typing import NamedTuple

from genfacade.metrics import damage
from genfacade.metrics.house_plan import maximum_matching
from genfacade.schema import Element, ElementClass, FacadeSheet

MATCH_CLASSES = (ElementClass.WINDOW, ElementClass.DOOR)
THRESHOLD_EPS = 1e-12


class MatchStatus(StrEnum):
    READABLE = "readable"
    MISSING = "missing"
    REFUSED = "refused"
    UNREADABLE = "unreadable"


class Threshold(StrEnum):
    LOOSE = "0.50"
    STRICT = "0.75"


class Cell(NamedTuple):
    tp: int
    fp: int
    fn: int


Counts = dict[ElementClass, dict[Threshold, Cell]]


class HouseResult(NamedTuple):
    id: str
    status: MatchStatus
    counts: Counts


def has_duplicate_sides(sheet: FacadeSheet) -> bool:
    """Повтор номера стороны — неоднозначность листа, а не две стороны одного дома."""
    sides = [facade.side.index for facade in sheet.facades]
    return len(sides) != len(set(sides))


def _class_elements(sheet: FacadeSheet, cls: ElementClass) -> list[tuple[int, Element]]:
    return [
        (facade.side.index, element)
        for facade in sheet.facades
        for element in facade.elements
        if element.cls is cls
    ]


def _edge(reference: tuple[int, Element], answer: tuple[int, Element],
          threshold: float) -> bool:
    ref_side, ref_element = reference
    ans_side, ans_element = answer
    return (ref_side == ans_side and ref_element.floor == ans_element.floor
            and damage.iou(ref_element, ans_element) >= threshold - THRESHOLD_EPS)


def _candidates(reference: list[tuple[int, Element]],
                answer: list[tuple[int, Element]], threshold: float) -> list[list[int]]:
    return [
        [index for index, candidate in enumerate(answer) if _edge(item, candidate, threshold)]
        for item in reference
    ]


def _pair_counts(reference: list[tuple[int, Element]],
                 answer: list[tuple[int, Element]], threshold: float) -> Cell:
    matched = len(maximum_matching(_candidates(reference, answer, threshold)))
    return Cell(matched, len(answer) - matched, len(reference) - matched)


def house_counts(reference: FacadeSheet, answer: FacadeSheet | None) -> Counts:
    """Счётчики одного дома; `None` вместо ответа оставляет все проёмы эталона пропущенными."""
    counts: Counts = {}
    for cls in MATCH_CLASSES:
        ref_elements = _class_elements(reference, cls)
        answer_elements = _class_elements(answer, cls) if answer is not None else []
        counts[cls] = {
            threshold: _pair_counts(ref_elements, answer_elements, float(threshold.value))
            for threshold in Threshold
        }
    return counts


def _cell_json(cell: Cell) -> dict:
    tp, fp, fn = cell.tp, cell.fp, cell.fn
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn) if tp + fn else None,
        "f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None,
    }


def _counts_json(counts: Mapping[ElementClass, Mapping[Threshold, Cell]]) -> dict:
    return {
        cls.value: {threshold.value: _cell_json(cell)
                    for threshold, cell in by_threshold.items()}
        for cls, by_threshold in counts.items()
    }


def _add_counts(total: Counts, counts: Counts) -> None:
    for cls in MATCH_CLASSES:
        for threshold in Threshold:
            left = total[cls][threshold]
            right = counts[cls][threshold]
            total[cls][threshold] = Cell(
                left.tp + right.tp, left.fp + right.fp, left.fn + right.fn)


def _sum_counts(results: list[HouseResult]) -> Counts:
    total: Counts = {
        cls: {threshold: Cell(0, 0, 0) for threshold in Threshold}
        for cls in MATCH_CLASSES
    }
    for result in results:
        _add_counts(total, result.counts)
    return total


def _summary(results: list[HouseResult]) -> dict:
    by_status = {}
    for status in MatchStatus:
        number = sum(result.status is status for result in results)
        if number:
            by_status[status.value] = number
    return {"total": len(results), "by_status": by_status,
            "counts": _counts_json(_sum_counts(results))}


def build_report(results: list[HouseResult]) -> dict:
    ordered = sorted(results, key=lambda result: result.id)
    houses = [{"id": result.id, "status": result.status.value,
               "counts": _counts_json(result.counts)} for result in ordered]
    return {"version": "1", "houses": houses, "summary": _summary(ordered)}
