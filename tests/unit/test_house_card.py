"""Карточка одного дома (`evaluation: Метрики одной командой`, gf#677).

Красные тесты контракта `tools.house_card`: коды исходов, профили v1/v2, проверка плана,
режим blind, полный знаменатель папки и приоритет ошибок.
"""

import json
from pathlib import Path
from xml.etree import ElementTree

import pytest

from genfacade.render import sheet_format
from genfacade.render.svg import sheet_svg
from genfacade.schema import (
    Element,
    ElementClass,
    FacadeSheet,
    Mode,
    Opening,
    OpeningKind,
    RoofKind,
    Rule,
)

CHECK_KEYS = frozenset({
    "value", "unit", "applicable", "numerator", "denominator", "version", "issues",
})
V1_CHECKS = frozenset({"sides", "openings", "json", "svg", "windows"})
V2_CHECKS = V1_CHECKS | {"glazing"}
VIOLATION_KEYS = frozenset({"rule", "severity", "side", "element", "message"})
STATUSES = frozenset({
    "passed", "missing", "refused", "unreadable", "incomplete",
    "geometry_error", "svg_error", "plan_error", "unverified",
})


def _call(argv: list[str]) -> int:
    from tools import house_card

    return house_card.main(argv)


def _dump(path: Path, sheet: FacadeSheet, indent: int | None = 2) -> Path:
    path.write_text(sheet.model_dump_json(indent=indent), encoding="utf-8")
    return path


def _run(tmp_path: Path, *, answers: Path, inputs: Path | None = None,
         profile: str = "v1", mode: Mode = Mode.WITH_OPENINGS,
         out: str = "card.json") -> dict:
    path = tmp_path / out
    argv = ["--answers", str(answers), "--mode", mode.value, "--profile", profile,
            "--out", str(path)]
    if inputs is not None:
        argv += ["--inputs", str(inputs)]
    assert _call(argv) == 0
    report = json.loads(path.read_text(encoding="utf-8"))
    return report


def _task(tmp_path: Path, *, sheet: FacadeSheet | None = None,
          answer: object | None = None, input_sheet: FacadeSheet | None = None,
          name: str = "house", svg: str | None = None, profile: str = "v1",
          mode: Mode = Mode.WITH_OPENINGS) -> tuple[dict, dict]:
    answers, inputs = tmp_path / "answers", tmp_path / "inputs"
    answers.mkdir(parents=True, exist_ok=True)
    inputs.mkdir(parents=True, exist_ok=True)
    if input_sheet is not None:
        _dump(inputs / f"{name}.json", input_sheet)
    target = answers / f"{name}.json"
    if isinstance(answer, str):
        target.write_text(answer, encoding="utf-8")
    elif answer is not None:
        _dump(target, answer)
    elif sheet is not None:
        _dump(target, sheet)
    if svg is not None:
        (answers / f"{name}.svg").write_text(svg, encoding="utf-8")
    report = _run(tmp_path, answers=answers,
                  inputs=inputs if input_sheet is not None else None,
                  profile=profile, mode=mode, out=f"{name}-{profile}.json")
    return report, _card(report, name)


def _card(report: dict, house_id: str) -> dict:
    found = [card for card in report["cards"] if card["id"] == house_id]
    assert len(found) == 1, report["cards"]
    return found[0]


def _assert_check(check: dict) -> None:
    assert CHECK_KEYS <= set(check), check
    assert isinstance(check["unit"], str) and check["unit"]
    assert isinstance(check["applicable"], bool)
    assert isinstance(check["version"], str) and check["version"]
    assert isinstance(check["issues"], list)
    assert all(isinstance(issue, dict) for issue in check["issues"])
    for key in ("value", "numerator", "denominator"):
        value = check[key]
        assert value is None or (
            isinstance(value, (int, float)) and not isinstance(value, bool)
        ), (key, value)


def _assert_report(report: dict, *, profile: str, mode: Mode) -> None:
    assert report["profile"] == profile
    assert report["mode"] == mode.value
    summary, cards = report["summary"], report["cards"]
    assert {"total", "passed", "by_status"} <= set(summary)
    assert len(cards) == summary["total"]
    assert summary["passed"] == sum(card["status"] == "passed" for card in cards)
    assert set(summary["by_status"]) <= STATUSES
    assert sum(summary["by_status"].values()) == summary["total"]
    for card in cards:
        assert {"id", "status", "checks"} <= set(card)
        assert isinstance(card["id"], str) and card["id"]
        assert card["status"] in STATUSES
        assert isinstance(card["checks"], dict)
        for check in card["checks"].values():
            _assert_check(check)


