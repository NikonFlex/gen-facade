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
    reports = [f"d{day}.md" for day in range(66, 99)]
    for name in [*reports, "evidence-status.tsv", "d98-primary.tsv"]:
        assert evidence.REPORT.with_name(name).is_file()


def test_original_sources():
    rows = evidence.build()
    for r in rows:
        assert r["basis"]
        assert any(c["links"] for c in r["studies"] + r["extra"]) or r["id"] == "79"
    assert "PlanG_36x24.pdf#page=4" in rows[78]["basis"]
    for code, links in [(13, {"I1", "B1", "U2"}), (41, {"V01", "X3"}), (55, {"RY15"})]:
        r = rows[code - 1]
        assert links <= {c["id"] for c in r["extra"]}


def test_trial_per_module():
    for row in evidence.build():
        if row["module"] != "-":
            assert "Опыт D" in evidence.implementation(row)


def test_split_implementation_links():
    rows = evidence.build()
    for i, part in [(63, "ridge-lock"), (66, "join-demo"), (75, "shortlist")]:
        assert f"synthetic-{part}.test.mjs" in evidence.implementation(rows[i - 1])
    assert evidence.TEST.keys() == evidence.EXPERIMENTS.keys()


def test_primary_evidence():
    rows = evidence.build()
    for r in rows:
        assert r["locator"] and r["observation"] and r["transfer"]
        assert r["primary_url"].startswith("https://")
        if r["primary"] != "PlanG":
            assert r["primary"] in {s["id"] for s in r["studies"] + r["extra"]}
    assert "A1" in rows[78]["locator"]


def test_wrong_source():
    row = evidence.build()[0]
    for patch in ({"id": "02"}, {"primary": "PlanG"}, {"locator": " "}, {"primary": "RY15"}):
        with pytest.raises(ValueError):
            evidence.primary_source(row, {**row, **patch})


def test_primary_pages():
    rows = evidence.build()
    for i, page in [(7, 10), (10, 6), (17, 10), (25, 16), (26, 55), (27, 4), (81, 27)]:
        assert rows[i - 1]["primary_url"].endswith(f"#page={page}")


def test_primary_role():
    rows = evidence.build()
    for r in rows:
        key = r["primary"]
        direct = key in {c["id"] for c in r["studies"]}
        label = "Карточка вопроса" if direct else "Дополнительный контекст"
        if key == "PlanG":
            label = "Чертёж"
        assert label + " · [Источник " + key + "]" in "\n".join(evidence.card(r))
