"""gf#631 — общий источник данных для экспортов и смотрелки."""

import re
from pathlib import Path

import pytest

from genfacade import config, dormers, porch_roofs, roof_items
from genfacade.render import shapes, sheet_format, svg
from genfacade.render.house3d import house_3d
from genfacade.schema import CanopyShape, ElementClass, Severity, WallDecorKind

CONFIG = Path(config.__file__).parent


def test_config_modules_are_small():
    for path in CONFIG.glob("*.py"):
        assert len(path.read_text().splitlines()) <= (250 if path.name == "__init__.py" else 400)


@pytest.mark.parametrize("record", ['[kinds]\nnew_material = "#123456"', '[grain]\nbrick = "typo"'])
def test_incomplete_surface_table(tmp_path, record):
    (tmp_path / "library.toml").write_text(record)
    with pytest.raises(ValueError, match="grain"):
        config.load(tmp_path)


def test_surface_override_reaches_viewer(tmp_path, house):
    (tmp_path / "library.toml").write_text("[surface.brick]\nroughness = 0.75")
    data = house_3d(house, config.load(tmp_path))
    assert data["pbr"]["surface"]["brick"]["roughness"] == 0.75


def _expand(token):
    variants = {
        "dormer-{part}": dormers.Part,
        "porch-{part}": porch_roofs.Part,
        "wall-decor-{found.kind}": WallDecorKind,
        "{kind}": roof_items.ItemKind,
        "{v.severity}": Severity,
    }
    if token not in variants:
        return {token}
    return {re.sub(r"\{[^}]+\}", str(value), token) for value in variants[token]}


def test_svg_classes_registered():
    source = Path(svg.__file__).read_text()
    css = re.sub(r"/\*.*?\*/", "", (CONFIG / "sheet.css").read_text(), flags=re.S)
    classes = set(re.findall(r"\.([a-zA-Z_-][\w-]*)", css))
    for pattern in (
        r"""\bclass\s*=\s*f?["']([^"']+)["']""",
        r"""["']class["']\s*(?:\]\s*=|:)\s*f?["']([^"']+)["']""",
        r"""\b(?:box|add_line|add_text)\([^,]+,\s*f?["']([^"']+)["']""",
    ):
        for value in re.findall(pattern, source):
            for token in value.split():
                classes.update(_expand(token))
    classes.update((svg.COMMON_CLASS, svg.VIEW_CLASS, sheet_format.FACADE_CLASS))
    classes.update(re.findall(r'\(\w+, "([\w-]+)", \w+_FILL\)', source))
    assert not classes - sheet_format.CLASS_LAYERS.keys()


def test_extrusion_profiles(cfg):
    frame = dict(x0=1, x1=5, y0=2, y1=4, depth=1, cls=ElementClass.CANOPY)
    look = cfg.drawing.house3d
    frame["shape"] = CanopyShape.GABLE
    assert shapes.profile(frame, look) == [(1, 2), (5, 2), (3, 4)]
    frame["shape"] = CanopyShape.ARCHED
    arc = shapes.profile(frame, look)
    assert arc[:2] == [(1, 2), (5, 2)]
    assert max(arc, key=lambda p: p[1]) == pytest.approx((3, 4))
    frame["shape"] = CanopyShape.SLAB
    assert shapes.profile(frame, look)[2] == (1, 2 + 2 * look.slope_edge)
    frame.update(cls=ElementClass.PORCH, steps=2, shape=None)
    assert shapes.profile(frame, look) == [
        (0, 2), (1 + look.tread_m, 2), (1 + look.tread_m, 3), (1, 3), (1, 4), (0, 4)]
