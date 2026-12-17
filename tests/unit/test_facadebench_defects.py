"""evaluation: FacadeBench — чувствительность к внесённым дефектам и dev_measure 0.2.1."""

from genfacade import config
from genfacade.schema import (
    BuildingType,
    Element,
    ElementClass,
    FacadeSheet,
    HouseSpec,
    Mode,
    Opening,
    OpeningKind,
    OpeningVariant,
    Roof,
    RoofKind,
    Side,
    SideFacade,
    VariantKind,
)
from tools import dev_measure, facadebench_defects


def test_defect_injectors_and_facadebench():
    _, raw, brief, _ = facadebench_defects._demo_house()
    for must_catch in (
        facadebench_defects.DefectKind.SHIFT_OUT_OF_BOUNDS,
        facadebench_defects.DefectKind.OPENING_OVERLAP,
        facadebench_defects.DefectKind.DROP_PLAN_OPENING,
        facadebench_defects.DefectKind.WRONG_FLOOR_LABEL,
    ):
        corrupted = facadebench_defects.inject(raw, must_catch)
        assert corrupted is not None
        det, _ = facadebench_defects.classify_facadebench(corrupted, brief)
        assert det is facadebench_defects.Detection.HARD

    sill_bad = facadebench_defects.inject(raw, facadebench_defects.DefectKind.DETACH_SILL)
    assert sill_bad is not None
    det, checks = facadebench_defects.classify_facadebench(sill_bad, brief)
    assert det is facadebench_defects.Detection.SOFT and "detail_fit" in checks

    for fb_blind in (
        facadebench_defects.DefectKind.MICRO_WINDOW_1CM,
        facadebench_defects.DefectKind.DOOR_ON_FLOOR2,
        facadebench_defects.DefectKind.EXTEND_WALL_100M,
        facadebench_defects.DefectKind.DROP_ALL_ZONES,
    ):
        corrupted = facadebench_defects.inject(raw, fb_blind)
        assert corrupted is not None
        det, _ = facadebench_defects.classify_facadebench(corrupted, brief)
        assert det is facadebench_defects.Detection.BLIND


def test_defect_card_v2_and_markdown():
    cfg = config.load()
    _, raw, _, ref = facadebench_defects._demo_house()
    base_det, _ = facadebench_defects.classify_card(raw, ref, cfg)
    assert base_det is facadebench_defects.Detection.BLIND
    for kind in (
        facadebench_defects.DefectKind.EXTEND_WALL_100M,
        facadebench_defects.DefectKind.DROP_ALL_ZONES,
    ):
        corrupted = facadebench_defects.inject(raw, kind)
        assert corrupted is not None
        det, _ = facadebench_defects.classify_card(corrupted, ref, cfg)
        assert det is facadebench_defects.Detection.HARD

    sample = {
        "total_houses": 1,
        "fb_baseline_pass": 1,
        "card_baseline_pass": 1,
        "defects": {
            kind.value: {
                "label": label,
                "fb_applicable": 1,
                "fb_hard": 1,
                "fb_soft": 0,
                "fb_blind": 0,
                "fb_checks": ["wall_bounds"],
                "card_applicable": 1,
                "card_hard": 1,
                "card_blind": 0,
                "card_statuses": ["geometry_error"],
            }
            for kind, label in facadebench_defects.DEFECT_LABELS.items()
        },
    }
    md = facadebench_defects.format_markdown(sample)
    for label in facadebench_defects.DEFECT_LABELS.values():
        assert label in md


def test_dev_measure_score_uses_profile_021():
    spec = HouseSpec(
        building_type=BuildingType.COTTAGE,
        floors=1,
        floor_heights_m=[4.0],
        eaves_m=4.0,
        plinth_m=0.0,
        roof=Roof(kind=RoofKind.GABLE, pitch_deg=45.0),
        materials=[],
    )
    normals = [(1.0, 0.0), (0.0, 1.0), (-1.0, 0.0), (0.0, -1.0)]
    faces = [
        SideFacade(
            side=Side(
                index=i,
                length_m=8.0,
                orientation=n,
                has_entrance=i == 0,
                openings=(
                    [Opening(kind=OpeningKind.ENTRANCE, x_m=3.5, width_m=1.0)] if i == 0 else []
                ),
            ),
            elements=[],
        )
        for i, n in enumerate(normals)
    ]
    faces[0].elements = [
        Element(id="d1", cls=ElementClass.DOOR, x_m=3.5, y_m=0.0, w_m=1.0, h_m=2.1, floor=1),
        Element(id="w1", cls=ElementClass.WINDOW, x_m=1.0, y_m=1.0, w_m=1.2, h_m=1.2, floor=1),
    ]
    faces[1].elements = [
        Element(
            id="w_slope",
            cls=ElementClass.WINDOW,
            x_m=1.0,
            y_m=4.0,
            w_m=2.0,
            h_m=2.0,
            floor=2,
            variant=OpeningVariant(kind=VariantKind.SLOPE),
        )
    ]
    sheet = FacadeSheet(spec=spec, facades=faces)
    brief = dev_measure.task(sheet, Mode.BLIND)
    assert dev_measure.score(sheet, sheet, brief)["passed"] is True
