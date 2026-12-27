"""Красные тесты заморозки 14 IR-контрактов lume/contracts, Rng, OpenAPI и 13 заглушек."""

from __future__ import annotations

import copy
import importlib
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given, settings, strategies
from pydantic import ValidationError

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures" / "contracts"
EXPECTED_CONTRACTS: tuple[str, ...] = (
    "PlanIR",
    "SiteIR",
    "RoomGraph",
    "HouseSpec",
    "SceneIR",
    "CandidateLattice",
    "ConstraintGraph",
    "RayTable",
    "LogitProvider",
    "SampleBatch",
    "GenerationResult",
    "FacadeSheet",
    "ExportManifest",
    "BenchmarkInput",
)
REQUIRED_ARTIFACTS: tuple[str, ...] = (
    "facade.svg",
    "ar_sheet.pdf",
    "model.ifc",
    "drawing.dxf",
    "mesh.obj",
    "mesh.glb",
    "schedule.csv",
    "openings_instances.json",
    "genplan3d_exchange.json",
)
STUDIO_ROUTES: tuple[str, ...] = (
    "/studio",
    "/lab",
    "/markup",
    "/data",
    "/catalog",
    "/rules",
    "/review",
    "/study",
)
INVALID_IDS: tuple[str, ...] = (
    "plan-reject-multifamily",
    "plan-reject-three-storeys",
    "plan-reject-door-calib-metric-json",
    "plan-reject-door-calib-obj-3d",
    "plan-reject-extra-field",
    "site-reject-neighbor-height-order",
    "site-reject-zero-crown-radius",
    "site-reject-tau-over-one",
    "room-reject-negative-privacy",
    "spec-reject-three-storeys",
    "spec-reject-palette-sum-95",
    "spec-reject-style-profile-25",
    "spec-reject-catalog-item-184",
    "spec-reject-zero-texture-pitch",
    "scene-reject-low-plinth",
    "ray-reject-zero-delta",
    "ray-reject-attenuation-over-1000",
    "result-reject-non-terminal-status",
    "result-reject-completed-zero-z-minus",
    "result-reject-completed-empty-portfolio",
    "result-reject-completed-four-sheets",
    "result-reject-certified-on-assumed-flat",
    "result-reject-inconclusive-positive-z-minus",
    "result-reject-needs-input-empty-uncertainty",
    "result-reject-infeasible-bad-hash",
    "result-reject-infeasible-empty-core",
    "sheet-reject-short-chimney-on-flat-roof",
    "export-reject-non-a3-width",
    "export-reject-missing-artifact",
)


def _read_fixture_json(filename: str) -> Any:
    path = FIXTURES_DIR / filename
    if not path.is_file():
        pytest.fail(f"отсутствует фикстура {filename}")
    return json.loads(path.read_text(encoding="utf-8"))


def _valid_bundle() -> dict[str, dict[str, Any]]:
    return _read_fixture_json("valid_bundle.json")


def _invalid_case(case_id: str) -> dict[str, Any]:
    cases: list[dict[str, Any]] = _read_fixture_json("invalid_cases.json")
    assert tuple(str(item["case_id"]) for item in cases) == INVALID_IDS
    for item in cases:
        if item["case_id"] == case_id:
            return item
    pytest.fail(f"не найден кейс {case_id}")


def _require_symbol(mod_name: str, attr: str) -> Any:
    try:
        module = importlib.import_module(mod_name)
    except ModuleNotFoundError as exc:
        pytest.fail(f"отсутствует модуль {mod_name}: {exc}")
    if not hasattr(module, attr):
        pytest.fail(f"в {mod_name} отсутствует символ {attr}")
    return getattr(module, attr)


def _model_from_bundle(contract_name: str) -> Any:
    cls = _require_symbol("lume.contracts", contract_name)
    return cls.model_validate_json(json.dumps(_valid_bundle()[contract_name]))


def _apply_patch(case: Mapping[str, Any]) -> dict[str, Any]:
    payload = copy.deepcopy(_valid_bundle()[case["contract"]])
    if "updates" in case:
        payload.update(case["updates"])
    if "nested_path" in case:
        cursor: dict[str, Any] = payload
        keys = case["nested_path"]
        for key in keys[:-1]:
            cursor = cursor[key]
        cursor[keys[-1]] = case["value"]
    return payload


