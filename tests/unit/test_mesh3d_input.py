"""3D-модель на входе (gf#393): OBJ → Plan → шаги 3–6 → текстурированный OBJ.

Три дома: прямоугольный коттедж, двухэтажный дом со щипцовой крышей и Г-образный. Контур, стороны и
карниз снимаются с меша, стены раскладывает стаб шага 4 (прямоугольный) или генератор синтетики (у
него окна и на доме без проёмов в плане). На выходе — лист фасадов и `.obj`/`.mtl` с текстурами.
"""

import random
from pathlib import Path

import pytest

from genfacade import config, pipeline
from genfacade.datasets.synthetic import build, plan, sizes
from genfacade.datasets.synthetic.house import house
from genfacade.models import stub
from genfacade.plan import mesh3d
from genfacade.render.obj_export import MeshSource, apply_facades_to_obj
from genfacade.schema import FacadeSheet, Mode, Opening, OpeningKind, signed_area


def _write_obj(path: Path, vertices: list[tuple[float, float, float]],
               faces: list[tuple[int, ...]]) -> Path:
    """OBJ руками: вершины и грани, многоугольники как есть (веер — в разборе)."""
    lines = [f"v {x:.6f} {y:.6f} {z:.6f}" for x, y, z in vertices]
    lines += [f"f {' '.join(str(i) for i in face)}" for face in faces]
    path.write_text("\n".join(lines) + "\n")
    return path


BOX_FACES = [(1, 2, 3, 4), (5, 8, 7, 6), (1, 5, 6, 2),
             (2, 6, 7, 3), (3, 7, 8, 4), (4, 8, 5, 1)]


def _box(path: Path) -> Path:
    """Коттедж 10 × 5 × 3,25 м, Y вверх, стены без проёмов."""
    x, y, z = 10.0, 3.25, 5.0
    vertices = [(0, 0, 0), (x, 0, 0), (x, 0, z), (0, 0, z),
                (0, y, 0), (x, y, 0), (x, y, z), (0, y, z)]
    return _write_obj(path, vertices, BOX_FACES)


def _gable(path: Path) -> Path:
    """Двухэтажный дом 12 × 8 м: стены до карниза 6 м, конёк 8,5 м, Y вверх."""
    w, d, eaves, ridge = 12.0, 8.0, 6.0, 8.5
    vertices = [(0, 0, 0), (w, 0, 0), (w, 0, d), (0, 0, d),
                (0, eaves, 0), (w, eaves, 0), (w, eaves, d), (0, eaves, d),
                (0, ridge, d / 2), (w, ridge, d / 2)]
    return _write_obj(path, vertices, [
        (1, 2, 3, 4), (5, 8, 9), (6, 10, 7), (5, 6, 10, 9), (8, 9, 10, 7),
        (1, 2, 6, 5), (4, 8, 7, 3), (1, 5, 8, 4), (2, 3, 7, 6)])


def _l_house(path: Path) -> Path:
    """Г-образный дом 14 × 10 без угла 6 × 5, высота 5,5 м, Y вверх."""
    outline = [(0.0, 0.0), (14.0, 0.0), (14.0, 5.0), (8.0, 5.0), (8.0, 10.0), (0.0, 10.0)]
    height, n = 5.5, len(outline)
    vertices = [(x, 0.0, y) for x, y in outline] + [(x, height, y) for x, y in outline]
    faces = [tuple(range(1, n + 1)), tuple(range(2 * n, n, -1))]
    faces += [(i + 1, j + 1, n + j + 1, n + i + 1)
              for i, j in ((i, (i + 1) % n) for i in range(n))]
    return _write_obj(path, vertices, faces)


def _z_up_box(path: Path) -> Path:
    """Тот же коттедж 10 × 5 × 3,25, но Z вверх: вертикаль выбирается сама."""
    x, y, z = 10.0, 5.0, 3.25
    vertices = [(0, 0, 0), (x, 0, 0), (x, y, 0), (0, y, 0),
                (0, 0, z), (x, 0, z), (x, y, z), (0, y, z)]
    return _write_obj(path, vertices, BOX_FACES)


