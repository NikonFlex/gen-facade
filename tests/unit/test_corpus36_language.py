"""Шаг 1 связан с реальным листом и проверяется обоими загрузчиками, gf#858."""

import json

import pytest

from genfacade.schema import ElementClass, PaletteRole, TextKind
from genfacade.train import step1_records
from tools.hybrid.fresh.corpus36 import language
from tools.hybrid.fresh.format33 import codec
from tools.hybrid.fresh.pilot33.check import Reject


@pytest.fixture
def pair(sample):
    sample.texts = []
    spec = sample.sheet.spec
    main = next(m for m in spec.materials if m.id == PaletteRole.MAIN)
    return sample, {
        "c": {"floors": spec.floors, "roof": spec.roof.kind.value, "material": main.kind},
        "walls": [
            {
                "openings": [
                    {"kind": "window"} for e in wall.elements if e.cls == ElementClass.WINDOW
                ]
            }
            for wall in sample.sheet.facades
        ],
        "colors": {"main": main.color},
        "metrics": {"finishes": {"exposedMain": 17}},
    }


def test_link_and_reload(cfg, pair, tmp_path):
    sample, scene = pair
    row, stats = language.make(sample, scene, cfg)
    assert language.make(sample, scene, cfg) == (row, stats)
    assert sample.texts[0].kind is TextKind.TEMPLATE
    assert row["messages"][1]["content"] == sample.texts[0].text == stats["request"]
    assert scene["colors"]["main"] in stats["request"]
    assert stats["patch"] == {
        "floors": 1,
        "roof_kind": "flat",
        "materials": {"main": {"kind": "plaster", "color": scene["colors"]["main"]}},
    }
    assert stats["parser_unverified"] >= 1
    sample.id = "second"
    sample.texts = []
    second, _ = language.make(sample, scene, cfg)
    root = tmp_path / "step1"
    result = language.write(root, {"train": [row], "val": [second]})
    assert result["train"] == result["val"] == 1
    assert step1_records.read_jsonl(root / "val.jsonl")[0].to_chat_example() == second
    assert codec.parse("P1", (root / "patch.p1").read_text()) == stats["patch"]
    answer = json.loads(row["messages"][-1]["content"])
    assert codec.read_yaml("R1", (root / "answer.yaml").read_text()) == answer
    with pytest.raises(Reject):
        language.write(tmp_path / "duplicate", {"train": [row], "val": [row]})


@pytest.mark.parametrize("field", ["color", "kind", "floor", "window", "roof", "claim"])
def test_mismatch_rejected(pair, cfg, field):
    sample, scene = pair
    if field == "color":
        scene["colors"]["main"] = "#000000"
    if field == "kind":
        scene["c"]["material"] = "log"
    if field == "floor":
        scene["c"]["floors"] = 2
    if field == "roof":
        scene["c"]["roof"] = "gable"
    if field == "window":
        scene["walls"][0]["openings"].clear()
    if field == "claim":
        language.make(sample, scene, cfg)
        sample.texts[0].text = "Это совсем другой дом."
    with pytest.raises(Reject):
        language.make(sample, scene, cfg)


def test_no_exposed_finish_no_claim(pair, cfg):
    sample, scene = pair
    scene["metrics"]["finishes"]["exposedMain"] = 1e-14
    _, stats = language.make(sample, scene, cfg)
    assert "materials" not in stats["patch"]
    assert scene["colors"]["main"] not in stats["request"]
    assert stats["parser_unverified"] == 0


def test_unparsed_finish_and_distinct_phrasings(pair, cfg):
    sample, scene = pair
    main = next(m for m in sample.sheet.spec.materials if m.id == PaletteRole.MAIN)
    main.kind = scene["c"]["material"] = "metal"
    requests = set()
    for i in range(10):
        sample.id = f"example-{i}"
        sample.texts = []
        _, stats = language.make(sample, scene, cfg)
        assert stats["patch"]["materials"]["main"]["kind"] == "metal"
        assert "металл" in stats["request"] and stats["parser_unverified"] == 2
        requests.add(stats["request"])
    assert len(requests) >= 3


def test_color_only_for_unspecified_texture(pair, cfg):
    sample, scene = pair
    scene["c"]["material"] = "slats"
    main = next(m for m in sample.sheet.spec.materials if m.id == PaletteRole.MAIN)
    main.kind = "wood"
    _, stats = language.make(sample, scene, cfg)
    assert stats["patch"]["materials"]["main"] == {"color": scene["colors"]["main"]}
    assert "дерево" not in stats["request"]


def test_literal_rejects_mismatched_hex(pair, cfg, monkeypatch):
    sample, scene = pair
    request = language._request

    def changed(*args):
        return request(*args).replace(scene["colors"]["main"], "#000000")

    monkeypatch.setattr(language, "_request", changed)
    with pytest.raises(Reject, match="text_hex"):
        language.make(sample, scene, cfg)
