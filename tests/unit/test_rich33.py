"""Два связанных проекта с разной геометрией и независимыми метками."""

import pytest

from tools.hybrid.fresh.rich33 import project, release


def test_grid_keeps_axis_and_exit():
    entry = dict(kind="entry", width=1.22, u=4.9, b=0, t=2.42, panes=1)
    exit_ = dict(entry, kind="exit", u=7)
    w = dict(entry, kind="window", b=0.88, t=2.32, u=2.18, width=2.1565, panes=3)
    assert project.align(entry)["width"] == 0.9
    assert project.align(entry)["u"] == pytest.approx(4.9)
    assert project.align(exit_)["width"] == pytest.approx(1.2)
    aligned = project.align(w)
    assert aligned["u"] - aligned["width"] / 2 == pytest.approx(1.1)
    assert aligned["b"] == pytest.approx(0.9)
    assert aligned["t"] == pytest.approx(2.3)
    assert w["b"] == 0.88


def test_actual_details():
    log = [dict(id=30, status="skip"), dict(id=30, status="applied"), dict(id=42, status="skip")]
    h = {"c": {"decor": {"items": [30, 42]}}, "decor": {"log": log}}
    project.details(h, dict(applied=[30], skipped=[42]))
    with pytest.raises(ValueError):
        project.details(h, dict(applied=[30, 42], skipped=[]))


def test_manifest(tmp_path):
    p = tmp_path / "genplan.svg"
    p.write_text("source")
    release.seal(tmp_path)
    release.verify(tmp_path)
    p.write_text("other")
    with pytest.raises(ValueError):
        release.verify(tmp_path)
    p.unlink()
    with pytest.raises(ValueError):
        release.verify(tmp_path)


def test_wrong_grid_and_mask():
    rows = [{"visible": 1, "passed": True}, {"visible": 11, "passed": True}]
    release.require_modes(rows)
    for wrong in (
        rows[:1],
        [dict(rows[0], visible=2), rows[1]],
        [rows[0], dict(rows[1], passed=False)],
    ):
        with pytest.raises(ValueError):
            release.require_modes(wrong)


def test_step4_type_budget_is_applied_before_assembly():
    from genfacade import config

    row = [
        dict(kind="window", width=w, u=1.1 + i * 3 + w / 2, b=0.9, t=2.3, panes=3)
        for i, w in enumerate([2.15] * 3 + [2.05] + [2.1] * 4 + [2.2])
    ]
    fixed = project.layout({"walls": [{"openings": row}]}, config.load())[0]
    assert len({o["width"] for o in fixed}) == 3
    assert fixed[-1]["width"] == pytest.approx(2.15)
    assert fixed[-1]["u"] - fixed[-1]["width"] / 2 == pytest.approx(25.1)
    assert row[-1]["width"] == 2.2


def test_repacked_detail_and_zip(tmp_path):
    import json
    from zipfile import ZipFile

    report = {"applied": [30, 42], "skipped": []}
    h = {
        "c": {"decor": {"items": [30, 42]}},
        "decor": {"log": [{"id": 30, "status": "applied"}, {"id": 42, "status": "skip"}]},
    }
    folder = tmp_path / "variant"
    folder.mkdir()
    (folder / "house.json").write_text(json.dumps(h))
    (tmp_path / "report.json").write_text(json.dumps({"variant": report}))
    release.seal(tmp_path)
    with pytest.raises(ValueError, match="applied"):
        release.confirm_details(tmp_path, "variant")
    release.pack(tmp_path)
    with ZipFile(tmp_path / "example.zip", "w") as archive:
        archive.writestr("report.json", "other")
    with pytest.raises(ValueError, match="zip"):
        release.verify(tmp_path)
