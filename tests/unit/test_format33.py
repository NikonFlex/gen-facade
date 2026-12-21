"""Исследовательские кодеки 3.3 не меняют обучающие форматы gf#855."""

import pytest
from tools.hybrid.fresh.format33.codec import compact, parse, read_yaml, render_yaml


def test_core_and_edits():
    patch = {"floors": 1, "roof_kind": "hip", "style": "classic"}
    assert compact("P1", patch) == "P1 1 hip classic"
    text = render_yaml("P1", patch).replace("floors: 1", "floors: 2")
    assert parse("P1", compact("P1", read_yaml("P1", text))) == dict(patch, floors=2)
    assert compact("P1", dict(reversed(patch.items()))) == compact("P1", patch)
    assert parse("P1", "P1 - - - chimneys=0 gutters=false") == {"chimneys": 0, "gutters": False}
    assert parse("P1", "P1 - - -") == {}
    assert parse("P1", "P1 - - - gutters=null") == {"gutters": None}


def test_quotes():
    r = {
        "reply": 'Арка: "белая"\n\\ 45 #да',
        "unsupported": ["yes", "0", "true", "null", "2026-03-01", "💡", "", "-"],
        "patch": {"materials": {"main": {"color": "#12a4ef"}}},
    }
    for convert in (
        lambda d: parse("R1", compact("R1", d)),
        lambda d: read_yaml("R1", render_yaml("R1", d)),
    ):
        assert convert(r) == r


@pytest.mark.parametrize(
    "bad",
    [
        "P2 1 hip classic",
        "P1 1 hip",
        "P1 4 hip classic",
        "P1 1 hip classic floors=2",
        "P1 - - - x=2",
        "P1 - - - gutters=0",
        "P1 - - - gutters=false gutters=true",
        "P1 - - - materials={main={kind=wood kind=brick}}",
        "P1 1 hip classic!",
        "P1 1 hip classic []",
        "P1 1 hip classic roof_pitch_deg=1e9999",
        "P1 1 hip classic gutters=true}",
        "P1 1 hip classic junk",
        "P1 1 unknown classic",
        "P1 - - - chimneys=1.5",
        "P1 1 hip classic style=classic",
        'P1 - - - gutters="false"',
        'P1 - - - materials={main={color="#123456"}}x=1',
    ],
)
def test_bad_language(bad):
    with pytest.raises(ValueError):
        parse("P1", bad)


@pytest.mark.parametrize(
    "bad",
    [
        "floors: 1\nfloors: 2",
        "floors: 4",
        "floors: true",
        "a: 1",
        "materials: {main: {kind: wood, kind: brick}}",
        "{gutters: &x false, casing: *x}",
        "floors: !!int 1",
        "floors: 1\n---\nfloors: 2",
        "[]",
        "gutters: 'false'",
        "gutters: 1",
        "roof_pitch_deg: .inf",
        "glazing_density: .nan",
        "floors: '1'",
        "floors: 1.0",
        "materials: " + "[" * 100 + "0" + "]" * 100,
    ],
)
def test_bad_yaml(bad):
    with pytest.raises(ValueError):
        read_yaml("P1", bad)


def test_studio_and_types():
    document = {
        "version": "2.5",
        "input": {"seed": 123, "points": [[1, 2.1], [-1, 0]], "n": None},
        "yard": {"garden": "0", "plot": 0},
        "camera": [-0.1, 1, 1.2],
        "focus": True,
    }
    wire = compact("G1", document)
    assert parse("G1", wire) == document
    assert compact("G1", read_yaml("G1", render_yaml("G1", document))) == wire
    for other in ({"version": "2.4"}, {"yard": None}, {"camera": [1]}):
        with pytest.raises(ValueError):
            compact("G1", document | other)
    with pytest.raises(ValueError):
        parse("R1", wire)