def _windowed(plan_house, seed: int, cfg: config.Config):
    """Окна на стены дома без проёмов меша — тем же генератором, что у синтетики."""
    rng = random.Random(seed)  # noqa: S311 — не криптография
    widths = sizes.window_widths(sizes.pick(seed, cfg.synthetic))
    corner = cfg.synthetic.openings.window_corner_m
    sides = []
    for side in plan_house.sides:
        bay = (corner, side.length_m - corner)
        found = (plan.bay_windows(rng, bay, rng.choice(widths), cfg.synthetic.openings)
                 if bay[1] > bay[0] else [])
        sides.append(side.model_copy(update={"openings": [
            Opening(kind=OpeningKind.WINDOW, x_m=o.at_m, width_m=o.width_m)
            for o in found]}))
    return plan_house.model_copy(update={"sides": sides})


def _spec(eaves: float, floors: int, cfg: config.Config, seed: int):
    """Параметры дома генератора синтетики с этажностью и карнизом из меша."""
    rng = random.Random(seed)  # noqa: S311 — не криптография
    spec, look = house(rng, cfg, sizes.pick(seed, cfg.synthetic))
    height = round((eaves - spec.plinth_m) / floors, 3)
    return spec.model_copy(update={
        "floors": floors, "floor_heights_m": [height] * floors,
        "eaves_m": round(spec.plinth_m + height * floors, 3)}), look


def _layout(cfg: config.Config, plan_house, eaves: float, floors: int, seed: int) -> FacadeSheet:
    """Шаги 3–4 синтетики: стены дома, окна на них и раскладка генератора."""
    spec, look = _spec(eaves, floors, cfg, seed)
    bare = pipeline.walls(spec, _windowed(plan_house, seed=seed, cfg=cfg))
    rng = random.Random(seed + 4)  # noqa: S311 — не криптография
    return build.lay_out(bare, look, cfg, rng)


def _synthetic_export(cfg: config.Config, obj: Path, floors: int, seed: int, out: Path):
    """Меш → план → раскладка синтетики → лист фасадов и текстурированный `.obj`."""
    plan_house, eaves = mesh3d.mesh_to_plan(obj)
    sheet = _layout(cfg, plan_house, eaves, floors, seed)
    return plan_house, eaves, _textured(cfg, sheet, out, obj)


def _textured(cfg: config.Config, sheet: FacadeSheet, out: Path, obj: Path):
    """Шаг 6 и `.obj`/`.mtl`: лист фасадов и текстуры стен на исходном меше."""
    out.mkdir(parents=True, exist_ok=True)
    pipeline.finish(sheet, out, cfg, {})
    return apply_facades_to_obj(sheet, cfg, out, MeshSource(obj))


def _check_export(exported, sides: int) -> None:
    """Объект и `.mtl`: материал каждой стороны, текстура на месте, UV в пределах текстуры."""
    text = exported.obj.read_text()
    mtl = exported.mtl.read_text()
    assert f"mtllib {exported.mtl.name}" in text
    assert len(exported.textures) == sides
    for k, png in enumerate(exported.textures):
        assert png.stat().st_size > 0 and f"map_Kd {png.name}" in mtl
        assert f"usemtl wall_{k:02d}" in text
    uvs = [tuple(float(v) for v in line.split()[1:]) for line in text.splitlines()
           if line.startswith("vt ")]
    assert uvs and all(0.0 <= u <= 1.0 and 0.0 <= v <= 1.0 for u, v in uvs)
    assert any(line.startswith("f ") and "/" in line for line in text.splitlines())


def test_rect_mesh_becomes_plan(cfg, tmp_path):
    """Прямоугольный меш: контур по часовой, стороны в порядке входа, карниз по стенам."""
    plan_house, eaves = mesh3d.mesh_to_plan(_box(tmp_path / "rect.obj"))
    assert eaves == pytest.approx(3.25)
    assert [round(s.length_m, 3) for s in plan_house.sides] == [10.0, 5.0, 10.0, 5.0]
    assert plan_house.sides[0].has_entrance
    assert signed_area(plan_house.outline) < 0
    assert plan_house.wings == []


