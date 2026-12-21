"""GenFacade 2.0. Batch contract using the actual project catalog."""

import json
import shutil
import subprocess
from pathlib import Path
from xml.etree import ElementTree

import pytest

from tools.hybrid.fresh import synthetic


@pytest.fixture
def batch(tmp_path):
    if not shutil.which("node"):
        pytest.skip("Node is required for the synthetic generator")
    lib = synthetic.catalog(synthetic.SRC / "library.json")
    catalog = tmp_path / "catalog.json"
    catalog.write_text(json.dumps(lib))

    def run(folder, values, n=1, mode="layout"):
        settings = tmp_path / "config.json"
        settings.write_text(json.dumps(values))
        target = tmp_path / folder
        args = ["node", synthetic.SRC / "batch.mjs", catalog, target, settings, str(n), mode]
        return subprocess.run(args, capture_output=True, check=False)  # noqa: S603 - local fixture

    return run


def load(path: Path):
    return json.loads(path.read_text())


def test_settings_repeat(batch, tmp_path):
    settings = {"seed": 999999, "material": "third", "colors": {"main": "#bad123"}}
    assert batch("a", settings, 2).returncode == 0
    home = tmp_path / "a/house-999999.json"
    assert (tmp_path / "a/house-0.svg").exists()
    assert batch("b", load(home.with_suffix(".settings.json"))).returncode == 0
    assert (tmp_path / "b" / home.name).read_bytes() == home.read_bytes()
    drawing = home.with_suffix(".svg")
    assert "#bad123" in drawing.read_text()
    assert len(ElementTree.parse(drawing).findall(".//{*}text")) == len(load(home)["walls"])
    assert batch("a", {}).returncode != 0
    assert batch("fixed", {"fixed": [w["openings"] for w in load(home)["walls"]]}, 2).returncode


@pytest.mark.parametrize(
    "bad", [{"theme": 999}, {"material": "missing"}, {"colors": {"main": "<"}}]
)
def test_bad_request_leaves_no_folder(batch, tmp_path, bad):
    assert batch("bad", bad).returncode
    assert not (tmp_path / "bad").exists()
    assert not list(tmp_path.glob(".batch-*"))


def test_mix(batch, tmp_path):
    assert batch("mixed", {}, 16, "mix").returncode == 0
    records = load(tmp_path / "mixed/manifest.json")
    assert len(records) == 16
    assert len({r["plan"] for r in records}) > 1
    assert all("reasons" in r for r in records)


def test_family_separation(batch, tmp_path):
    for mode in ("mix", "holdout"):
        assert batch(mode, {}, 20, mode).returncode == 0
        records = load(tmp_path / mode / "manifest.json")
        assert all((r["plan"] == "court") == (mode == "holdout") for r in records)


def test_corner_room(batch, tmp_path):
    settings = synthetic.catalog(synthetic.SRC / "library.json")["roomExample"]
    assert batch("corner", settings, 2).returncode == 0
    for home in (tmp_path / "corner").glob("house-*.svg"):
        data = load(home.with_suffix(".json"))
        room = data["metrics"]["rooms"][0]
        assert len(room["zones"]) == 2
        assert room["glassToFloor"] == pytest.approx(room["glassArea"] / 20)
        assert room["crossWallSpan"] == pytest.approx(0.95)
        assert data["c"]["rooms"] == settings["rooms"]
    assert len(list((tmp_path / "corner").glob("house-*.svg"))) == 2


def test_wings_export(batch, tmp_path):
    settings = synthetic.catalog(synthetic.SRC / "library.json")["wingExample"]
    assert batch("wings", settings).returncode == 0
    file = tmp_path / "wings/house-23.svg"
    data = load(file.with_suffix(".json"))
    assert [s["area"] for s in data["storeys"]] == [167.5, 108]
    assert len(data["blocks"]) == 2
    assert len(ElementTree.parse(file).findall(".//{*}text")) == len(data["walls"]) == 10
    assert "Крыло 2" in file.read_text()
    assert batch("again", data["c"]).returncode == 0
    assert file.read_bytes() == (tmp_path / "again" / file.name).read_bytes()