def _make_dummy_provider(provider_cls: Any) -> Any:
    class DummyProvider:
        variable_ids: tuple[str, ...] = ("v0",)

        def score_step(self, assignments: Mapping[str, int]) -> Mapping[str, tuple[float, ...]]:
            offset = float(assignments.get("v0", 0))
            return {"v0": (offset, 1.0 - offset)}

    instance = DummyProvider()
    assert isinstance(instance, provider_cls)
    return instance


def _build_stub_calls() -> tuple[tuple[str, str, tuple[Any, ...]], ...]:
    rng = _require_symbol("lume.contracts", "make_rng")(7)
    provider = _make_dummy_provider(_require_symbol("lume.contracts", "LogitProvider"))
    plan = _model_from_bundle("PlanIR")
    site = _model_from_bundle("SiteIR")
    spec = _model_from_bundle("HouseSpec")
    scene = _model_from_bundle("SceneIR")
    rooms = _model_from_bundle("RoomGraph")
    lattice = _model_from_bundle("CandidateLattice")
    graph = _model_from_bundle("ConstraintGraph")
    sheet = _model_from_bundle("FacadeSheet")
    bench_in = _model_from_bundle("BenchmarkInput")
    return (
        ("lume.ingest", "ingest_plan_stub", (b"{}",)),
        ("lume.geometry", "build_scene_stub", (plan, site, spec)),
        ("lume.rays", "build_ray_table_stub", (scene, lattice)),
        ("lume.metrics_core", "score_sheet_stub", (sheet,)),
        ("lume.inference", "sample_discrete_stub", (provider, rng)),
        ("lume.intent", "parse_brief_stub", ("cottage brief", plan)),
        ("lume.compiler", "compile_constraints_stub", (scene, rooms)),
        ("lume.model", "build_logit_provider_stub", (graph,)),
        ("lume.cad", "export_package_stub", (sheet,)),
        ("lume.data", "synthesize_case_stub", (7, rng)),
        ("lume.pipeline", "generate_portfolio_stub", (plan, site, "cottage brief", rng)),
        ("lume.studio", "studio_openapi_stub", ()),
        ("lume.bench", "evaluate_panel_stub", (bench_in,)),
    )


def test_all_ir_contracts_tuple_and_frozen_config() -> None:
    contracts = _require_symbol("lume.contracts", "ALL_IR_CONTRACTS")
    assert len(contracts) == 14
    assert tuple(cls.__name__ for cls in contracts) == EXPECTED_CONTRACTS
    for cls in contracts:
        if cls.__name__ == "LogitProvider":
            assert getattr(cls, "_is_protocol", False) is True
            assert getattr(cls, "_is_runtime_protocol", False) is True
            continue
        assert cls.model_config.get("frozen") is True
        assert cls.model_config.get("extra") == "forbid"
        assert bool(cls.model_json_schema())


@pytest.mark.parametrize(
    "contract_name",
    [name for name in EXPECTED_CONTRACTS if name != "LogitProvider"],
)
def test_valid_bundle_json_roundtrip_and_immutability(contract_name: str) -> None:
    cls = _require_symbol("lume.contracts", contract_name)
    raw = json.dumps(_valid_bundle()[contract_name])
    parsed = cls.model_validate_json(raw)
    assert parsed.schema_version == "2.0.0"
    rebuilt = cls.model_validate_json(parsed.model_dump_json())
    assert rebuilt == parsed
    with pytest.raises(ValidationError):
        parsed.schema_version = "9.9.9"


@pytest.mark.parametrize("case_id", INVALID_IDS)
def test_invalid_cases_raise_validation_error(case_id: str) -> None:
    _require_symbol("lume.contracts", "ALL_IR_CONTRACTS")
    case = _invalid_case(case_id)
    cls = _require_symbol("lume.contracts", case["contract"])
    bad_payload = _apply_patch(case)
    with pytest.raises(ValidationError):
        cls.model_validate_json(json.dumps(bad_payload))


@pytest.mark.parametrize("pixel_fmt", ["genplan_svg_px", "raster_px"])
def test_door_calibration_allowed_on_pixel_formats_and_exact_openings(pixel_fmt: str) -> None:
    plan_cls = _require_symbol("lume.contracts", "PlanIR")
    payload = copy.deepcopy(_valid_bundle()["PlanIR"])
    payload["input_format"] = pixel_fmt
    payload["scale_origin"] = "door_090_calibrated"
    plan = plan_cls.model_validate(payload)
    assert plan.openings[0].offset_m == pytest.approx(4.23)
    assert plan.openings[0].width_m == pytest.approx(1.02)
    assert plan.openings[0].height_m == pytest.approx(2.13)


