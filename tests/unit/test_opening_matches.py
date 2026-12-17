"""Сопоставление проёмов с эталоном (gf#692, evaluation: Метрики одной командой).

Красные тесты CLI tools.opening_matches: максимальное паросочетание по порогам 0,50 и 0,75,
классы и этажи, статусы, полный знаменатель и защита входов.
"""

import json
from pathlib import Path
from typing import NamedTuple

import pytest

from genfacade.schema import (
    BuildingType,
    Element,
    ElementClass,
    FacadeSheet,
    HouseSpec,
    Roof,
    RoofKind,
    Side,
    SideFacade,
)

THRESHOLDS = ("0.50", "0.75")
STATUSES = ("readable", "missing", "refused", "unreadable")


class _OpeningSpec(NamedTuple):
    cls: ElementClass
    x: float
    w: float = 1.0
    h: float = 1.0
    floor: int | None = 1
    y: float = 1.0


def _opening(kind: ElementClass, x: float, *, w: float = 1.0, h: float = 1.0,
             floor: int | None = 1, y: float = 1.0) -> _OpeningSpec:
    return _OpeningSpec(kind, x, w, h, floor, y)


def _sheet(sides: dict[int, list[_OpeningSpec]]) -> FacadeSheet:
    spec = HouseSpec(
        building_type=BuildingType.COTTAGE,
        floors=1,
        floor_heights_m=[3.0],
        plinth_m=0.4,
        eaves_m=3.4,
        roof=Roof(kind=RoofKind.FLAT),
        materials=[],
    )
    facades = []
    for side_index, items in sorted(sides.items()):
        elements = [
            Element(id=f"e{side_index}_{number}", cls=item.cls, x_m=item.x,
                    y_m=item.y, w_m=item.w, h_m=item.h, floor=item.floor)
            for number, item in enumerate(items)
        ]
        side = Side(index=side_index, length_m=10.0, orientation=(0.0, -1.0))
        facades.append(SideFacade(side=side, elements=elements))
    return FacadeSheet(spec=spec, facades=facades)


def _with_duplicate_side(sheet: FacadeSheet) -> FacadeSheet:
    return FacadeSheet(spec=sheet.spec, facades=[*sheet.facades, sheet.facades[0]])


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _dump(path: Path, sheet: FacadeSheet) -> Path:
    return _write(path, sheet.model_dump_json(indent=2))


def _call(argv: list[str]) -> int:
    from tools import opening_matches

    return opening_matches.main(argv)


def _argv(references: Path, answers: Path, out: Path) -> list[str]:
    return ["--references", str(references), "--answers", str(answers), "--out", str(out)]


def _assert_counts_shape(counts: dict) -> None:
    assert set(counts) == {"window", "door"}
    for by_threshold in counts.values():
        assert set(by_threshold) == set(THRESHOLDS)
        for cell in by_threshold.values():
            assert set(cell) == {"tp", "fp", "fn", "precision", "recall", "f1"}


def _assert_shape(report: dict) -> None:
    assert set(report) == {"version", "houses", "summary"}
    assert report["version"] == "1"
    summary = report["summary"]
    assert set(summary) == {"total", "by_status", "counts"}
    assert summary["total"] == len(report["houses"])
    assert sum(summary["by_status"].values()) == summary["total"]
    _assert_counts_shape(summary["counts"])
    for house in report["houses"]:
        assert set(house) == {"id", "status", "counts"}
        assert house["status"] in STATUSES
        _assert_counts_shape(house["counts"])


def _assert_cell(cell: dict, tp: int, fp: int, fn: int) -> None:
    assert (cell["tp"], cell["fp"], cell["fn"]) == (tp, fp, fn)
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    f1 = 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None
    for key, expected in (("precision", precision), ("recall", recall), ("f1", f1)):
        if expected is None:
            assert cell[key] is None
        else:
            assert cell[key] == pytest.approx(expected)


