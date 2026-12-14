"""Стенд `tools/genbase.py` (gf#17): порядок отсева рамок и чистый вход ControlNet (gf#616)."""

from __future__ import annotations

import numpy
from PIL import Image

from genfacade import generator
from genfacade.schema import ElementClass, OpeningKind
from tools import genbase, owl_boxes

SIZE = (400, 300)


def test_detector_drops_implausible_before_suppress(cfg):
    """Крупная рамка стены не должна гасить окна до отсева по размеру (как owl_boxes.detect)."""
    image = Image.new("RGB", SIZE, (255, 255, 255))
    wall = owl_boxes.Box([0, 0, SIZE[0], SIZE[1]], ElementClass.WINDOW, 0.9)
    window = owl_boxes.Box([100, 100, 140, 180], ElementClass.WINDOW, 0.5)
    found = genbase.detector(lambda _image: [wall, window], cfg)(image)
    assert found == [((100.0, 100.0, 140.0, 180.0), ElementClass.WINDOW)]


def test_cnet_uses_bare_sheet_and_plan_mask(house, cfg, tmp_path, monkeypatch):
    """Маска ControlNet строится по bare(given_sides(...)): эталонных элементов теста нет."""
    assert any(f.elements for f in house.facades)
    captured = []

    def fake_control(f, spec, width, height, cfg_):
        captured.append(f)
        return numpy.full((height, width, 3), 128, numpy.uint8)

    monkeypatch.setattr(generator, "control", fake_control)
    monkeypatch.setattr(genbase.vectorizer, "houses", lambda _cfg: {"h": house})
    monkeypatch.setattr(genbase, "cnet_pipeline",
                        lambda _cfg: lambda *_a, **_kw: Image.new("RGB", (64, 64)))
    monkeypatch.setattr(genbase, "trace", lambda image, _cfg, _target: image)
    monkeypatch.setattr(genbase.owl_boxes, "owl_detector", lambda: lambda _img: [])
    genbase.run([genbase.Kind.CNET], cfg, tmp_path / "genbase", 1)
    assert captured
    f = captured[0]
    assert f.elements == [] and f.zones == []
    assert any(o.kind is OpeningKind.WINDOW for o in f.side.openings)