def _assert_share(check: dict, numerator: int, denominator: int) -> None:
    assert check["applicable"] is True
    assert (check["numerator"], check["denominator"]) == (numerator, denominator)
    assert check["value"] == pytest.approx(numerator / denominator)


def _assert_unapplicable(check: dict) -> None:
    assert check["applicable"] is False
    assert check["value"] is None
    assert check["numerator"] is None and check["denominator"] is None


def _assert_violations(issues: list[dict]) -> None:
    assert issues
    for issue in issues:
        assert VIOLATION_KEYS <= set(issue)
        assert issue["severity"] in {"error", "warning"}


def _without_classes(sheet: FacadeSheet, classes: frozenset[ElementClass]) -> FacadeSheet:
    facades = []
    for facade in sheet.facades:
        removed = {e.id for e in facade.elements if e.cls in classes}
        elements = [e for e in facade.elements
                    if e.id not in removed and e.parent not in removed]
        facades.append(facade.model_copy(update={"elements": elements}))
    return sheet.model_copy(update={"facades": facades})


def _without_windows(sheet: FacadeSheet) -> FacadeSheet:
    return _without_classes(sheet, frozenset({ElementClass.WINDOW}))


def _without_plan_openings(sheet: FacadeSheet) -> FacadeSheet:
    facades = [facade.model_copy(update={
        "side": facade.side.model_copy(update={"openings": []}),
    }) for facade in sheet.facades]
    return sheet.model_copy(update={"facades": facades})


def _without_doors_and_windows(sheet: FacadeSheet) -> FacadeSheet:
    stripped = _without_classes(
        sheet, frozenset({ElementClass.DOOR, ElementClass.WINDOW}),
    )
    return _without_plan_openings(stripped)


def _only_plan_window(sheet: FacadeSheet) -> FacadeSheet:
    base = _without_windows(sheet)
    facades = []
    for facade in base.facades:
        side = facade.side.model_copy(update={"openings": []})
        elements = facade.elements
        if facade.side.index == 0:
            side = side.model_copy(update={"openings": [
                Opening(kind=OpeningKind.WINDOW, x_m=2.0, width_m=1.5),
            ]})
            window = Element(
                id="w_plan", cls=ElementClass.WINDOW, x_m=2.0, y_m=1.05,
                w_m=1.5, h_m=1.925, floor=1,
            )
            elements = [window, *elements]
        facades.append(facade.model_copy(update={"side": side, "elements": elements}))
    return base.model_copy(update={"facades": facades})


def _drop_plan_window(sheet: FacadeSheet) -> FacadeSheet:
    return _without_plan_openings(_without_windows(sheet))


def _drop_side0_window(sheet: FacadeSheet) -> FacadeSheet:
    facades = list(sheet.facades)
    facade = facades[0]
    removed = {e.id for e in facade.elements if e.cls is ElementClass.WINDOW}
    elements = [e for e in facade.elements if e.id not in removed and e.parent not in removed]
    openings = [o for o in facade.side.openings if o.kind is not OpeningKind.WINDOW]
    facades[0] = facade.model_copy(update={
        "elements": elements,
        "side": facade.side.model_copy(update={"openings": openings}),
    })
    return sheet.model_copy(update={"facades": facades})


def _append_facade_windows(
    sheet: FacadeSheet, windows: tuple[tuple[str, float], ...],
) -> FacadeSheet:
    facades = list(sheet.facades)
    facade = facades[2]
    base = next(e for e in facade.elements if e.cls is ElementClass.WINDOW)
    extra = [base.model_copy(update={"id": window_id, "x_m": x_m, "w_m": 1.0})
             for window_id, x_m in windows]
    facades[2] = facade.model_copy(update={"elements": [*facade.elements, *extra]})
    return sheet.model_copy(update={"facades": facades})


def _six_windows(sheet: FacadeSheet) -> FacadeSheet:
    return _append_facade_windows(sheet, (("extra_1", 6.0), ("extra_2", 7.5)))


def _overlap_sheet(sheet: FacadeSheet) -> FacadeSheet:
    return _append_facade_windows(sheet, (("extra_overlap", 4.0),))


