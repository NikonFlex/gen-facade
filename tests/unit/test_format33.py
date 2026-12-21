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


def test_unknown_profile():
    with pytest.raises(ValueError):
        parse("P1", "P1 2 hip imaginary")


def test_survey_and_canonical():
    from tools.hybrid.fresh.format33.measure import representations, stats

    d = {"style": "classic", "floors": 1, "roof_kind": "hip"}
    values = representations("P1", d)
    assert values["body"] == "1 hip classic"
    assert values["named"] == "N1 floors=1 roof_kind=hip style=classic"
    assert stats([4, 8, 7, 5]) == {"mean": 6.0, "median": 6.0, "p95": 8, "max": 8, "total": 24}


def test_both_directions_and_bad_request():
    from tools.hybrid.fresh.format33.server import convert

    kinds = {"one": "P1"}
    req = {"id": "one", "source": "compact", "text": "P1 1 hip classic"}
    converted = convert(req, kinds, len)
    assert "floors: 1" in converted["yaml"]
    result = convert(
        dict(req, source="yaml", text=converted["yaml"].replace("floors: 1", "floors: 2")),
        kinds,
        len,
    )
    assert result["compact"] == "P1 2 hip classic"
    assert result["tokens"]["compact"] == len(result["compact"])
    for delta in [{"source": "bad"}, {"id": "other"}, {"text": "P1 - hip"}, {"text": 123}]:
        with pytest.raises(ValueError):
            convert(req | delta, kinds, len)


def test_studio_decor_keys_preserve_types():
    from tools.hybrid.fresh.format33.measure import representations

    data = {
        "version": "2.5",
        "input": {"decor": {"overrides": {"1": "on", "2": "no", "3": 1.9000000000000001}}},
        "yard": {"garden": "0", "plot": 0},
        "camera": [-0.1, 1, 1.2],
        "focus": True,
    }
    forms = representations("G1", data)
    assert "overrides={1=on 2=no 3=1.9000000000000001}" in forms["compact"]
    assert read_yaml("G1", forms["yaml"]) == data


def test_yaml_next_line():
    data = {"reply": "первая\x85вторая"}
    assert read_yaml("R1", render_yaml("R1", data)) == data


def test_named_edit_examples(monkeypatch):
    from tools.hybrid.fresh.format33 import measure, server

    monkeypatch.setattr(measure, "pilot_data", lambda _: {"rect-033000": {"reply": "Дом"}})
    monkeypatch.setattr(measure, "house", lambda *_: {})
    monkeypatch.setattr(measure, "gallery", lambda _: {"a22-4": {}})
    edits = {
        key: compact(kind, data)
        for key, _, kind, data, _ in server.examples(None, None)
        if key in ("edit", "porch")
    }
    assert edits["edit"] == "N1 chimneys=0 gutters=false"
    assert edits["porch"].startswith("N1 porch_roof={")
