"""Доверенные обмеры, происхождение записей и перенос размеров в узкий пролёт."""

import csv
import json
from dataclasses import replace
from pathlib import Path

import pytest

from lume import data


def test_measure_reads_pinned_train_only(tmp_path):
    from lume.data.train_profile import measure

    audit = Path(__file__).resolve().parents[3] / "docs/gf934/results/eave-audit.csv"
    with audit.open(encoding="utf-8", newline="") as stream:
        samples = csv.DictReader(stream)
        ids = sorted(
            {row["id"] for row in samples if (row["split"], row["used"]) == ("train", "1")}
        )
    assert len(ids) == 59
    # В каталоге есть только придуманные обмеры разрешённых записей.
    for key in ids:
        row = dict(
            id=key,
            split="train",
            plan=dict(outline=[[-2, 1], [4.23, 1], [4.23, 10.77], [-2, 10.77]]),
            sheet=dict(spec=dict(floors=2, roof=dict(kind="gable"))),
        )
        (tmp_path / f"{key}.json").write_text(json.dumps(row))
    assert json.loads(measure(audit, tmp_path)) == [[9.8, 6.2, 2, "gable", 4]] * 59
    first = tmp_path / f"{ids[0]}.json"
    for wrong in (dict(id=ids[1], split="train"), dict(id=ids[0], split="val")):
        first.write_text(json.dumps(wrong))
        with pytest.raises(ValueError, match="Противоречие заголовку"):
            measure(audit, tmp_path)
    first.unlink()
    first.symlink_to(tmp_path / f"{ids[1]}.json")
    with pytest.raises(ValueError, match="Ссылка вместо обмера"):
        measure(audit, tmp_path)


@pytest.fixture
def layout():
    from lume.data.series import _sample

    _, example = _sample(7, data.RichHouseOptions())
    return example


def test_read_layouts_rejects_bad_pin_and_body(layout):
    from lume.data.study import read_layouts

    row = layout.record(data.Split.TRAIN)
    pin = row.pin.model_copy(update={"version": "2"})
    with pytest.raises(ValueError, match="версии 1"):
        read_layouts([replace(row, pin=pin)], training_only=True)
    with pytest.raises(ValueError, match="сумма записи"):
        read_layouts([replace(row, read=lambda: row.read() + b" ")], training_only=True)
    assert read_layouts([row], training_only=True) == (layout,)


def test_target_window_cannot_enter_model_input(layout):
    from lume.data.study import read_layouts

    openings = (*layout.plan.openings, layout.windows[0])
    plan = layout.plan.model_copy(update=dict(openings=openings))
    leaked = layout.model_copy(update=dict(plan=plan)).record(data.Split.TRAIN)
    with pytest.raises(ValueError, match="лишние проёмы"):
        read_layouts([leaked], training_only=True)


def test_narrower_wall_preserves_window_at_edge(layout):
    from lume.data.study import calibrate

    window = layout.windows[0].model_copy(
        update=dict(offset_m=0, wall_id=layout.plan.walls[1].wall_id)
    )
    source = layout.model_copy(update=dict(windows=(window,)))
    changed = calibrate([source.record(data.Split.TRAIN)]).generate(2)
    (fitted,) = changed.windows
    assert fitted.offset_m == pytest.approx(0)
    assert 0 < fitted.width_m < window.width_m
    assert fitted.width_m / window.width_m == pytest.approx(
        changed.plan.openings[0].width_m / source.plan.openings[0].width_m
    )
