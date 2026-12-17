"""Красные тесты пилота шаблонных заданий разработки (gf#679, data: Описания из разметки)."""

import pytest

from genfacade.schema import Source, Split

KINDS = {"free", "exact", "local_edit"}


def _copy(sample, name, source, split):
    sheet = sample.sheet.model_copy(update={"spec": sample.sheet.spec.model_copy(
        update={"style": ""})})
    return sample.model_copy(update={"id": name, "source": source, "split": split,
                                    "sheet": sheet, "texts": []})


@pytest.fixture
def samples(sample):
    out = [_copy(sample, f"dev-{i:02d}", Source.MANUAL,
                 Split.TRAIN if i < 14 else Split.VAL) for i in range(20)]
    return out + [_copy(sample, "test-00", Source.MANUAL, Split.TEST),
                  _copy(sample, "synth-00", Source.SYNTHETIC, Split.TRAIN)]


def _keys(value):
    if isinstance(value, dict):
        return set(value) | {key for item in value.values() for key in _keys(item)}
    if isinstance(value, list):
        return {key for item in value for key in _keys(item)}
    return set()


def _reject(module, tasks, samples, task_id, house_id):
    with pytest.raises(ValueError) as error:
        module.validate_pilot(tasks, samples)
    message = str(error.value)
    assert task_id in message and house_id in message
    return message


def test_generate_pilot_is_deterministic_60_template_tasks(samples):
    from tools import pilot_tasks
    pilot = pilot_tasks.generate(samples)
    assert pilot_tasks.generate(samples) == pilot
    houses = {task["house_id"] for task in pilot}
    assert len(pilot) == 60 and len(houses) == 20
    assert "test-00" not in houses and "synth-00" not in houses
    kinds = {}
    for task in pilot:
        assert task["id"] == f"{task['house_id']}__{task['kind']}"
        assert task["source"] == Source.MANUAL and task["split"] in (Split.TRAIN, Split.VAL)
        assert task["origin"] == "template"
        assert "style" in task["input"]["unknown_fields"]
        assert task["input"].get("style", "") in ("", None)
        assert "mode" in task["input"] and "text" in task["input"]
        assert isinstance(task["checks"], list) and task["checks"]
        for hidden in ("sheet", "facades", "elements"):
            assert hidden not in _keys(task["input"])
            assert hidden not in _keys(task["checks"])
        kinds.setdefault(task["house_id"], set()).add(task["kind"])
    assert all(kinds_of_house == KINDS for kinds_of_house in kinds.values())


def test_validate_accepts_pilot_and_rejects_test_leak_and_lost_house(samples):
    from tools import pilot_tasks
    pilot = pilot_tasks.generate(samples)
    assert pilot_tasks.validate_pilot(pilot, samples) is None
    base = pilot[0]
    leak = [*pilot, {**base, "id": "test-00__free", "house_id": "test-00",
                     "kind": "free", "split": Split.TEST}]
    message = _reject(pilot_tasks, leak, samples, "test-00__free", "test-00")
    assert "test" in message.lower() or "тест" in message.lower()
    lost = [{**base, "house_id": "ghost-00"}, *pilot[1:]]
    _reject(pilot_tasks, lost, samples, base["id"], "ghost-00")


def test_validate_rejects_split_origin_duplicates_incomplete_and_hidden(samples):
    from tools import pilot_tasks
    pilot = pilot_tasks.generate(samples)
    base = pilot[0]
    task_id, house_id = base["id"], base["house_id"]
    opposite = Split.VAL if base["split"] == Split.TRAIN else Split.TRAIN
    cases = [
        [{**base, "split": opposite}, *pilot[1:]],
        [{**base, "origin": "manual"}, *pilot[1:]],
        [*pilot, dict(base)],
        [task for task in pilot if task["id"] != task_id],
    ]
    for tasks in cases:
        _reject(pilot_tasks, tasks, samples, task_id, house_id)
    for hidden in ("sheet", "facades"):
        bad = [{**base, "input": {**base["input"], hidden: []}}, *pilot[1:]]
        _reject(pilot_tasks, bad, samples, task_id, house_id)


