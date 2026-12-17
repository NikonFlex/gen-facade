from genfacade import config
from tools import photo_dev


def test_photo_inputs_from_dev():
    homes = photo_dev.inputs(config.load())
    assert list(homes) == ["st-114599", "st-22269", "st-34988"]
    assert all(not f.elements for h in homes.values() for f in h.facades)