def _assert_counts(counts: dict, *, window: tuple[int, int, int],
                   door: tuple[int, int, int]) -> None:
    for cls, values in (("window", window), ("door", door)):
        for threshold in THRESHOLDS:
            _assert_cell(counts[cls][threshold], *values)


def _run_ok(tmp_path: Path, references: Path, answers: Path, *,
            out: str = "report.json") -> dict:
    path = tmp_path / out
    assert _call(_argv(references, answers, path)) == 0
    report = json.loads(path.read_text(encoding="utf-8"))
    _assert_shape(report)
    return report


def _single_report(tmp_path: Path, reference: FacadeSheet, answer: FacadeSheet,
                   *, tag: str = "case") -> dict:
    refs = _dump(tmp_path / tag / "refs" / "house.json", reference)
    answers = _dump(tmp_path / tag / "answers" / "house.json", answer)
    return _run_ok(tmp_path, refs, answers, out=f"{tag}.json")


def _house_counts(report: dict) -> dict:
    assert len(report["houses"]) == 1
    house = report["houses"][0]
    assert house["status"] == "readable"
    assert report["summary"]["total"] == 1
    assert report["summary"]["by_status"].get("readable") == 1
    return house["counts"]


def _boundary_case() -> tuple[FacadeSheet, FacadeSheet]:
    window, door = ElementClass.WINDOW, ElementClass.DOOR
    reference = _sheet({0: [_opening(window, 2.0, w=2.0)]})
    answer = _sheet({
        0: [_opening(window, 2.0, w=1.5), _opening(door, 5.0, h=2.0)],
        1: [_opening(window, 2.0, w=2.0), _opening(window, 4.0, w=2.0)],
    })
    return reference, answer


def _write_series(tmp_path: Path) -> tuple[Path, Path, dict[Path, bytes]]:
    refs_dir, answers_dir = tmp_path / "refs", tmp_path / "answers"
    reference = _sheet({0: [_opening(ElementClass.WINDOW, 2.0)]})
    names = ("house1", "house2", "house3", "house4")
    for name in names:
        _dump(refs_dir / f"{name}.json", reference)
    _dump(answers_dir / "house1.json", reference)
    _write(answers_dir / "house3.json",
           json.dumps({"refusal": {"code": "model_no_answer", "detail": "нет ответа"}},
                      ensure_ascii=False))
    _dump(answers_dir / "house4.json", _with_duplicate_side(reference))
    _dump(answers_dir / "extra.json", reference)
    files = [*sorted(refs_dir.glob("*.json")), *sorted(answers_dir.glob("*.json"))]
    return refs_dir, answers_dir, {path: path.read_bytes() for path in files}


def _bad_reference_text(kind: str, sheet: FacadeSheet) -> str:
    if kind == "broken_json":
        return "{broken"
    if kind == "not_sheet":
        return json.dumps({"not": "a sheet"})
    return _with_duplicate_side(sheet).model_dump_json()


def test_greedy_trap_uses_maximum_matching(tmp_path):
    kind = ElementClass.WINDOW
    reference = _sheet({0: [_opening(kind, 0.0, w=1.2), _opening(kind, 1.0, w=1.0)]})
    answer = _sheet({0: [_opening(kind, 0.0, w=2.0), _opening(kind, 0.0, w=0.6)]})
    counts = _house_counts(_single_report(tmp_path, reference, answer, tag="trap"))
    _assert_cell(counts["window"]["0.50"], 2, 0, 0)
    _assert_cell(counts["window"]["0.75"], 0, 2, 2)
    for threshold in THRESHOLDS:
        _assert_cell(counts["door"][threshold], 0, 0, 0)


def test_exact_075_boundary_side_and_door_counts(tmp_path):
    reference, answer = _boundary_case()
    report = _single_report(tmp_path, reference, answer, tag="boundary")
    _assert_counts(_house_counts(report), window=(1, 2, 0), door=(0, 1, 0))
    _assert_counts(report["summary"]["counts"], window=(1, 2, 0), door=(0, 1, 0))