def test_deck_batch(batch, tmp_path):
    settings = synthetic.catalog(synthetic.SRC / "library.json")["deckExample"]
    assert batch("decks", settings).returncode == 0
    file = tmp_path / "decks/house-23.svg"
    data = load(file.with_suffix(".json"))
    rows = data["metrics"]["decks"]
    assert [r["area"] for r in rows] == pytest.approx([2, 15, 7.2])
    assert rows[1]["room"] == "Столовая"
    keys = {g.get("data-deck") for g in ElementTree.parse(file).iter() if "data-deck" in g.attrib}
    assert keys == {"0", "1", "2"}
    assert batch("decks-copy", data["c"]).returncode == 0
    assert file.read_bytes() == (tmp_path / "decks-copy" / file.name).read_bytes()


def test_finish_catalog(batch, tmp_path):
    settings = {"finish": "base", "secondary": "slats", "material": "slats"}
    assert batch("finish", settings).returncode == 0
    data = load(tmp_path / "finish/house-23.json")
    assert len(data["metrics"]["finishes"]["zones"]) == len(data["walls"])
    assert batch("reload", data["c"]).returncode == 0
    xml = ElementTree.parse(tmp_path / "finish/house-23.svg")
    ids = [node.get("id") for node in xml.findall(".//{*}pattern")]
    assert len(set(ids)) == len(ids) == 2


def test_detail_export(batch, tmp_path):
    settings = synthetic.catalog(synthetic.SRC / "library.json")["detailExample"]
    assert batch("details", settings).returncode == 0
    file = tmp_path / "details/house-23.svg"
    details = load(file.with_suffix(".json"))["metrics"]["details"]
    parts = [p for w in details for item in w["items"] for p in item["parts"]]
    shapes = ElementTree.parse(file).findall(".//*[@data-detail]")
    assert {"head", "jamb", "sill", "frame", "mullion", "transom"} == {p["layer"] for p in parts}
    for node, p in zip(shapes, parts, strict=True):
        assert node.get("data-detail") == p["layer"]
        for key in ("x", "width", "height"):
            assert float(node[0].get(key)) == p[key]
        assert float(node[0].get("y")) == pytest.approx(-p["y"] - p["height"])


def test_lines_export(batch, tmp_path):
    settings = synthetic.catalog(synthetic.SRC / "library.json")["detailExample"]
    assert batch("lines", dict(settings, lineStudy={"wall": 0})).returncode == 0
    file = tmp_path / "lines/house-23.json"
    lines = load(file)["metrics"]["lines"]
    assert lines["boxes"][0]["delta"]["hatch"] > 0
    svg = ElementTree.parse(file.with_suffix(".lines.svg"))
    assert svg.find(".//*[@data-layer='hatch']") is not None


def test_roof_view_export(batch, tmp_path):
    camera = {"azimuth": 90, "elevation": 0}
    assert batch("roof", {"plan": "bar", "fold": 0.5, "roofView": camera}).returncode == 0
    file = tmp_path / "roof/house-23.json"
    metrics = load(file)["metrics"]
    assert metrics["roofSection"]["folded"]
    assert metrics["roofView"]["roof"] == pytest.approx(16)
    root = ElementTree.parse(file.with_suffix(".roof.svg"))
    assert root.find(".//*[@data-face='roof']") is not None


def test_roof_material_limit(batch, tmp_path):
    band = dict(wall=0, from_=5, to=7, bottom=7.7, top=8, role="accent", material="brick")
    band["from"] = band.pop("from_")
    camera = {"azimuth": 90, "elevation": 0, "target": 0}
    assert batch("fit", dict(plan="bar", bands=[band], roofView=camera)).returncode == 0
    data = load(tmp_path / "fit/house-23.json")
    assert data["c"]["rise"] == 1.4
    search = data["metrics"]["roofView"]["search"]
    rejected = [v for v in search["candidates"] if "reason" in v]
    assert len(rejected) == 5
    assert all("видимой части" in v["reason"] for v in rejected)


def test_approach_export(batch, tmp_path):
    site = dict(gate=6, gateWidth=2, width=1, depth=9, obstacles=[[5, 5, 7, 6, 2]])
    assert batch("path", {"plan": "bar", "site": site}).returncode == 0
    file = tmp_path / "path/house-23.json"
    route = load(file)["metrics"]["approach"]
    plan = ElementTree.parse(file.with_suffix(".site.svg"))
    assert len(plan.findall(".//*[@data-paving]")) == len(route["paving"])
    points = plan.find(".//*[@id='route']").get("points")
    assert [[float(x) for x in p.split(",")] for p in points.split()] == route["path"]
    assert route["length"] > 9


