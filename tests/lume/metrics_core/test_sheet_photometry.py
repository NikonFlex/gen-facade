"""gf#896. Порог в микролюксах и чувствительность в координатах чистого пола."""

from dataclasses import replace

import pytest

from lume import contracts


def _photometry_api():
    from lume import metrics_core

    if not hasattr(metrics_core, "score_sheet"):
        pytest.fail("gf#896 отсутствует metrics_core.score_sheet")
    return metrics_core


def _photometry_table(flux):
    entries = [
        contracts.RayEntry(
            flux_ulx=value, slot_id=str(i), local_attenuation_permille=500, class3_shade_ulx=7
        )
        for i, value in enumerate(flux)
    ]
    return contracts.RayTable(entries=tuple(entries), delta_ulx=1000)


def _photometry_sheet():
    return contracts.FacadeSheet(
        sheet_id="measure",
        walls_2d=(contracts.Wall2DRecord(wall_id="street", width_m=10, height_m=5.4),),
        roof_kind=contracts.RoofKind.HIP,
        items=(),
        roof_stacks=(),
        meshes_3d=(),
        biome=contracts.PresentationBiome.STEPPE,
        warnings=(),
        removed_decor_reasons=(),
    )


def _photometry_samples(api):
    samples = []
    for i, x in enumerate((4, 1, 1, 4)):
        level = i // 2
        opening = contracts.PlanOpening(
            opening_id=f"win{i}",
            wall_id="street",
            width_m=1.5,
            offset_m=x,
            sill_m=0.1 + level * 2.7,
            height_m=2.3,
            is_main_entrance=False,
        )
        samples.append(api.WindowSample(str(i), opening, 1 + level, frozenset({"a"}), frozenset()))
    return tuple(samples)


@pytest.mark.parametrize("delta", [-1, 0, 1])
def test_photometry_exact_threshold_and_selection(delta):
    api = _photometry_api()
    threshold = 2**53 + 7
    rays = _photometry_table([2 * (threshold + delta) + 8, 8, 999])
    assert api.total_flux_ulx(rays) == threshold + delta + 496
    inputs = _photometry_samples(api)[:2]
    targets = (api.RoomTarget("r", ("0", "1"), threshold, 1),)
    score = api.score_sheet(_photometry_sheet(), rays, inputs, targets)
    assert score.flux_ulx == threshold + delta and type(score.flux_ulx) is int
    assert score.full is (delta >= 0)
    assert score.room_flux_ulx == {"r": threshold + delta}


def test_photometry_privacy_union_view_and_separate_room_deficit():
    api = _photometry_api()
    first, second = _photometry_samples(api)[:2]
    rays = _photometry_table([27, 207])
    sheet = _photometry_sheet()
    garden = replace(second, views=frozenset({"garden", "lake"}))
    rooms = (api.RoomTarget("both", ("0", "1"), 110, 1),)
    score = api.score_sheet(sheet, rays, (first, garden), rooms)
    assert score.full and score.exposure == 1 and score.view_count == 2
    public = replace(garden, observers=frozenset({"b"}))
    risk = api.score_sheet(sheet, rays, (first, public), rooms)
    assert not risk.full and risk.exposure == 2 and risk.view_count == 2
    split = (api.RoomTarget("a", ("0",), 11, 1), api.RoomTarget("b", ("1",), 99, 1))
    assert not api.score_sheet(sheet, rays, (first, garden), split).full


def test_photometry_missing_ambiguous_and_negative_data():
    api = _photometry_api()
    sheet, rays = _photometry_sheet(), _photometry_table([22])
    a, b = _photometry_samples(api)[:2]
    for samples in (
        (a, a),
        (b,),
        (replace(a, opening=a.opening.model_copy(update={"wall_id": "absent"})),),
    ):
        with pytest.raises(ValueError):
            api.score_sheet(sheet, rays, samples, ())
    for table in (rays.model_copy(update={"entries": rays.entries * 2}), _photometry_table([6])):
        with pytest.raises(ValueError):
            api.total_flux_ulx(table)
    for ids in (("0", "0"), ("1",)):
        with pytest.raises(ValueError):
            api.score_sheet(sheet, rays, (a,), (api.RoomTarget("room", ids, 12, 1),))


@pytest.mark.parametrize(
    ("light", "privacy", "flags", "expected"),
    [
        (44_400_000, 31, (False, True), False),
        (44_400_000, 31, (True, False), False),
        (10_000_000, 0, (True, True), True),
        (0, 10, (True, True), True),
        (9_999_999, 9, (True, True), False),
        (-1, 11, (True, True), False),
        (11_000_000, -1, (True, True), False),
    ],
)
def test_photometry_both_briefs_without_sacrifice(light, privacy, flags, expected):
    api = _photometry_api()
    assert api.physical_reaction(*flags, light, privacy) is expected


def test_photometry_horizons_and_upper_axes_no_clipping():
    api = _photometry_api()
    sheet, rays = _photometry_sheet(), _photometry_table([80] * 4)
    samples = _photometry_samples(api)
    assert api.break_horizon(samples, ("street", 2), 0.0) == samples
    assert api.jitter_axes(samples, 0.0) == samples
    base = api.score_sheet(sheet, rays, samples, ())
    assert base.horizon_error_m == base.axis_error_m == 0
    moved = api.break_horizon(samples, ("street", 2), 0.7)
    assert moved[:2] == samples[:2]
    assert [s.opening.sill_m for s in moved[2:]] == pytest.approx([3.5, 2.1])
    broken = api.score_sheet(sheet, rays, moved, ())
    assert broken.horizon_error_m == pytest.approx(1.4) and broken.axis_error_m == 0
    jitter = api.jitter_axes(samples, 0.45)
    assert jitter[:2] == samples[:2]
    shifted = api.score_sheet(sheet, rays, jitter, ())
    assert shifted.axis_error_m == pytest.approx(0.45) and shifted.horizon_error_m == 0
    assert api.jitter_axes(jitter, 0.1) == jitter
    assert api.score_sheet(sheet, rays, (), ()).axis_error_m is None
