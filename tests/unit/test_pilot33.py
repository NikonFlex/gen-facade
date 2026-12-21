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
