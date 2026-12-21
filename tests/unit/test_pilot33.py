"""Приёмка отдельного синтетического выпуска gf#855."""

import pytest

from genfacade import config, roof
from genfacade.datasets.synthetic import build


@pytest.mark.parametrize("seed", [33015, 33020, 33024])
def test_final_coverage(seed):
    sheet = build.sample(seed, config.load()).sheet
    assert roof.with_covered(sheet) == sheet


def test_reject_shift_and_incomplete(tmp_path):
    from tools.hybrid.fresh.pilot33 import check

    cfg = config.load()
    s = build.sample(33020, cfg)
    check.measure(s.sheet, s.sheet, cfg)
    other = s.sheet.model_copy(deep=True)
    wall = next(f for f in other.facades if check.boxes(f))
    check.boxes(wall)[0].x_m += 0.06
    with pytest.raises(check.Reject):
        check.measure(s.sheet, other, cfg)
    wall.elements.clear()
    with pytest.raises(check.Reject):
        check.measure(s.sheet, other, cfg)


@pytest.mark.slow
def test_release(tmp_path):
    from tools.hybrid.fresh.pilot33.release import publish, verify

    site = tmp_path / "pilot"
    publish(site, count=4, workers=1)
    verify(site)
    first = (site / "report.json").read_bytes()
    publish(tmp_path / "repeat", count=4, workers=1)
    assert (tmp_path / "repeat/report.json").read_bytes() == first
    next(site.glob("projects/*/plan.svg")).write_text("<svg/>")
    with pytest.raises(ValueError):
        verify(site)
    with pytest.raises(FileExistsError):
        publish(site, count=4, workers=1)


def test_resume_and_changed_settings(tmp_path):
    from tools.hybrid.fresh.pilot33 import release

    stage = tmp_path / "work"
    stage.mkdir()
    release.resume(stage, {"count": 3})
    release.resume(stage, {"count": 3})
    with pytest.raises(ValueError):
        release.resume(stage, {"count": 4})


def test_plan_and_variant_mutations():
    from genfacade.datasets.synthetic import contour
    from tools.hybrid.fresh.pilot33 import check
    from tools.hybrid.fresh.pilot33.generate import profile

    cfg = profile()
    s = build.sample(33000, cfg)
    draft = contour.draft(33000, build.with_norms(cfg).synthetic)
    assert check.metric(draft, s.plan, cfg.synthetic.canvas.margin_m) < 1e-6
    assert s.plan is not None
    s.plan.walls[0].x0_m += 0.02
    with pytest.raises(check.Reject, match="scale"):
        check.metric(draft, s.plan, cfg.synthetic.canvas.margin_m)
    other = s.sheet.model_copy(deep=True)
    e = next(e for f in other.facades for e in check.boxes(f) if e.variant)
    e.variant.cols += 1
    with pytest.raises(check.Reject, match="variant"):
        check.measure(s.sheet, other, cfg)
    other = s.sheet.model_copy(deep=True)
    other.facades[0].zones.pop()
    with pytest.raises(check.Reject, match="zone_count"):
        check.measure(s.sheet, other, cfg)


@pytest.mark.slow
@pytest.mark.parametrize(("seed", "reason"), [(33038, "zone_count"), (33043, "opening_delta")])
def test_actual_refusals(seed, reason):
    from tools.hybrid.fresh.pilot33.generate import attempt

    row, package = attempt(seed)
    assert package is None
    assert row["reason"] == reason