def _glazing(sheet: FacadeSheet) -> float:
    window_area = sum(e.w_m * e.h_m for f in sheet.facades for e in f.elements
                      if e.cls is ElementClass.WINDOW)
    wall_area = sum(f.side.length_m * sheet.spec.eaves_m for f in sheet.facades)
    return window_area / wall_area


def _incomplete(sheet: FacadeSheet) -> FacadeSheet:
    broken = _drop_side0_window(_overlap_sheet(sheet))
    return broken.model_copy(update={"facades": broken.facades[:3]})


def _plan_and_geometry(sheet: FacadeSheet) -> FacadeSheet:
    return _drop_side0_window(_overlap_sheet(sheet))


def _geometry_only(sheet: FacadeSheet) -> FacadeSheet:
    return _overlap_sheet(sheet)


def _svg_only(sheet: FacadeSheet) -> FacadeSheet:
    return sheet


@pytest.mark.parametrize(("mutation", "expected"), [
    (_incomplete, "incomplete"),
    (_plan_and_geometry, "plan_error"),
    (_geometry_only, "geometry_error"),
    (_svg_only, "svg_error"),
])
def test_status_priority(tmp_path, house, mutation, expected):
    report, card = _task(
        tmp_path, answer=mutation(house), input_sheet=house, svg="<svg><broken",
    )
    assert card["status"] == expected


def test_clean_card_contract_from_single_files(tmp_path, house):
    answers, inputs = tmp_path / "answers", tmp_path / "inputs"
    answers.mkdir()
    inputs.mkdir()
    answer_path = _dump(answers / "house.json", house)
    input_path = _dump(inputs / "house.json", house)
    report = _run(tmp_path, answers=answer_path, inputs=input_path)
    card = _card(report, "house")
    assert card["status"] == "passed"
    assert set(card["checks"]) == V1_CHECKS
    _assert_share(card["checks"]["sides"], 4, 4)
    _assert_share(card["checks"]["openings"], 5, 5)
    assert card["checks"]["windows"]["value"] == 4
    assert card["checks"]["svg"]["value"] == 0
    assert card["checks"]["svg"]["issues"] == []
    assert card["checks"]["json"]["issues"] == []
    assert report["summary"]["passed"] == 1
    assert report["summary"]["by_status"].get("passed", 0) == 1


def test_profiles_extension_and_formatting_invariance(tmp_path, house):
    answers, inputs = tmp_path / "answers", tmp_path / "inputs"
    answers.mkdir()
    inputs.mkdir()
    sheet = _six_windows(house)
    _dump(inputs / "house.json", house)
    answer_path = _dump(answers / "house.json", sheet, indent=2)
    initial_text = answer_path.read_text(encoding="utf-8")
    report_v1 = _run(tmp_path, answers=answers, inputs=inputs, profile="v1", out="v1.json")
    report_v2 = _run(tmp_path, answers=answers, inputs=inputs, profile="v2", out="v2.json")
    card_v1, card_v2 = _card(report_v1, "house"), _card(report_v2, "house")
    assert card_v1["status"] == card_v2["status"] == "passed"
    assert set(card_v1["checks"]) == V1_CHECKS
    assert set(card_v2["checks"]) == V2_CHECKS
    assert card_v1["checks"]["windows"]["value"] == 6
    assert card_v2["checks"]["windows"]["value"] == 6
    assert card_v2["checks"]["glazing"]["applicable"] is True
    assert card_v2["checks"]["glazing"]["issues"] == []
    assert card_v2["checks"]["glazing"]["value"] == pytest.approx(
        _glazing(sheet), abs=1e-4,
    )
    _dump(answers / "house.json", sheet, indent=None)
    assert answer_path.read_text(encoding="utf-8") != initial_text
    report_again = _run(tmp_path, answers=answers, inputs=inputs, profile="v1",
                        out="v1-again.json")
    assert report_again["cards"] == report_v1["cards"]
    assert report_again["summary"] == report_v1["summary"]


def test_plan_missing_opening_names_side_and_opening(tmp_path, house):
    source = _only_plan_window(house)
    report, card = _task(
        tmp_path, answer=_drop_plan_window(source), input_sheet=source, profile="v2",
    )
    assert card["status"] == "plan_error"
    assertions = card["checks"]["openings"]
    _assert_share(assertions, 0, 1)
    assert assertions["issues"]
    issue = assertions["issues"][0]
    assert issue["side"] == 0
    assert issue.get("opening")
    assert "window" in json.dumps(issue, ensure_ascii=False).lower()
    assert card["checks"]["windows"]["value"] == 0
    assert report["summary"]["passed"] == 0


