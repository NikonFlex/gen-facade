"""gf#855 — согласованность текста с проекцией студии и ответом шага 1."""

import json
import math

import pytest

from genfacade.metrics import prompt
from genfacade.schema import (
    BuildingType,
    Element,
    ElementClass,
    FacadeSheet,
    HouseSpec,
    Material,
    MaterialZone,
    PaletteRole,
    Roof,
    RoofKind,
    Sample,
    Side,
    SideFacade,
    Source,
    Split,
    ZoneRole,
)
from tools.hybrid.fresh.format33 import codec
from tools.hybrid.fresh.rich33 import language


@pytest.fixture
def pair():
    main = Material(id=PaletteRole.MAIN, kind="plaster", color="#4a4f54")
    spec = HouseSpec(
        building_type=BuildingType.COTTAGE, floors=1, floor_heights_m=[3.0],
        plinth_m=0.45, eaves_m=3.45, materials=[main],
        roof=Roof(kind=RoofKind.SHED, pitch_deg=math.degrees(math.atan(0.4))),
    )
    facades, walls = [], []
    for i, normal in enumerate([(0, -1), (-1, 0), (0, 1), (1, 0)]):
        length = 10 if i % 2 else 14
        side = Side(index=i, orientation=normal, length_m=length, has_entrance=i == 0)
        zone = MaterialZone.rect(ZoneRole.MAIN, main.id, (0, 0.45, length, 3.45))
        items = [Element(id=f"w{j}", cls=ElementClass.WINDOW, x_m=1 + j * 3, y_m=0.45,
                         w_m=2, h_m=2, floor=1) for j in range((3, 1, 4, 1)[i])]
        facades.append(SideFacade(side=side, zones=[zone], elements=items))
        walls.append({"openings": [{"kind": "window"} for _ in items]})
    sheet = FacadeSheet(spec=spec, facades=facades)
    sample = Sample(id="rich-example", source=Source.SYNTHETIC, split=Split.VAL, sheet=sheet)
    house = {
        "c": {"floors": 1, "roof": "shed", "material": main.kind},
        "walls": walls, "planes": [[0, 0.4, 3]], "colors": {"main": main.color},
        "metrics": {"finishes": {"exposedMain": 108, "exposed": 108, "zones": []}},
    }
    return sample, house


def test_language_export(pair, cfg, tmp_path):
    sample, house = pair
    result = language.export(sample, house, tmp_path, cfg)
    expected = {"floors": 1, "roof_kind": "shed", "materials": {"main": {"kind": "plaster"}}}
    assert result == {"request": language.REQUEST, "patch": expected, "claims": 4}
    assert (tmp_path / "request.txt").read_text().strip() == language.REQUEST
    evaluation = prompt.evaluate(language.REQUEST, sample.sheet, cfg)
    assert evaluation.score == evaluation.coverage == 1 and len(evaluation.results) == 4
    row = json.loads((tmp_path / "val.jsonl").read_text())
    assert row["id"] == sample.id and row["messages"][1]["content"] == language.REQUEST
    answer = json.loads(row["messages"][2]["content"])
    assert answer["patch"] == expected
    assert codec.read_yaml("R1", (tmp_path / "answer.yaml").read_text()) == answer
    assert codec.parse("R1", (tmp_path / "answer.txt").read_text()) == answer


@pytest.mark.parametrize("field", ["color", "kind", "area", "count", "svg", "slope"])
def test_mismatched_house_stops_before_writing(pair, cfg, tmp_path, field):
    sample, house = pair
    if field == "color":
        house["colors"]["main"] = "#4b4f54"
    elif field == "kind":
        house["c"]["material"] = "brick"
    elif field == "area":
        house["metrics"]["finishes"]["exposedMain"] = 0
    elif field == "count":
        house["walls"][0]["openings"].pop()
    elif field == "svg":
        sample.sheet.facades[0].elements.pop()
    elif field == "slope":
        house["planes"][0][1] = 0
    with pytest.raises(ValueError):
        language.export(sample, house, tmp_path, cfg)
    assert not list(tmp_path.iterdir())
