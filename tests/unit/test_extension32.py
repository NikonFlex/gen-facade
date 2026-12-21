"""gf#854 · Проверка переноса на зарегистрированном внешнем проекте."""

import csv
import hashlib
from pathlib import Path

import pytest

from tools.hybrid.fresh import extension32

DOCS = Path(__file__).resolve().parents[2] / "docs/hybrid/gf32"


def table(name, separator):
    with (DOCS / name).open() as source:
        return list(csv.DictReader(source, delimiter=separator))


def test_osborne_masks():
    rows = table("osborne.tsv", "\t")
    main = extension32.target(rows, strict=True)
    full = extension32.target(rows, strict=False)
    assert main["counts"] == [25, 25, 23]
    assert full["counts"] == [30, 30, 28]
    assert main["metres"] == pytest.approx([0.762, 1.524, 0.9144])


@pytest.mark.parametrize(
    "change",
    [
        {"train": "true"},
        {"scope": "public"},
        {"family": "KIT-FZK"},
        {"kind": "door"},
        {"width_mm": "0.762"},
        {"id": "AF02"},
        {"level": "2"},
        {"count": "2"},
    ],
)
def test_bad_row(change):
    rows = table("osborne.tsv", "\t")
    rows[0].update(change)
    with pytest.raises(ValueError):
        extension32.target(rows, strict=True)


def test_never_impute_conflict():
    rows = table("osborne.tsv", "\t")
    sink = next(r for r in rows if "sill_conflict" in r["flags"])
    sink.update(sill_in="42", sill_mm="1066.8")
    with pytest.raises(ValueError):
        extension32.target(rows, strict=False)


def test_frozen_selection():
    rows = table("attempts.csv", ",")
    groups = extension32.selection(rows)
    assert len(groups) == 5
    assert groups["base"][1] == (37, 47, 93, 95, 89)
    assert all(len(group) == 24 for group in groups.values())
    rows[0]["attempts"] = "37 47 93 95 95"
    with pytest.raises(ValueError):
        extension32.selection(rows)


def test_error_and_spread():
    rows = [[1, 2, 1]] * 4 + [[1, 3, 1]]
    item = extension32.profile(rows, [1, 2, 1])
    assert item["error"] == pytest.approx(1 / 15)
    assert item["spread"] == pytest.approx(1 / 3)
    assert item["errors"] == pytest.approx([0, 0.2, 0])


def test_standalone_windows():
    rows = table("osborne.tsv", "\t")
    single = extension32.target(rows, strict=True, single=True)
    assert single["counts"] == [11] * 3
    assert single["metres"] == pytest.approx([0.762, 1.524, 0.9144])


def test_registry_and_history():
    projects = extension32.registry()["projects"]
    assert len(projects) == 4
    historic = [p for p in projects.values() if p["stratum"] == "measured_historic"]
    assert sorted(p["count"] for p in historic) == [14, 17, 27]
    assert all(not p["train"] and p["comparison"] == "counts_only" for p in historic)


def test_integrity_of_sources(tmp_path, monkeypatch):

    folder = tmp_path / "demo"
    folder.mkdir()
    doc = folder / "test"
    doc.write_bytes(b"one")
    monkeypatch.setattr(extension32, "DOCS", tmp_path)
    digest = hashlib.sha256(doc.read_bytes()).hexdigest()
    (tmp_path / "originals.sha256").write_text(f"{digest}  demo/test\n")
    projects = {"x": {"folder": "demo", "files": 1}}
    extension32.check_sources(tmp_path, projects)
    doc.write_bytes(b"two")
    with pytest.raises(ValueError):
        extension32.check_sources(tmp_path, projects)


def test_reversal_without_width():
    base = extension32.profile([[3, 1, 1]] * 5, [1, 1, 1])
    other = extension32.profile([[1, 2, 1]] * 5, [1, 1, 1])
    result = extension32.summarize([other], [base])
    assert result["better"] == result["vertical_counts"]["worse"] == 1


def test_reject_unknown_selection_method():
    rows = table("attempts.csv", ",")
    rows[1]["method"] = "bad"
    with pytest.raises(ValueError):
        extension32.selection(rows)