def test_without_input_plan_is_unapplicable_and_not_success(tmp_path, house):
    report, card = _task(
        tmp_path, sheet=house, name="only_answer", profile="v2",
    )
    assert card["id"] == "only_answer"
    assert card["status"] == "unverified"
    assert report["summary"]["total"] == 1
    assert report["summary"]["passed"] == 0
    assert report["summary"]["by_status"].get("unverified", 0) == 1
    _assert_unapplicable(card["checks"]["openings"])
    assert card["checks"]["windows"]["value"] == 4
    assert set(card["checks"]) == V2_CHECKS


def test_blind_checks_doors_only_and_ignores_hidden_windows(tmp_path, house, lay_out):
    blind = lay_out(Mode.BLIND)
    report, card = _task(
        tmp_path, answer=_without_windows(blind), input_sheet=house,
        mode=Mode.BLIND, name="hidden",
    )
    assert card["status"] == "passed"
    _assert_share(card["checks"]["openings"], 1, 1)
    assert card["checks"]["windows"]["value"] == 0
    missing = _without_doors_and_windows(blind)
    report2, card2 = _task(
        tmp_path, answer=missing, input_sheet=house,
        mode=Mode.BLIND, name="no_door",
    )
    assert card2["status"] == "plan_error"
    _assert_share(card2["checks"]["openings"], 0, 1)
    assert card2["checks"]["openings"]["issues"]


def test_supplied_svg_is_validated_against_the_sheet(tmp_path, house, cfg):
    good = sheet_svg(house, cfg, annotations=False)
    old = 'x="1.5" y="1.05" width="1.2"'
    assert old in good
    tampered = good.replace(old, 'x="7.5" y="1.05" width="1.2"', 1)
    report, card = _task(
        tmp_path, sheet=house, input_sheet=house, svg=tampered,
    )
    assert card["status"] == "svg_error"
    svg_check = card["checks"]["svg"]
    assert svg_check["applicable"] is True
    assert svg_check["value"] >= 1
    _assert_violations(svg_check["issues"])


def test_batch_keeps_all_seven_ids_and_statuses(tmp_path, house):
    answers, inputs = tmp_path / "answers", tmp_path / "inputs"
    answers.mkdir()
    inputs.mkdir()
    for number in range(1, 8):
        _dump(inputs / f"house{number}.json", house)
    _dump(answers / "house1.json", house)
    (answers / "house3.json").write_text(
        json.dumps({"refusal": {"code": "model_no_answer", "detail": "нет ответа"}}),
        encoding="utf-8",
    )
    (answers / "house4.json").write_text("{not valid json", encoding="utf-8")
    _dump(answers / "house5.json", house.model_copy(update={"facades": house.facades[:3]}))
    _dump(answers / "house6.json", _overlap_sheet(house))
    _dump(answers / "house7.json", house)
    (answers / "house7.svg").write_text("<svg><broken", encoding="utf-8")
    report = _run(tmp_path, answers=answers, inputs=inputs)
    expected = {
        "house1": "passed", "house2": "missing", "house3": "refused",
        "house4": "unreadable", "house5": "incomplete",
        "house6": "geometry_error", "house7": "svg_error",
    }
    assert {card["id"]: card["status"] for card in report["cards"]} == expected
    assert [card["id"] for card in report["cards"]] == sorted(expected)
    assert report["summary"]["total"] == 7
    assert report["summary"]["passed"] == 1
    for status in expected.values():
        assert report["summary"]["by_status"].get(status, 0) == 1
    overlap_card = _card(report, "house6")
    issues = json.dumps(overlap_card["checks"]["json"]["issues"], ensure_ascii=False)
    assert "w1_1" in issues and "extra_overlap" in issues
    svg_issues = _card(report, "house7")["checks"]["svg"]["issues"]
    _assert_violations(svg_issues)
    assert svg_issues[0]["rule"] == Rule.SVG_PARSE.value
    assert _card(report, "house7")["checks"]["svg"]["value"] == 1
    assert _card(report, "house1")["checks"]["svg"]["value"] == 0


