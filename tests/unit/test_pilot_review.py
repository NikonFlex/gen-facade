"""Сверка дополнения gf#679 по настоящим разметкам, без скачивания карточек."""

import json
from pathlib import Path

import pytest

from genfacade.datasets import manual
from genfacade.schema import Split

ROOT = Path("markup/stroim")


def example(number, cfg):
    marks = manual.read(ROOT / f"st-{number}.toml")
    sample, _ = manual.house(marks, cfg.data.manual)
    return marks, sample.model_copy(update={"split": Split.TRAIN})


def card(number):
    fields = dict(architecturalStyle=7, roofType=3, roofMaterial=11,
                  aerialPartFloors=1, facadeMaterial=12)
    return {"payload": {"id": number, "realization": fields}}


def test_source_and_conflict(cfg):
    from tools import pilot_review
    marks, sample = example(100804, cfg)
    report = pilot_review.review(sample, marks, card(100804))
    assert report["style"]["value"] == "barnhouse"
    assert report["style"]["confidence"] == "low"
    assert not sample.sheet.spec.style
    assert report["fields"]["roof"]["match"] is True
    assert report["fields"]["wall"]["match"] is False
    unknown = card(100804)
    unknown["payload"]["realization"].update(architecturalStyle=999, roofMaterial=0)
    report = pilot_review.review(sample, marks, unknown)
    assert report["style"]["value"] is None
    assert report["fields"]["cover"]["match"] is None
    assert report["style"]["confidence"] is None
    with pytest.raises(ValueError, match=sample.id):
        pilot_review.review(sample, marks, card(100805))


def test_openings_by_side_and_page(cfg):
    from tools import pilot_review
    marks, sample = example(53372, cfg)
    report = pilot_review.review(sample, marks, card(53372))
    lost = [r for r in report["openings"] if r["change"] == "lost"]
    assert len(lost) == 2 and all(r["page"] in (1, 2) for r in lost)
    assert sum(r["change"] == "resized" for r in report["openings"]) == 2
    assert all(len(r["box"]) == 4 for r in lost)


def test_edits_and_rejection(cfg):
    from genfacade.render.svg import sheet_svg
    from tools import pilot_edits
    _, sample = example(100804, cfg)
    changes = pilot_edits.operations(sample, cfg)
    assert len(changes) == len({v["kind"] for v in changes}) == 5
    before = sample.sheet
    window = changes[0]
    rendered = sheet_svg(pilot_edits.apply(before, window), cfg)
    assert rendered.count('class="mullion"') > sheet_svg(before, cfg).count('class="mullion"')
    assert (window["value"]["cols"], window["value"]["rows"]) == (2, 3)
    initial = before.model_dump()
    for change in changes:
        after = pilot_edits.apply(before, change)
        assert before.model_dump() == initial
        assert after != before
        assert pilot_edits.matches(before, after, change)
        assert not pilot_edits.matches(before, before, change)
        after.spec.eaves_m += 1
        assert not pilot_edits.matches(before, after, change)
    with pytest.raises(ValueError):
        pilot_edits.apply(before, changes[0] | {"value": changes[0]["before"]})


def test_entire_pilot(tmp_path, cfg):
    from tools import pilot_review
    from tools.pilot_tasks import generate
    paths = sorted(ROOT.glob("*.toml"))
    parts = manual.split_map(paths, cfg.data.manual)
    samples = []
    for path in paths:
        if parts[path.stem] is Split.TEST:
            continue
        sample, _ = manual.house(manual.read(path), cfg.data.manual)
        samples.append(sample.model_copy(update={"split": parts[path.stem]}))
    tasks = generate(samples)
    for name in {t["house_id"][3:] for t in tasks}:
        (tmp_path / f"{name}.json").write_text(json.dumps(card(int(name))))
    report = pilot_review.build(samples, tmp_path, cfg)
    assert len(report) == 20
    flagged = {r["id"] for r in report if r["quality"]["geometry"] == "review"}
    assert flagged == {"st-102359", "st-102483", "st-52873", "st-53372", "st-55191", "st-55409"}
    assert sum(bool(r["limitations"]["roof_gaps"]) for r in report) == 6
    assert all(r["quality"]["catalog"] == "review" for r in report)
    assert sum(len(r["lost_zones"]) for r in report) == 2
    assert [r["split"] for r in report].count(Split.VAL) == 5
    for row in report:
        base = next(t for t in tasks if t["id"] == row["paraphrase"]["base_task_id"])
        assert row["id"] == base["house_id"]
        assert row["paraphrase"]["origin"] == "paraphrase"
        assert row["paraphrase"]["text"] != base["input"]["text"]
        assert len(row["edits"]) == 5
        assert row["geometry_errors"] == [] or row["geometry_errors"][0]["message"]
        assert row["paraphrase"]["verified"] == ["floors", "roof"]
    assert {r["id"] for r in report if r["geometry_errors"]} == {
        "st-102359", "st-102483", "st-52873", "st-55191", "st-55409",
    }
    leaked = samples[0].model_copy(update={"split": Split.TEST})
    with pytest.raises(ValueError):
        pilot_review.build([*samples, leaked], tmp_path, cfg)