def test_answer_element_permutation_and_rerun_are_stable(tmp_path):
    reference, answer = _boundary_case()
    plain = _single_report(tmp_path, reference, answer, tag="plain")
    again = _single_report(tmp_path, reference, answer, tag="again")
    permuted = answer.model_copy(update={"facades": [
        facade.model_copy(update={"elements": list(reversed(facade.elements))})
        for facade in answer.facades
    ]})
    shuffled = _single_report(tmp_path, reference, permuted, tag="permuted")
    assert again == plain
    assert shuffled == plain


def test_unknown_floor_matches_only_unknown_floor(tmp_path):
    kind = ElementClass.WINDOW
    reference = _sheet({0: [_opening(kind, 2.0, floor=None)]})
    answer = _sheet({0: [_opening(kind, 2.0, floor=None)]})
    counts = _house_counts(_single_report(tmp_path, reference, answer, tag="none"))
    _assert_counts(counts, window=(1, 0, 0), door=(0, 0, 0))


def test_duplicate_floor_mismatch_and_empty_door_denominator(tmp_path):
    kind = ElementClass.WINDOW
    reference = _sheet({0: [
        _opening(kind, 2.0, floor=1),
        _opening(kind, 4.0, floor=None),
    ]})
    answer = _sheet({0: [
        _opening(kind, 2.0, floor=1),
        _opening(kind, 2.0, floor=1),
        _opening(kind, 4.0, floor=2),
    ]})
    counts = _house_counts(_single_report(tmp_path, reference, answer, tag="duplicate"))
    _assert_counts(counts, window=(1, 2, 1), door=(0, 0, 0))


def test_window_and_door_classes_do_not_cross_match(tmp_path):
    window, door = ElementClass.WINDOW, ElementClass.DOOR
    reference = _sheet({0: [_opening(window, 2.0), _opening(door, 5.0, h=2.0)]})
    exact = _sheet({0: [_opening(window, 2.0), _opening(door, 5.0, h=2.0)]})
    counts = _house_counts(_single_report(tmp_path, reference, exact, tag="exact"))
    _assert_counts(counts, window=(1, 0, 0), door=(1, 0, 0))
    swapped = _sheet({0: [_opening(door, 2.0), _opening(window, 5.0, h=2.0)]})
    counts = _house_counts(_single_report(tmp_path, reference, swapped, tag="swapped"))
    _assert_counts(counts, window=(0, 1, 1), door=(0, 1, 1))


def test_series_statuses_aggregates_and_input_files(tmp_path):
    refs_dir, answers_dir, before = _write_series(tmp_path)
    report = _run_ok(tmp_path, refs_dir, answers_dir, out="series.json")
    houses = {house["id"]: house for house in report["houses"]}
    assert set(houses) == {"house1", "house2", "house3", "house4"}
    expected = {"house1": "readable", "house2": "missing",
                "house3": "refused", "house4": "unreadable"}
    assert {name: house["status"] for name, house in houses.items()} == expected
    _assert_counts(houses["house1"]["counts"], window=(1, 0, 0), door=(0, 0, 0))
    for name in ("house2", "house3", "house4"):
        _assert_counts(houses[name]["counts"], window=(0, 0, 1), door=(0, 0, 0))
    summary = report["summary"]
    assert summary["total"] == 4
    assert summary["by_status"] == {status: 1 for status in STATUSES}
    _assert_counts(summary["counts"], window=(1, 0, 3), door=(0, 0, 0))
    for path, content in before.items():
        assert path.read_bytes() == content
    assert _run_ok(tmp_path, refs_dir, answers_dir, out="series-again.json") == report


@pytest.mark.parametrize("kind", ["broken_json", "not_sheet", "duplicate_side"])
def test_bad_reference_stops_command(tmp_path, capsys, kind):
    good = _sheet({0: [_opening(ElementClass.WINDOW, 2.0)]})
    reference = _write(tmp_path / "refs" / "house.json", _bad_reference_text(kind, good))
    answer = _dump(tmp_path / "answers" / "house.json", good)
    out = tmp_path / "report.json"
    assert _call(_argv(reference, answer, out)) != 0
    assert capsys.readouterr().err.strip()


