"""gf#825. Контракт и контрпримеры к docs/hybrid/gf21/evidence.md."""

import pytest

from tools.hybrid.fresh import evidence21


@pytest.fixture
def book():
    return evidence21.load()


def test_snapshot(book):
    report = evidence21.validate(book)
    assert report["inventory"] == {"A": 74, "N": 80, "P": 27, "V": 10, "L": 6}
    assert sum(row["total"] for row in report["priorities"].values()) == 183
    assert 100 <= report["questions"] <= 150
    assert report["unmapped"] > 0


@pytest.mark.parametrize("table", ["inventory", "program", "questions", "sources"])
def test_duplicate(book, table):
    book[table].append(book[table][0].copy())
    with pytest.raises(ValueError, match="duplicate"):
        evidence21.validate(book)


@pytest.mark.parametrize("table", ["inventory", "program", "questions"])
def test_missing(book, table):
    del book[table][4]
    with pytest.raises(ValueError):
        evidence21.validate(book)


@pytest.mark.parametrize(
    "table,key",
    [
        ("program", "source"),
        ("program", "question"),
        ("program", "inventory"),
        ("sources", "anchor"),
        ("questions", "code"),
        ("questions", "deny"),
    ],
)
def test_lost_reference(book, table, key):
    book[table][0][key] = "99999"
    with pytest.raises(ValueError):
        evidence21.validate(book)


def test_preserve_snapshot(book):
    book["inventory"][0]["status"] = "A"
    with pytest.raises(ValueError):
        evidence21.validate(book)


def test_scope_and_parameters(book):
    rows = evidence21.index(book)
    assert rows["inventory"][1]["program"] == [1, 2, 3, 4]
    assert len(rows["program"][37]["inventory"]) > 1
    assert rows["inventory"][197]["program"] == []
    # Mérimée PA00098441 подтверждает вид фасада, _braces даёт только аналогию.
    assert rows["program"][4]["basis"] == "direct_source"
    assert rows["inventory"][1]["related"] == [4]
    assert rows["inventory"][1]["variants"] == [1, 2, 3]
    assert rows["program"][37]["parameters"]["width_m"] == 0.1
    assert rows["program"][46]["parameters"]["share"] == 0.5
    assert rows["program"][52]["parameters"]["rays"] == 3
    assert rows["program"][175]["studio"] == "?"
    assert all(row["acceptance"] == "unknown" for row in rows["program"].values())


def test_compatibility(book):
    matrix = evidence21.index(book)["matrix"]
    assert matrix[45][46] == matrix[46][45] == "alternative"
    assert matrix[22][52] == "candidate_pair"
    assert matrix[1][183] == "unknown"


def test_examples(book):
    result = evidence21.index(book)
    for question in result["questions"].values():
        assert question["example"] != question["counterexample"]
        assert question["test"] in result["sources"]
    assert result["program"][133]["samples"]["creek"]["height_mm"] == 235
    assert result["program"][135]["samples"]["appear"]["width_mm"] == 84


def test_geometry(book):
    result = evidence21.geometry(evidence21.index(book)["program"])
    assert result["arch_radius_m"] == 0.6
    assert result["circle_possible"] is False
    assert result["casing_fits"] == [True, False]
    assert result["shutter_pair_fits"] == [True, False]
    assert result["lamella_spacing_m"] == pytest.approx(0.04445)
    assert result["drawing_step_m"] == 0.06
    assert result["lighting_pair_fits"] == [True, False]


def test_task_drift(book):
    book["program"][0]["priority"] = "P2"
    with pytest.raises(ValueError):
        evidence21.validate(book)


def test_lost_sample(book):
    book["parameters"]["samples"][0]["source"] = "missing"
    with pytest.raises(ValueError):
        evidence21.validate(book)


def test_reverse_gap(book):
    assert all(r["program"] or r["gap"] for r in evidence21.index(book)["inventory"].values())
    book["coverage"][0]["variants"] = "1,2"
    with pytest.raises(ValueError):
        evidence21.validate(book)


def test_d39_schema(book):
    assert evidence21.validate(book)["d39_enums"] == 14


def test_lost_public_source(book):
    row = next(r for r in book["sources"] if r["id"] == "merimee")
    row["path"] = "https://example.invalid/lost"
    with pytest.raises(ValueError):
        evidence21.validate(book)


def test_series(book):
    result = evidence21.index(book)
    assert result["program"][4]["question"] == "Q003"
    assert result["questions"]["Q003"]["program"] == [3, 4]
    assert result["program"][71]["source"] == "USPS"
    assert result["program"][181]["source"] == "ifcAntenna"
    assert result["program"][177]["samples"]["outdoor"]["height_mm"] == 550
    assert result["report"]["accepted_21"] is None


def test_limits(book):
    result = evidence21.index(book)
    for row in result["questions"].values():
        limits = result["limits"][row["topic"]]
        assert limits["geometry_reject"] != limits["hypothesis"]
        assert limits["needed"] and limits["perception_limit"]


def test_reject_unverified_claim(book):
    book["program"][0]["studio"] = "caseTest"
    with pytest.raises(ValueError):
        evidence21.validate(book)


def test_data_origins(book):
    result = evidence21.index(book)
    for priority in result["report"]["priorities"].values():
        assert priority["direct_source"] == priority["direct_local"] + priority["direct_public"]
    assert result["questions"]["Q016"]["numeric_test"] == "geometryTest"
    assert result["questions"]["Q016"]["numeric_code"] == "geometry"
    assert result["program"][4]["rules"] == "?"
    assert result["report"]["stages"]["studio"] == 2


def test_studio_samples(book):
    sample = next(x for x in book["parameters"]["samples"] if x["source"] == "fan20")
    sample["values"]["cut_ratio"] = 0.1
    with pytest.raises(ValueError):
        evidence21.validate(book)


def test_baseline_link(book):
    book["questions"][0]["baseline_test"] = "missing"
    with pytest.raises(ValueError):
        evidence21.validate(book)