def test_house_spec_muntin_override_and_scene_bridge() -> None:
    spec_cls = _require_symbol("lume.contracts", "HouseSpec")
    house_bundle = _valid_bundle()["HouseSpec"]
    with_grid = spec_cls.model_validate(house_bundle)
    assert with_grid.texture.muntin_overrides_pitch is True
    no_grid_payload = copy.deepcopy(house_bundle)
    no_grid_payload["texture"]["muntin_cols"] = None
    no_grid_payload["texture"]["muntin_rows"] = None
    assert spec_cls.model_validate(no_grid_payload).texture.muntin_overrides_pitch is False
    legacy_fn = _require_symbol("lume.contracts", "legacy_y_from_floor0")
    assert legacy_fn(2.5, 0.6) == pytest.approx(3.1)


def test_enum_cardinalities_and_export_manifest_rules() -> None:
    assert len(_require_symbol("lume.contracts", "MaterialKind")) == 17
    assert len(_require_symbol("lume.contracts", "RoofKind")) == 6
    assert len(_require_symbol("lume.contracts", "OpeningShape")) == 8
    assert len(_require_symbol("lume.contracts", "PresentationBiome")) == 12
    assert len(_require_symbol("lume.contracts", "BenchmarkPanel")) == 5
    assert len(_require_symbol("lume.contracts", "OutcomeClass")) == 7
    assert len(_require_symbol("lume.contracts", "AblationRowId")) == 13
    assert _require_symbol("lume.contracts", "MIN_RELIABILITY_HOUSES") == 299
    stack = _require_symbol("lume.contracts", "CAD_LIBRARY_STACK")
    assert bool(stack)
    manifest = _model_from_bundle("ExportManifest")
    assert (manifest.pdf_width_mm, manifest.pdf_height_mm) == (420.0, 297.0)
    assert (manifest.margin_left_mm, manifest.margin_other_mm) == (20.0, 5.0)
    assert (manifest.stamp_width_mm, manifest.stamp_height_mm) == (185.0, 40.0)
    assert tuple(manifest.artifacts) == REQUIRED_ARTIFACTS
    exchange_cls = _require_symbol("lume.contracts", "GenPlan3DExchange")
    exchange = exchange_cls.model_validate(_valid_bundle()["GenPlan3DExchange"])
    assert exchange.source_sheet_id == "sheet-001"


def _make_candidates(count: int, prefix: str, shape_name: str, mandatory_mod: int) -> list[Any]:
    cand_cls = _require_symbol("lume.contracts", "OpeningCandidate")
    shape = getattr(_require_symbol("lume.contracts", "OpeningShape"), shape_name)
    return [
        cand_cls(
            candidate_id=f"{prefix}-{idx}",
            shape=shape,
            width_m=0.8 + idx * 0.17,
            height_m=1.2 + idx * 0.11,
            is_mandatory=(idx < 5) if mandatory_mod == 0 else (idx % mandatory_mod == 0),
        )
        for idx in range(count)
    ]


def test_candidate_pool_cap_preserves_mandatory_items() -> None:
    cap_fn = _require_symbol("lume.contracts", "cap_candidate_pool")
    items = _make_candidates(8, "c", "RECTANGULAR", 0)
    capped = cap_fn(items, 3)
    kept_ids = {item.candidate_id for item in capped}
    assert {f"c-{idx}" for idx in range(5)}.issubset(kept_ids)
    assert len(cap_fn(items, 6)) == 6


def test_ray_bin_bounds_and_invalid_inputs() -> None:
    inner_fn = _require_symbol("lume.contracts", "inner_bin")
    outer_fn = _require_symbol("lume.contracts", "outer_bin")
    assert inner_fn(2505, 1000) == 2
    assert outer_fn(2505, 1000) == 3
    assert outer_fn(2000, 1000) == 2
    for bad_val, bad_delta in ((-1, 10), (10, 0), (10, -5)):
        with pytest.raises(ValueError):
            inner_fn(bad_val, bad_delta)
        with pytest.raises(ValueError):
            outer_fn(bad_val, bad_delta)


def test_search_status_transitions_and_terminal_set() -> None:
    status_enum = _require_symbol("lume.contracts", "SearchStatus")
    event_enum = _require_symbol("lume.contracts", "SearchEvent")
    terminal = _require_symbol("lume.contracts", "TERMINAL_SEARCH_STATUSES")
    table = _require_symbol("lume.contracts", "SEARCH_TRANSITIONS")
    advance = _require_symbol("lume.contracts", "advance_search_status")
    assert len(status_enum) == 7
    assert len(terminal) == 5
    assert isinstance(terminal, frozenset)
    for (src, ev), dst in table.items():
        assert advance(src, ev) is dst
    first_event = next(iter(event_enum))
    with pytest.raises(ValueError):
        advance(status_enum.COMPLETED, first_event)


