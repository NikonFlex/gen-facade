"""The registry must expose missing research and implementation, not invent coverage."""

import pytest

from tools.hybrid.fresh import evidence, library


def test_registry():
    rows = evidence.build()
    assert [r["id"] for r in rows] == [f"{i:02}" for i in range(1, 86)]
    sources = {c["id"] for c in library.literature()}
    assert sources == {s["id"] for row in rows for s in row["studies"]}
    assert all(r["condition"] and r["limit"] and r["next_measure"] for r in rows)
    assert rows[0]["studies"] == []
    assert rows[5]["studies"][0]["id"] == "RY08"
    assert all(r["state"] != "измерение" for r in rows if r["route"] == "люди")
    assert evidence.render(rows) == evidence.REPORT.read_text()


def test_inconsistent_rows():
    criteria = library.table(library.IJS / "criteria.tsv")
    routes = library.table(library.IJS / "routes.tsv")
    with pytest.raises(ValueError):
        evidence.check_links(criteria, routes[:-1])
    with pytest.raises(ValueError):
        evidence.check_links(criteria, routes + routes[:1])
    with pytest.raises(ValueError):
        evidence.check_links(criteria, [dict(routes[0], question="другое"), *routes[1:]])


def test_status_consistency():
    for state, module in [("измерени", "core"), ("пробел", "core"), ("измерение", "-")]:
        with pytest.raises(ValueError):
            evidence.validate_status({"state": state, "module": module})


def test_experiment_links():
    reports = [f"d{day}.md" for day in range(66, 86)]
    for name in [*reports, "evidence-status.tsv"]:
        assert evidence.REPORT.with_name(name).is_file()