def test_empty_reference_set_stops_command(tmp_path, capsys):
    refs_dir = tmp_path / "refs"
    refs_dir.mkdir()
    answer = _dump(tmp_path / "answers" / "house.json",
                   _sheet({0: [_opening(ElementClass.WINDOW, 2.0)]}))
    out = tmp_path / "report.json"
    assert _call(_argv(refs_dir, answer, out)) != 0
    assert capsys.readouterr().err.strip()


@pytest.mark.parametrize("source", ["references", "answers"])
@pytest.mark.parametrize("alias", ["direct", "hardlink"])
def test_output_cannot_alias_input(tmp_path, capsys, source, alias):
    reference, answer = _boundary_case()
    refs = _dump(tmp_path / "refs" / "house.json", reference)
    answers = _dump(tmp_path / "answers" / "house.json", answer)
    target = refs if source == "references" else answers
    out = target if alias == "direct" else tmp_path / "alias.json"
    if alias == "hardlink":
        out.hardlink_to(target)
    before = (refs.read_bytes(), answers.read_bytes())
    assert _call(_argv(refs, answers, out)) != 0
    assert capsys.readouterr().err.strip()
    assert (refs.read_bytes(), answers.read_bytes()) == before


def test_named_file_pair_can_save_report_alongside_inputs(tmp_path):
    reference, answer = _boundary_case()
    refs = _dump(tmp_path / "source.json", reference)
    answers = _dump(tmp_path / "generated.json", answer)
    report = _run_ok(tmp_path, refs, answers)
    assert report["houses"][0]["id"] == "source"
    _assert_counts(_house_counts(report), window=(1, 2, 0), door=(0, 1, 0))


def test_absent_single_answer_counts_all_reference_objects(tmp_path):
    reference, _ = _boundary_case()
    refs = _dump(tmp_path / "refs" / "house.json", reference)
    absent = tmp_path / "missing.json"
    assert _call(_argv(refs, absent, absent)) != 0
    assert not absent.exists()
    report = _run_ok(tmp_path, refs, absent)
    assert report["summary"]["by_status"] == {"missing": 1}
    assert report["houses"][0]["status"] == "missing"
    for row in (report["houses"][0], report["summary"]):
        _assert_counts(row["counts"], window=(0, 0, 1), door=(0, 0, 0))


def test_single_entry_directory_cannot_match_unrelated_file(tmp_path):
    reference, _ = _boundary_case()
    ref = _dump(tmp_path / "refs" / "house.json", reference)
    other = _dump(tmp_path / "answers" / "another.json", reference)
    assert _call(_argv(ref.parent, other, tmp_path / "result.json")) != 0


def test_empty_list_of_sides_is_not_a_reference_or_readable_answer(tmp_path):
    reference, _ = _boundary_case()
    ref = _dump(tmp_path / "refs" / "house.json", reference)
    empty = _dump(tmp_path / "answers" / "house.json", _sheet({}))
    assert _call(_argv(empty, ref, tmp_path / "invalid.json")) != 0
    report = _run_ok(tmp_path, ref, empty)
    assert report["summary"]["by_status"] == {"unreadable": 1}
    assert report["houses"][0]["status"] == "unreadable"
    for row in (report["houses"][0], report["summary"]):
        _assert_counts(row["counts"], window=(0, 0, 1), door=(0, 0, 0))


def test_positive_shortfall_at_boundary_cannot_be_rounded_up(tmp_path):
    kind = ElementClass.WINDOW
    reference = _sheet({0: [_opening(kind, 0.0), _opening(kind, 2.0)]})
    answer = _sheet({0: [_opening(kind, 0.0, w=0.5 - 1e-13),
                         _opening(kind, 2.0, w=0.75 - 1e-13)]})
    counts = _house_counts(_single_report(tmp_path, reference, answer))
    _assert_cell(counts["window"]["0.50"], 1, 1, 1)
    _assert_cell(counts["window"]["0.75"], 0, 2, 2)