def test_roof_kind_change_in_answer_is_plan_error(tmp_path, house):
    roof = house.spec.roof.model_copy(update={"kind": RoofKind.GABLE, "pitch_deg": 30.0})
    changed = house.model_copy(update={
        "spec": house.spec.model_copy(update={"roof": roof}),
    })
    report, card = _task(tmp_path, answer=changed, input_sheet=house, name="roof")
    assert card["status"] == "plan_error"
    assert report["summary"]["passed"] == 0


def test_blind_svg_missing_json_window_is_svg_error(tmp_path, house, lay_out, cfg):
    blind = lay_out(Mode.BLIND)
    no_windows_svg = sheet_svg(_without_windows(blind), cfg, annotations=False)
    report, card = _task(
        tmp_path, answer=blind, input_sheet=house, svg=no_windows_svg,
        mode=Mode.BLIND, name="blind_svg",
    )
    assert card["checks"]["json"]["issues"] == []
    _assert_share(card["checks"]["openings"], 1, 1)
    assert card["status"] == "svg_error"
    issues = card["checks"]["svg"]["issues"]
    _assert_violations(issues)
    assert all(issue["rule"] != Rule.SVG_PARSE.value for issue in issues)


def test_svg_indentation_keeps_card_result(tmp_path, house, cfg):
    good = sheet_svg(house, cfg, annotations=False)
    indented = "\n    ".join(good.splitlines())
    report, plain = _task(tmp_path, sheet=house, input_sheet=house, svg=good,
                          name="plain")
    report2, changed = _task(tmp_path, sheet=house, input_sheet=house, svg=indented,
                             name="indented")
    assert plain["status"] == changed["status"] == "passed"
    assert plain["checks"] == changed["checks"]
    assert changed["checks"]["svg"]["value"] == 0


def _check_unreadable(tmp_path, house, target, broken):
    answers, inputs = tmp_path / "answers", tmp_path / "inputs"
    answers.mkdir()
    inputs.mkdir()
    bad, other = (answers, inputs) if target == "answer" else (inputs, answers)
    (bad / "house.json").write_text(broken, encoding="utf-8")
    _dump(other / "house.json", house)
    report = _run(tmp_path, answers=answers, inputs=inputs)
    card = _card(report, "house")
    assert card["status"] == "unreadable"
    assert report["summary"]["passed"] == 0
    assert isinstance(card["reason"], str) and card["reason"].strip()


def test_broken_reference_is_unreadable_with_reason(tmp_path, house):
    _check_unreadable(tmp_path, house, "input", "{broken")


def test_refusal_detail_is_kept_in_reason(tmp_path):
    detail = "нет ответа модели за отведённое время"
    refusal = json.dumps({"refusal": {"code": "model_no_answer", "detail": detail}})
    report, card = _task(tmp_path, answer=refusal, name="refused")
    assert card["status"] == "refused"
    assert isinstance(card["reason"], str) and detail in card["reason"]


@pytest.mark.parametrize("missing", [True, False], ids=["inputs_missing", "no_matching_id"])
def test_missing_inputs_path_or_id_fails_command(tmp_path, house, missing):
    answers, inputs = tmp_path / "answers", tmp_path / "inputs"
    answers.mkdir()
    answer = _dump(answers / "house.json", house)
    if not missing:
        inputs.mkdir()
        _dump(inputs / "other.json", house)
    code = _call([
        "--answers", str(answers if missing else answer), "--inputs", str(inputs),
        "--mode", Mode.WITH_OPENINGS.value, "--profile", "v1",
        "--out", str(tmp_path / "card.json"),
    ])
    assert code != 0


def test_checks_expose_direction_and_severity(tmp_path, house):
    report, card = _task(tmp_path, sheet=house, input_sheet=house, profile="v2")
    keys = CHECK_KEYS | {"direction", "severity"}
    for check in card["checks"].values():
        assert keys <= set(check), check
        assert check["direction"] in {
            "higher_is_better", "lower_is_better", "descriptive",
        }
        assert check["severity"] in {"error", "warning"}
    assert card["checks"]["glazing"]["direction"] == "descriptive"


def test_zero_visible_openings_are_not_applicable(tmp_path, house):
    empty = _without_doors_and_windows(house)
    report, card = _task(
        tmp_path, answer=empty, input_sheet=empty, mode=Mode.BLIND,
        name="no_openings",
    )
    openings = card["checks"]["openings"]
    _assert_unapplicable(openings)
    assert openings["issues"] == []
    assert card["status"] == "passed"


