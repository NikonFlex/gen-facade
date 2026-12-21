import json
from pathlib import Path

import pytest

from tools.hybrid.fresh.format33 import codec, wire


def test_room_identifiers():
    data = {
        "version": "2.5",
        "input": {"operable": {"rooms": {"Зал 2": "swing"}}},
        "yard": {},
        "camera": [0, 0, 1],
        "focus": False,
    }
    text = codec.compact("G1", data)
    assert '"Зал 2"=swing' in text
    assert codec.parse("G1", text) == data
    assert codec.read_yaml("G1", codec.render_yaml("G1", data)) == data
    with pytest.raises(ValueError):
        wire.Reader('I1 key=1 "key"=2').document("I1")


def test_scene():
    from tools.hybrid.fresh.world33 import description

    doc = json.loads(Path("tests/fixtures/gf29/8-4.json").read_text())
    forms = description.forms("G1", doc)
    assert "location:" in forms["yaml"] and "garden:" in forms["yaml"]
    assert "neighbours:" in forms["yaml"]
    assert description.parse("yaml", forms["yaml"])[1] == doc
    assert description.parse("compact", forms["compact"])[1] == doc
    for extra in ("building: {width: 4}", "observed: {}", "unexpected: 0"):
        with pytest.raises(ValueError):
            description.parse("yaml", forms["yaml"] + "\n" + extra)


def test_input_only():
    from tools.hybrid.fresh.world33 import description

    inp = {"grade": 8, "decor": {"items": [116]}, "neighbours": [], "texture": False}
    forms = description.forms("I1", inp)
    assert "garden:" not in forms["yaml"]
    assert description.parse("compact", forms["compact"]) == ("I1", inp)
    assert description.parse("yaml", forms["yaml"]) == ("I1", inp)
    for extra in ("camera: [0,0,1]", "garden: {}", "location: {width: 1}"):
        with pytest.raises(ValueError):
            description.parse("yaml", forms["yaml"] + "\n" + extra)
    with pytest.raises(ValueError):
        description.forms("I1", {"notAField": 1})
    with pytest.raises(ValueError):
        description.parse("project", '{"version":"2.5","version":"2.5"}')
