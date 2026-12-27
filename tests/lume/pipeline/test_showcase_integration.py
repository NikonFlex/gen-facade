"""gf#910. Поиск, паспорта реальных узлов и воспроизводимый выпуск CAD."""

import pytest


def test_showcase_style_teacher():
    from dataclasses import replace
    from hashlib import sha256

    from lume import contracts, data, metrics_core
    from lume.pipeline.corpus import _StyleTeacher, prepare

    recipe = data.Recipe(style_profile_id=21)
    case = data.synthesize_case(21, contracts.make_rng(21), metrics_core.total_flux_ulx, recipe)
    raw = case.inputs.model_dump_json().encode()
    pin = data.SourcePin(source_id="style", version="1", body_sha256=sha256(raw).hexdigest())
    (house,), _ = prepare([data.Record(data.Split.TRAIN, pin, lambda: raw)])
    compiled = house.compiled
    assert compiled.problem.certificates.z_minus > 0
    key, slot = next((k, s) for k, s in compiled.slots.items() if s.fixed is None)
    assert slot.pool[house.target[key]].shape is contracts.OpeningShape.ARCHED
    pool = tuple(reversed(slot.pool))
    shuffled = replace(slot, pool=pool)
    scores = _scores(_StyleTeacher, house, key, shuffled)
    assert scores[-1] == 0 and all(x == -float("inf") for x in scores[:-1])
    blocked = replace(shuffled, blocked=tuple(i >= len(pool) - 2 for i in range(len(pool))))
    assert _scores(_StyleTeacher, house, key, blocked)[0] == 0
    with pytest.raises(data.UncertifiedCase):
        _scores(_StyleTeacher, house, key, replace(slot, allowed=(False,) * len(pool)))


def _scores(teacher, house, key, slot):
    from dataclasses import replace

    compiled = replace(house.compiled, slots=house.compiled.slots | {key: slot})
    return teacher(house.condition, compiled).score_step({})[key]


@pytest.mark.slow
def test_showcase_gallery():
    from lume import contracts, data, metrics_core, pipeline

    gallery = pipeline.build_showcase_gallery()
    assert [h.style_profile_id for h in gallery] == list(range(1, 25))
    assert {h.rich_case.case.recipe.template for h in gallery} == set(data.Template)
    assert {h.roof_kind for h in gallery} == set(contracts.RoofKind)
    assert {h.terrain_mode for h in gallery} == set(contracts.TerrainMode)
    assert {h.yard_priority for h in gallery} == set(contracts.YardPriority) - {
        contracts.YardPriority.BALANCED
    }
    assert {(1, True), (1, False), (2, False)} <= {(h.full_storeys, h.has_attic) for h in gallery}
    for item in gallery:
        assert item.result.search_status is contracts.SearchStatus.COMPLETED
        assert 0 < item.result.z_minus <= item.z_plus_mask <= item.result.z_plus_max
        assert item.result.portfolio_sheet_ids == (item.sheet.sheet_id,)
        assert item.details.style_profile_id == item.style_profile_id
        assert item.details.roof_stacks_3d and item.rich_case.yard.features
        assert isinstance(item.metrics, metrics_core.FiveGroupMetricsReport)


def test_showcase_views():
    import json
    from xml.etree import ElementTree

    from lume import pipeline
    from lume.cad.model import Lighting

    for profile in (8, 21):
        item = pipeline.build_showcase_house(profile)
        assert item == pipeline.build_showcase_house(profile, seed=item.seed)
        day = pipeline.render_showcase_views(item)
        assert set(day) == {"facade.svg", "site_plan.svg", "mesh.glb"}
        glb = day["mesh.glb"]
        assert glb[:4] == b"glTF" and b"COLOR_0" in glb
        scene = json.loads(glb[20 : 20 + int.from_bytes(glb[12:16], "little")])
        assert {n["name"] for n in scene["nodes"]} <= item.passports.keys()
        for name in ("facade.svg", "site_plan.svg"):
            nodes = ElementTree.fromstring(day[name]).findall(".//*[@data-element-id]")
            assert nodes and {n.attrib["data-element-id"] for n in nodes} <= item.passports.keys()
        assert any(p.flux_ulx for p in item.passports.values())
        assert any(p.catalog_item_id for p in item.passports.values())
        assert all(p.hex_color.startswith("#") and p.oklch_text for p in item.passports.values())
        assert pipeline.render_showcase_views(item, Lighting.NIGHT)["mesh.glb"] != glb


def test_showcase_bundle(tmp_path):
    from lume import pipeline
    from lume.cad.model import Lighting

    item = pipeline.build_showcase_house(15)
    manifest = pipeline.export_showcase_bundle(item, tmp_path, Lighting.EVENING)
    assert set(manifest.artifacts) == {
        "facade.svg",
        "site_plan.svg",
        "mesh.glb",
        "ar_sheet.pdf",
        "model.ifc",
        "drawing.dxf",
        "mesh.obj",
        "schedule.csv",
        "openings_instances.json",
        "genplan3d_exchange.json",
    }
    for name, payload in pipeline.render_showcase_views(item, Lighting.EVENING).items():
        assert (tmp_path / name).read_bytes() == payload
    assert (tmp_path / "ar_sheet.pdf").read_bytes().startswith(b"%PDF")


@pytest.mark.slow
def test_showcase_portfolio(tmp_path):
    from pathlib import Path

    from test_lume_pipeline_generation import _run

    from lume import compiler, contracts, data, metrics_core
    from lume.cad.model import Lighting

    rich = data.synthesize_rich_house(5, contracts.make_rng(5), metrics_core.total_flux_ulx)
    options = compiler.SheetOptions(roof_stacks=rich.roof_stacks, stack_bases=rich.stack_bases)
    args = dict(
        yard=rich.yard,
        lighting_mode=Lighting.EVENING,
        sheet_options=options,
        k=1,
        font_bytes=Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf").read_bytes(),
    )
    run = _run(export_dir=tmp_path / "a", **args)
    replay = _run(export_dir=tmp_path / "b", **args)
    assert run.trace_bytes == replay.trace_bytes
    assert 0 < run.result.z_minus <= run.z_plus_mask <= run.result.z_plus_max
    (solution,) = run.solutions
    assert solution.details.roof_stacks_3d and solution.sheet.roof_stacks == rich.roof_stacks
    folder = tmp_path / "a" / solution.sheet.sheet_id
    assert b"yard:" in (folder / "mesh.glb").read_bytes()
    assert b"stack:" in (folder / "facade.svg").read_bytes()
    assert (folder / "site_plan.svg").is_file()
    for path in folder.iterdir():
        assert path.read_bytes() == (tmp_path / "b" / folder.name / path.name).read_bytes()


def test_showcase_refuses_uncertified(monkeypatch):
    from lume import data, inference, pipeline

    monkeypatch.setattr(inference, "search_trajectories", _cancel)
    with pytest.raises(data.UncertifiedCase):
        pipeline.build_showcase_house(4)


def _cancel(provider, rng, options, problem):
    from lume import inference

    return inference.SearchOutcome(
        inference.Decision.BUDGET_EXHAUSTED, problem.certificates, None, (), ()
    )
