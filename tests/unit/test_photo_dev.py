from genfacade import config
from tools import photo_dev


def test_photo_inputs_from_dev():
    homes = photo_dev.inputs(config.load())
    assert list(homes) == ["st-114599", "st-22269", "st-34988"]
    assert all(not f.elements for h in homes.values() for f in h.facades)


def test_upper_window_changes_control():
    from genfacade.schema import Element, ElementClass

    cfg = config.load()
    sheet = next(iter(photo_dev.inputs(cfg).values()))
    wall = max(sheet.facades, key=lambda f: f.side.length_m)
    empty = photo_dev.vector_mask(wall, sheet.spec, (512, 256), cfg)
    wall.elements.append(Element(id="w", cls=ElementClass.WINDOW, x_m=1,
                                 y_m=sheet.spec.floor_levels()[1], w_m=1, h_m=1, floor=2))
    filled = photo_dev.vector_mask(wall, sheet.spec, (512, 256), cfg)
    assert empty.tobytes() != filled.tobytes()
