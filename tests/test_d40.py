"""D40 — масштаб рисунков и совместимость со словарём D39."""

from xml.etree import ElementTree

from tools.hybrid.fresh import d39, d40


def test_repeats():
    base, _ = d39.catalog()
    added = d40.patterns()
    assert len(added) == 12 and not added.keys() & base.keys()
    assert len({v["title"] for v in added.values()}) == 12
    motifs = set()
    for key, item in added.items():
        tile = ElementTree.fromstring(item["svg"])
        assert tile.get("id") == f"hatch-{key}-{item['color'][1:]}"
        assert tile.get("patternUnits") == "userSpaceOnUse"
        assert [float(tile.get(k)) for k in ("width", "height")] == list(item["size"])
        assert list(map(int, tile.get("viewBox").split())) == [
            0,
            0,
            *(round(x * 1000) for x in item["size"]),
        ]
        assert item["model"] in base
        assert item["rough"] == base[item["model"]]["rough"]
        motifs.add(tuple(ElementTree.tostring(node) for node in tile[1:]))
    assert len(motifs) == 12