def test_rng_protocol_and_inference_core_isolation() -> None:
    rng_proto = _require_symbol("lume.contracts", "Rng")
    make_rng = _require_symbol("lume.contracts", "make_rng")
    first = make_rng(42)
    second = make_rng(42)
    assert isinstance(first, rng_proto)
    assert first.random() == second.random()
    core_provider = _require_symbol("lume.contracts.inference_core", "LogitProvider")
    _require_symbol("lume.contracts.inference_core", "SampleBatch")
    dummy = _make_dummy_provider(core_provider)
    assert dummy.variable_ids == ("v0",)


def test_valid_terminal_result_variants() -> None:
    res_cls = _require_symbol("lume.contracts", "GenerationResult")
    base = _valid_bundle()["GenerationResult"]
    inc = {**base, "search_status": "certificate_inconclusive", "z_minus": 0.0, "z_plus_max": 0.5}
    assert res_cls.model_validate(inc).z_minus == 0.0
    needs = {**base, "search_status": "needs_input", "uncertainty_kinds": ["neighbor_height"]}
    assert len(res_cls.model_validate(needs).uncertainty_kinds) == 1
    infeas = {**base, "search_status": "infeasible_on_lattice", "quickxplain_core": ["r1"]}
    assert res_cls.model_validate(infeas).quickxplain_core == ("r1",)
    flat = {**base, "site_provenance": "assumed_flat_free", "insolation_certified": False}
    assert res_cls.model_validate(flat).insolation_certified is False


def test_studio_openapi_routes_and_synced_enums() -> None:
    build = _require_symbol("lume.contracts.openapi", "build_studio_openapi")
    refusal_enum = _require_symbol("lume.contracts", "RefusalCode")
    status_enum = _require_symbol("lume.contracts", "SearchStatus")
    spec = build()
    assert str(spec["openapi"]).startswith("3.1")
    for route in STUDIO_ROUTES:
        assert route in spec["paths"]
    schemas = spec["components"]["schemas"]
    assert schemas["RefusalCode"]["enum"] == [member.value for member in refusal_enum]
    assert schemas["SearchStatus"]["enum"] == [member.value for member in status_enum]


@given(
    val=strategies.integers(min_value=0, max_value=100_000),
    delta=strategies.integers(min_value=1, max_value=5_000),
)
@settings(max_examples=25)
def test_hypothesis_ray_bins_sandwich_value(val: int, delta: int) -> None:
    inner_fn = _require_symbol("lume.contracts", "inner_bin")
    outer_fn = _require_symbol("lume.contracts", "outer_bin")
    lo = inner_fn(val, delta)
    hi = outer_fn(val, delta)
    assert lo <= hi
    assert lo * delta <= val <= hi * delta


@given(
    y=strategies.floats(min_value=-20.0, max_value=20.0, allow_nan=False, allow_infinity=False),
    plinth=strategies.floats(min_value=0.0, max_value=5.0, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=25)
def test_hypothesis_scene_legacy_y_bridge(y: float, plinth: float) -> None:
    legacy_fn = _require_symbol("lume.contracts", "legacy_y_from_floor0")
    assert legacy_fn(y, plinth) == pytest.approx(y + plinth)


@given(cap=strategies.integers(min_value=0, max_value=6))
@settings(max_examples=25)
def test_hypothesis_cap_candidate_pool_never_drops_mandatory(cap: int) -> None:
    cap_fn = _require_symbol("lume.contracts", "cap_candidate_pool")
    items = _make_candidates(6, "h", "ROUND", 2)
    kept = cap_fn(items, cap)
    mandatory_ids = {item.candidate_id for item in items if item.is_mandatory}
    assert mandatory_ids.issubset({item.candidate_id for item in kept})


def test_all_thirteen_consumer_stubs_raise_not_implemented() -> None:
    for mod_name, fn_name, args in _build_stub_calls():
        stub_fn = _require_symbol(mod_name, fn_name)
        with pytest.raises(NotImplementedError):
            stub_fn(*args)


def test_lume_passes_ast_guards_without_violations() -> None:
    _require_symbol("lume.contracts", "ALL_IR_CONTRACTS")
    scan_root = _require_symbol("tools.lume_ast_guards", "scan_root")
    assert scan_root(REPO_ROOT / "lume") == []