def test_validate_rejects_not_20_unique_houses(samples):
    from tools import pilot_tasks
    pilot = pilot_tasks.generate(samples)
    trimmed = [task for task in pilot if task["house_id"] != pilot[0]["house_id"]]
    with pytest.raises(ValueError) as error:
        pilot_tasks.validate_pilot(trimmed, samples)
    assert "19" in str(error.value) or "20" in str(error.value)


def test_checks_follow_visible_plan_and_local_edit(samples, sample):
    from genfacade.schema import OpeningKind
    from tools import pilot_tasks
    pilot = pilot_tasks.generate(samples)
    free = next(task for task in pilot if task["kind"] == "free")
    hidden = {"wall_window_count", "wall_door_count", "material_kinds"}
    assert not hidden & {check["predicate"] for check in free["checks"]}
    plan_checks = [c for c in free["checks"] if c["predicate"] == "plan_openings"]
    assert len(plan_checks) == 1
    expected = plan_checks[0]["expected"]
    assert isinstance(expected, list) and all(isinstance(item, dict) for item in expected)
    actual = {(item["side"], item.get("opening_index", item.get("index")), str(item["kind"]))
              for item in expected}
    assert actual == {(side.index, index, opening.kind.value)
                      for side in sample.plan.sides
                      for index, opening in enumerate(side.openings)}
    local = next(task for task in pilot if task["kind"] == "local_edit")
    edit = local["input"]["edit"]
    opening = sample.plan.sides[edit["side"]].openings[edit["opening_index"]]
    assert opening.kind is OpeningKind.WINDOW and not edit.get("delta_m")
    pattern = [c for c in local["checks"] if c["predicate"] == "window_pattern"]
    assert pattern and pattern[0]["expected"] == "colonial"
    assert "opening_width_m" not in {c["predicate"] for c in local["checks"]}


def test_local_edit_without_plan_window_gets_main_zone_color(samples):
    from genfacade.schema import OpeningKind
    from tools import pilot_tasks
    houses = []
    for item in samples:
        if item.source is Source.MANUAL and item.split is not Split.TEST:
            sides = [side.model_copy(update={"openings": [
                op for op in side.openings if op.kind is not OpeningKind.WINDOW]})
                for side in item.plan.sides]
            houses.append(item.model_copy(update={"plan": item.plan.model_copy(
                update={"sides": sides})}))
    pilot = pilot_tasks.generate(houses)
    assert pilot_tasks.validate_pilot(pilot, houses) is None
    local = next(t for t in pilot if t["kind"] == "local_edit")
    edit = local["input"]["edit"]
    assert edit["side"] is not None and edit.get("opening_index") is None
    assert "main" in str(edit).lower() and any("color" in key for key in edit)
    color = next(value for key, value in edit.items() if "color" in key)
    assert str(color).startswith("#")
    from genfacade import config
    original = next(h for h in houses if h.id == local["house_id"])
    main = next(m for m in original.sheet.spec.materials if m.id == "main")
    assert color != (main.color or config.load().library.kinds[main.kind])
    assert local["input"]["base_task_id"] == f"{original.id}__exact"


def test_validate_rejects_empty_template_fields_runs_and_test_duplicate(samples):
    from tools import pilot_tasks
    pilot = pilot_tasks.generate(samples)
    base = pilot[0]
    house = next(item for item in samples if item.id == base["house_id"])
    test_duplicate = house.model_copy(update={"split": Split.TEST})
    _reject(pilot_tasks, pilot, [test_duplicate, *samples], base["id"], base["house_id"])
    for input_data, checks in (({}, base["checks"]), (base["input"], []),
                               ({**base["input"], "runs": []}, base["checks"])):
        bad = [{**base, "input": input_data, "checks": checks}, *pilot[1:]]
        _reject(pilot_tasks, bad, samples, base["id"], base["house_id"])
