"""Сборка непрозрачной оболочки и контрактной сводки SceneIR."""

import hashlib
from collections.abc import Sequence

from pydantic import Field, TypeAdapter

from lume.contracts import (
    HouseSpec,
    PlanIR,
    SceneIR,
    ShadingClass,
    ShadingElement,
    SiteIR,
    Transform4x4,
    WallTerrain,
)
from lume.geometry.envelope import (
    RoofOptions,
    Surface,
    WingRoof,
    _bounds,
    cross_box,
    joined_roofs,
    roof_shell,
    wall_shell,
)
from lume.geometry.terrain import (
    GeometryModel,
    TerrainProfile,
    WallAxis,
    floor_level,
    profile_for,
    terrain_samples,
)


class SceneOptions(GeometryModel):
    h_plinth_min_m: float = Field(default=0.45, ge=0)
    plinth_ref_m: float = Field(default=0.6, ge=0)
    roof: RoofOptions = RoofOptions()
    by_wing: dict[str, RoofOptions] = Field(default_factory=dict)


class SceneBuild(GeometryModel):
    scene: SceneIR
    profiles: tuple[TerrainProfile, ...]
    surfaces: tuple[Surface, ...]
    roofs: tuple[WingRoof, ...]


def floor0_from_legacy_y(y_m: float, plinth_ref_m: float) -> float:
    """Обратное преобразование к legacy_y_from_floor0."""
    return y_m - plinth_ref_m


def _translation(z: float) -> Transform4x4:
    return Transform4x4(matrix=((1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 1, z), (0, 0, 0, 1)))


def _walls(plan: PlanIR, options: SceneOptions) -> list[WallAxis]:
    ids = {w.wing_id for w in plan.wings}
    if not ids or len(ids) != len(plan.wings) or ids != {w.wing_id for w in plan.walls}:
        raise ValueError("Нарушена связь стен с крыльями")
    if len({w.wall_id for w in plan.walls}) != len(plan.walls) or not ids.issuperset(
        options.by_wing
    ):
        raise ValueError("Дублируется стена или неизвестно крыло кровли")
    return [WallAxis.along(w) for w in sorted(plan.walls, key=lambda w: w.wall_id)]


def _roofs(
    plan: PlanIR, axes: Sequence[WallAxis], spec: HouseSpec, options: SceneOptions
) -> tuple[list[WingRoof], list[Surface]]:
    summaries, faces = [], []
    for wing in sorted(plan.wings, key=lambda w: (-w.full_storeys, -w.eave_height_m, w.wing_id)):
        local = [axis for axis in axes if axis.wall.wing_id == wing.wing_id]
        roof = options.by_wing[wing.wing_id] if wing.wing_id in options.by_wing else options.roof
        summary, shell = roof_shell(wing, local, roof, spec.has_attic)
        summaries.append(summary)
        faces.extend(shell)
    if len(plan.wings) > 1 and plan.wings[0].wing_id == "main" and not options.by_wing:
        main = _bounds(plan.wings[0], [a for a in axes if a.wall.wing_id == "main"])
        branches = [
            cross_box(w, [a for a in axes if a.wall.wing_id == w.wing_id])
            for w in plan.wings[1:]
            if w.wing_id.startswith("rear-")
        ]
        if len(branches) == len(plan.wings) - 1:
            faces = joined_roofs(main, branches, options.roof, faces)
    return summaries, faces


def _terrain(profiles: Sequence[TerrainProfile]) -> tuple[WallTerrain, ...]:
    return tuple(
        WallTerrain(wall_id=p.wall_id, z_terrain_m=max(z for _, z in p.knots)) for p in profiles
    )


def _envelope(faces: Sequence[Surface]) -> tuple[ShadingElement, ...]:
    return tuple(
        ShadingElement(
            element_id=s.element_id, shading_class=ShadingClass.ENVELOPE, attenuation_permille=1000
        )
        for s in faces
    )


DEFAULT_SCENE = SceneOptions()
_SCENE_DATA = TypeAdapter(
    tuple[
        tuple[str, str, str, float, float],
        tuple[tuple[TerrainProfile, ...], list[WingRoof], list[Surface], float],
    ]
)


def build_scene(
    plan: PlanIR, site: SiteIR, spec: HouseSpec, options: SceneOptions = DEFAULT_SCENE
) -> SceneBuild:
    """Столбцы XYZ1 в метрах от пола → IFC с абсолютным Z, GenPlan3D с локальным Z."""
    axes = _walls(plan, options)
    samples = terrain_samples(site)
    profiles = tuple(profile_for(axis, samples) for axis in axes)
    maxima = _terrain(profiles)
    level = floor_level(max(t.z_terrain_m for t in maxima), options.h_plinth_min_m)
    roofs, faces = _roofs(plan, axes, spec, options)
    eaves = {w.wing_id: w.eave_height_m for w in plan.wings}
    faces.extend(
        wall_shell(axis, profile, level, eaves[axis.wall.wing_id])
        for axis, profile in zip(axes, profiles, strict=True)
    )
    source = (plan.plan_id, site.site_id, spec.house_id, level, options.h_plinth_min_m)
    shell = (profiles, roofs, faces, options.plinth_ref_m)
    scene = SceneIR(
        scene_id=hashlib.sha256(_SCENE_DATA.dump_json((source, shell))).hexdigest(),
        z_floor0_abs_m=level,
        h_plinth_min_m=options.h_plinth_min_m,
        plinth_ref_m=options.plinth_ref_m,
        wall_terrains=maxima,
        roof_kind=roofs[0].kind,
        shading_elements=_envelope(faces),
        ifc_transform=_translation(level),
        genplan3d_transform=_translation(0),
    )
    return SceneBuild(scene=scene, profiles=profiles, roofs=tuple(roofs), surfaces=tuple(faces))