def test_sun_hours(batch, tmp_path):
    settings = synthetic.catalog(synthetic.SRC / "library.json")["shadeExample"]
    assert batch("sun", settings).returncode == 0
    file = tmp_path / "sun/house-23.json"
    h = load(file)
    for i, t in enumerate(h["metrics"]["shade"]["hours"]):
        assert t["hour"] == settings["sunStudy"]["hours"][i]
        root = ElementTree.parse(file.with_suffix(f".shade-{i}.svg"))
        if t["glass"]["delta"] > 0:
            assert root.find(".//*[@data-light='added']") is not None


def test_veranda_sheet(batch, tmp_path):
    settings = synthetic.catalog(synthetic.SRC / "library.json")["verandaExample"]
    assert batch("bridge", settings).returncode == 0
    file = tmp_path / "bridge/house-23.svg"
    h = load(file.with_suffix(".json"))
    assert h["metrics"]["links"][0]["without"] == 2
    parts = sum(p["deck"] == 1 for p in h["platforms"])
    drawn = sum(g.get("data-deck") == "1" for g in ElementTree.parse(file).iter())
    assert drawn == 2 * parts


def test_sightline_export(batch, tmp_path):
    settings = synthetic.catalog(synthetic.SRC / "library.json")["sightExample"]
    assert batch("axes", settings).returncode == 0
    file = tmp_path / "axes/house-23.json"
    r = load(file)["metrics"]["sightlines"]
    plan = ElementTree.parse(file.with_suffix(".axes.svg"))
    assert r["clear"] == 1
    assert {line.get("data-axis") for line in plan.findall(".//*[@data-axis]")} == {
        "clear",
        "wall",
        "height",
    }


def test_plot_batch(batch, tmp_path):
    settings = synthetic.catalog(synthetic.SRC / "library.json")["plotExample"]
    assert batch("corner", settings).returncode == 0
    file = tmp_path / "corner/house-23.json"
    h = load(file)
    plot = ElementTree.parse(file.with_suffix(".plot.svg"))
    assert {edge.get("data-street") for edge in plot.findall(".//*[@data-street]")} == set(
        h["metrics"]["plot"]["streets"]
    )
    assert plot.find(".//*[@id='north']") is not None


def test_sash_batch(batch, tmp_path):
    settings = synthetic.catalog(synthetic.SRC / "library.json")["operableExample"]
    assert batch("sash", settings).returncode == 0
    file = tmp_path / "sash/house-23.json"
    report = load(file)["metrics"]["operable"]
    marks = ElementTree.parse(file.with_suffix(".svg")).findall(".//*[@data-sash]")
    cells = [c for w in report["walls"] for o in w for c in o["cells"]]
    assert [m.get("data-sash") for m in marks] == [c["mode"] for c in cells]
    assert report["inversions"] == 1


def test_view_batch(batch, tmp_path):
    settings = synthetic.catalog(synthetic.SRC / "library.json")["viewExample"]
    assert batch("visibility", settings).returncode == 0
    file = tmp_path / "visibility/house-23.json"
    r = load(file)["metrics"]["views"]
    drawing = ElementTree.parse(file.with_suffix(".views.svg"))
    assert len(drawing.findall(".//{*}rect")) == r["deck"]["total"]
    assert len(drawing.findall(".//{*}circle")) == r["street"]["total"] + 1


def test_screens_batch(batch, tmp_path):
    settings = synthetic.catalog(synthetic.SRC / "library.json")["screenExample"]
    assert batch("screens", settings).returncode == 0
    file = tmp_path / "screens/house-23.json"
    h = load(file)
    seat = h["metrics"]["views"]["seat"]
    assert (seat["clear"], seat["without"]) == (8, 11)
    assert h["metrics"]["screens"][0]["kind"] == "extension"
    svg = ElementTree.parse(file.with_suffix(".views.svg"))
    panel = svg.find(".//*[@data-screen='left']")
    assert float(panel.get("height")) == settings["screens"][0]["far"]


def test_boundary_batch(batch, tmp_path):
    settings = synthetic.catalog(synthetic.SRC / "library.json")["boundaryExample"]
    assert batch("corner-rhythm", settings).returncode == 0
    house = load(tmp_path / "corner-rhythm/house-23.json")
    first = house["metrics"]["boundaries"][0]
    assert len(first) == len(house["storeys"][0]["pts"])
    rear = next(row for row in first if row["wall"] == 2)
    assert [s["excess"] for s in rear["steps"] if s["kind"] == "room"] == [1]