def test_vertical_axis_is_detected(cfg, tmp_path):
    """Z-вверх читается сам: вертикаль — та, при которой вертикальные грани дают контур."""
    house_mesh = mesh3d.load(_z_up_box(tmp_path / "z.obj"))
    assert house_mesh.up is mesh3d.Up.Z
    plan_house, eaves = mesh3d.mesh_to_plan(tmp_path / "z.obj")
    assert eaves == pytest.approx(3.25)
    assert sorted(round(s.length_m, 3) for s in plan_house.sides) == [5.0, 5.0, 10.0, 10.0]


def test_floor_count_from_eaves():
    assert mesh3d.floor_count(3.25, 2.75) == 1
    assert mesh3d.floor_count(6.0, 2.75) == 2


@pytest.mark.slow
def test_rect_house_full_cycle(cfg, tmp_path):
    """Прямоугольный дом: стаб шага 4 раскладывает стены, лист и `.obj` с текстурами."""
    obj = _box(tmp_path / "rect.obj")
    plan_house, eaves = mesh3d.mesh_to_plan(obj)
    spec = stub.spec_model("A simple one-storey house with a flat roof.", cfg.models.spec)
    bare = pipeline.walls(spec, plan_house)
    checked = pipeline.layout(
        bare, pipeline.PlanRun(plan=str(obj), text="flat", mode=Mode.WITH_OPENINGS), cfg)
    assert checked.violations == []
    assert checked.sheet.spec.eaves_m == pytest.approx(eaves)
    exported = _textured(cfg, checked.sheet, tmp_path / "run", obj)
    _check_export(exported, len(plan_house.sides))
    assert sum(line.startswith("f ") for line in exported.obj.read_text().splitlines()) == 12


@pytest.mark.slow
def test_gable_house_full_cycle(cfg, tmp_path):
    """Дом со щипцовой крышей: карниз 6 м, а не конёк, и фасады на 4 стены."""
    obj = _gable(tmp_path / "gable.obj")
    plan_house, eaves, exported = _synthetic_export(cfg, obj, floors=2, seed=3,
                                                    out=tmp_path / "run")
    assert eaves == pytest.approx(6.0)
    assert len(plan_house.sides) == 4
    _check_export(exported, len(plan_house.sides))


@pytest.mark.slow
def test_l_house_full_cycle(cfg, tmp_path):
    """Г-образный дом: шесть сторон, крылья в плане и текстура на каждой наружной грани."""
    obj = _l_house(tmp_path / "l.obj")
    plan_house, eaves, exported = _synthetic_export(cfg, obj, floors=2, seed=5,
                                                    out=tmp_path / "run")
    assert eaves == pytest.approx(5.5)
    assert len(plan_house.sides) == 6
    assert plan_house.wings
    assert signed_area(plan_house.outline) == pytest.approx(-110.0)
    _check_export(exported, len(plan_house.sides))


@pytest.mark.slow
def test_export_without_source_builds_walls(cfg, tmp_path):
    """Без исходного меша объём стен строится по плану: тоже `.obj` с UV и текстурами."""
    plan_house, _ = mesh3d.mesh_to_plan(_box(tmp_path / "rect.obj"))
    spec = stub.spec_model("A simple one-storey house.", cfg.models.spec)
    checked = pipeline.layout(
        pipeline.walls(spec, plan_house),
        pipeline.PlanRun(plan="rect", text="flat", mode=Mode.WITH_OPENINGS), cfg)
    out = tmp_path / "run"
    out.mkdir()
    exported = apply_facades_to_obj(checked.sheet, cfg, out)
    _check_export(exported, len(plan_house.sides))
    assert sum(line.startswith("v ") for line in exported.obj.read_text().splitlines()) == 16


def test_mesh_preserves_equal_eaves(cfg, tmp_path):
    obj = _l_house(tmp_path / pipeline.INPUT_OBJ)
    request = pipeline.PlanRun(plan=obj.name, text="", mode=Mode.BLIND)
    sheet, _ = pipeline._prepare(request, obj, tmp_path, cfg, [])
    assert sheet.spec.floors == 2 and sheet.wings
    assert not any(f.runs for f in sheet.facades)