def _duplicate_svg_side(svg: str, side: int) -> str:
    root = ElementTree.fromstring(svg)
    groups = [g for g in root.findall(".//{*}g")
              if g.get("class") == sheet_format.FACADE_CLASS
              and g.get(sheet_format.SIDE) == str(side)]
    assert len(groups) == 1
    root.append(ElementTree.fromstring(ElementTree.tostring(groups[0])))
    return ElementTree.tostring(root, encoding="unicode")


def test_supplied_svg_duplicate_side_is_svg_error(tmp_path, house, cfg):
    good = sheet_svg(house, cfg, annotations=False)
    duplicate = _duplicate_svg_side(good, house.facades[0].side.index)
    report, card = _task(tmp_path, sheet=house, input_sheet=house, svg=duplicate)
    assert card["status"] == "svg_error"
    _assert_violations(card["checks"]["svg"]["issues"])


@pytest.mark.parametrize("target", ["answer", "input"])
@pytest.mark.parametrize("value", [
    pytest.param(float("nan"), id="nan"),
    pytest.param(float("inf"), id="inf"),
    pytest.param("nan", id="nan-string"),
])
def test_non_finite_geometry_is_unreadable(tmp_path, house, target, value):
    payload = json.loads(house.model_dump_json())
    payload["facades"][0]["side"]["openings"][0]["x_m"] = value
    _check_unreadable(tmp_path, house, target, json.dumps(payload, ensure_ascii=False))


def _warning_before_overlap(sheet: FacadeSheet) -> FacadeSheet:
    facades = list(sheet.facades)
    window = next(e for e in facades[0].elements if e.cls is ElementClass.WINDOW)
    misaligned = window.model_copy(update={
        "id": "warn_0", "x_m": 4.0, "w_m": 1.0, "h_m": window.h_m - 0.3,
    })
    facades[0] = facades[0].model_copy(
        update={"elements": [*facades[0].elements, misaligned]},
    )
    return _append_facade_windows(
        sheet.model_copy(update={"facades": facades}),
        (("extra_overlap", 4.0),),
    )


def test_reason_prefers_error_over_earlier_warning_and_repeats(tmp_path, house):
    broken = _warning_before_overlap(house)
    report, card = _task(tmp_path, answer=broken, input_sheet=house, name="order")
    issues = card["checks"]["json"]["issues"]
    assert {"warning", "error"} <= {issue["severity"] for issue in issues}
    assert card["status"] == "geometry_error"
    reason = card.get("reason", "")
    assert "пересекаются" in reason
    assert "верх на разной высоте" not in reason
    report_again, card_again = _task(
        tmp_path, answer=broken, input_sheet=house, name="order",
    )
    assert card_again == card
    assert report_again["summary"] == report["summary"]


def test_duplicate_svg_side_with_leading_zero(tmp_path, house, cfg):
    side = house.facades[0].side.index
    svg = _duplicate_svg_side(sheet_svg(house, cfg, annotations=False), side)
    key = f'{sheet_format.SIDE}="{side}"'
    assert svg.count(key) >= 2
    svg = svg.replace(key, f'{sheet_format.SIDE}="0{side}"', 1)
    _, card = _task(tmp_path, sheet=house, input_sheet=house, svg=svg)
    assert card["status"] == "svg_error"


def test_blind_without_reference_hides_windows_in_svg_too(tmp_path, house):
    _, card = _task(tmp_path, sheet=_without_windows(house), mode=Mode.BLIND)
    assert card["status"] == "unverified"
    _assert_unapplicable(card["checks"]["openings"])
    assert not [item for item in card["checks"]["svg"]["issues"] if item["severity"] == "error"]


@pytest.mark.parametrize("repeat", [False, True], ids=["empty", "duplicated_side"])
def test_broken_task_does_not_blame_the_answer(tmp_path, house, repeat):
    sides = [*house.facades, house.facades[0]] if repeat else []
    bad_input = house.model_copy(update={"facades": sides})
    report, card = _task(tmp_path, sheet=house, input_sheet=bad_input)
    assert card["status"] == "unreadable"
    assert "вход" in card["reason"]
    assert report["summary"]["total"] == 1


def test_empty_answer_lacks_all_sides(tmp_path, house):
    empty = house.model_copy(update={"facades": []})
    _, card = _task(tmp_path, sheet=empty, input_sheet=house)
    assert card["status"] == "incomplete"
    _assert_share(card["checks"]["sides"], 0, len(house.facades))