def test_spacing_batch(batch, tmp_path):
    settings = synthetic.catalog(synthetic.SRC / "library.json")["spacingExample"]
    settings["spacing"]["mode"] = "rooms"
    assert batch("spacing", settings).returncode == 0
    house = load(tmp_path / "spacing/house-23.json")
    report = house["metrics"]["spacing"]
    assert report["selected"] == "rooms"
    assert len(report["rooms"]["grids"]) == 2
    windows = house["walls"][report["index"]]["openings"]
    assert sorted(o["u"] for o in windows if o["b"] < 3.2) == report["rooms"]["axes"]


def test_local_trim_batch(batch, tmp_path):
    settings = synthetic.catalog(synthetic.SRC / "library.json")["trimExample"]
    assert batch("plain", settings).returncode == 0
    base = load(tmp_path / "plain/house-23.json")
    fixed = [w["openings"] for w in base["walls"]]
    settings.update(fixed=fixed, casing="crown", casingFit={"scope": "window"})
    assert batch("trim", settings).returncode == 0
    path = tmp_path / "trim/house-23.json"
    h = load(path)
    fit = h["metrics"]["casingFit"]
    assert fit["changed"] == 2
    assert h["walls"] == base["walls"]
    assert h["metrics"]["glassArea"] == base["metrics"]["glassArea"]
    svg = ElementTree.parse(path.with_suffix(".svg"))
    assert len(svg.findall(".//*[@data-detail='head']")) == len(fit["items"]) - 2
    assert batch("again", load(path.with_suffix(".settings.json"))).returncode == 0
    assert (tmp_path / "again/house-23.json").read_bytes() == path.read_bytes()


def test_daylight_batch(batch, tmp_path):
    settings = synthetic.catalog(synthetic.SRC / "library.json")["lightExample"]
    settings["canopy"] = True
    settings["lightGoal"] = {
        "minimum": {"Гостиная": 20, "Кухня": 125, "Центр": 10},
        "ratios": [1, 0.6, 0.4],
    }
    assert batch("light", settings).returncode == 0
    file = tmp_path / "light/house-23.json"
    h = load(file)
    assert h["c"]["coverRatio"] == 0.6
    report = h["metrics"]["daylight"]
    dots = ElementTree.parse(file.with_suffix(".light.svg")).findall(".//*[@data-lux]")
    assert [float(p.get("data-lux")) for p in dots] == [p["lux"] for p in report["points"]]
    assert batch("repeat", load(file.with_suffix(".settings.json"))).returncode == 0
    assert (tmp_path / "repeat/house-23.json").read_bytes() == file.read_bytes()


def test_recess_batch(batch, tmp_path):
    settings = synthetic.catalog(synthetic.SRC / "library.json")["recessExample"]
    assert batch("court", settings).returncode == 0
    file = tmp_path / "court/house-23.json"
    h = load(file)
    first, second = h["metrics"]["recesses"]
    assert first["items"][0]["covered"] == pytest.approx(5.28)
    assert second["items"][0]["covered"] == 0
    for floor, doors in [(1, 2), (2, 0)]:
        image = ElementTree.parse(file.with_suffix(f".recess-{floor}.svg"))
        assert len(image.findall(".//*[@fill='#1756ab']")) == doors
    assert batch("copy", load(file.with_suffix(".settings.json"))).returncode == 0
    assert file.read_bytes() == (tmp_path / "copy/house-23.json").read_bytes()


def test_independent_storeys_export(batch, tmp_path):
    upper = [[2, 0], [14, 0], [14, 9], [2, 9]]
    settings = {"plan": "bar", "depth": 9, "deck": "none", "grade": 0, "upper": upper, "seed": 851}
    result = batch("shift", settings)
    assert result.returncode == 0, result.stderr
    home = tmp_path / "shift/house-851.json"
    h = load(home)
    assert [s["area"] for s in h["storeys"]] == [108, 108]
    assert h["interface26"]["overlap"] == 90
    assert h["interface26"]["step"] == h["interface26"]["overhang"] == 18
    assert load(home.with_suffix(".settings.json"))["upper"] == upper
    svg = ElementTree.parse(home.with_suffix(".svg"))
    assert [p.get("data-plan26") for p in svg.findall(".//*[@data-plan26]")] == ["1", "2"]
    assert len(svg.findall(".//*[@data-opening26]")) == sum(len(w["openings"]) for w in h["walls"])
