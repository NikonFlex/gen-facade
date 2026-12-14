"""gf#629. Сравниваем исходные TOML с потребителями, включая текст, который видит модель."""

import tomllib
from pathlib import Path

from genfacade import edit
from genfacade.metrics.prompt import FLOOR_RU, ROOF_RU
from genfacade.models import step1_reference
from genfacade.models.step1_schema import (
    DoorKind,
    MaterialPatch,
    PorchPatch,
    Step1Patch,
    Step1Response,
    WallOp,
)
from genfacade.schema import RoofKind, Trim, WallDecorKind, WindowGrid
from genfacade.train.step1_corpus import SYSTEM_PROMPT, UNSUPPORTED_FEATURES


def config(name):
    path = Path(__file__).parents[2] / "genfacade" / "config" / f"{name}.toml"
    return tomllib.loads(path.read_text())


def test_labels_match_catalogues():
    labels = config("drawing")["labels"]
    derive = config("derive")
    for group in (*Trim, "door"):
        assert labels[group].keys() == derive[group].keys()
    assert labels["window_grid"].keys() == derive["muntin"].keys() == set(WindowGrid)
    assert labels["door"].keys() == set(DoorKind)
    assert labels["wall_decor"].keys() == set(WallDecorKind)
    assert labels["trim"].keys() == set(Trim)
    assert labels["kind"].keys() == config("library")["kinds"].keys()
    assert labels["roof"].keys() == set(RoofKind) == ROOF_RU.keys()
    assert labels["style"].keys() == config("styles")["styles"].keys()
    assert set(FLOOR_RU) == {1, 2, 3}


def test_prompts_match_step1():
    schema = Step1Response.model_json_schema()["$defs"]
    materials = set(config("library")["kinds"])
    assert step1_reference._VALID_MAT_KINDS == materials
    expected = {
        "style": set(config("styles")["styles"]),
        "roof_kind": set(schema["RoofKind"]["enum"]),
        "window_grid": set(schema["WindowGrid"]["enum"]),
        "door_kind": set(schema["DoorKind"]["enum"]),
        "wall_decor": set(schema["WallDecorKind"]["enum"]),
        "canopy": {"none", *config("derive")["canopy"]},
        "material kinds": materials,
    }
    for prompt in (SYSTEM_PROMPT, step1_reference.REFERENCE_PROMPT):
        lines = dict(
            line[2:].split(": ", 1) for line in prompt.splitlines() if line.startswith("- ")
        )
        for name, values in expected.items():
            assert set(lines[name].split("|")) == values


def test_matchers_cover_domain():
    words = config("models")["spec"]
    assert (
        {v for _, v in edit.STYLE_PATTERNS}
        == config("styles")["styles"].keys()
        == words["style_words"].keys()
    )
    assert {v for _, v in edit.ROOF_PATTERNS} == set(RoofKind) == words["roof_words"].keys()
    features = {label for label, *_ in UNSUPPORTED_FEATURES}
    assert len(features) == len(UNSUPPORTED_FEATURES) == len(edit.UNSUPPORTED_PATTERNS) == 30
    listed = SYSTEM_PROMPT.split("- unsupported features: ", 1)[1].splitlines()[0]
    assert set(listed.split("|")) == features
    assert {v for _, v in edit.UNSUPPORTED_PATTERNS} == features
    for label, ru, en in UNSUPPORTED_FEATURES:
        for phrase in (*ru, *en):
            assert edit._split_unsupported(phrase.lower())[0] == [label], phrase


def test_frozen_contract():
    for model in (WallOp, MaterialPatch, PorchPatch, Step1Patch, Step1Response):
        assert model.model_config.get("frozen")
        assert model.model_config["extra"] == "forbid"
