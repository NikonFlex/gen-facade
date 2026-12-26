"""Красные тесты реестра стилей 24x183 и реестров миграции gf#878.

Модули lume.contracts.style_registry и lume.contracts.migration_registry
импортируются лениво внутри тестов, чтобы на origin/main pytest завершался
с кодом 1 (Failed), а не с кодом 2 (ошибка сбора).
"""

from __future__ import annotations

import importlib
import json
from collections import Counter
from importlib import resources
from pathlib import Path

import pytest
from pydantic import ValidationError

REPO_ROOT = Path(__file__).resolve().parents[2]
TSV_PATH = REPO_ROOT / "docs" / "research" / "styles-24x183.tsv"
INDEX_PATH = REPO_ROOT / "docs" / "research" / "lume-v2-scenario-index.json"
BASELINE_REV = "4c930ba636c64595d09418e3643daa7db1e3c654"
EXPECTED_CELL_TOTALS = {"E": 99, "V": 11, "H": 57, "?": 4225}
EXPECTED_CLI_COMMANDS = frozenset({
    "run",
    "batch",
    "synth",
    "extract",
    "guidelines",
    "rules",
    "calibrate",
    "realtest",
    "vectorize",
    "serve",
    "train",
    "eval",
    "ablation",
    "export",
    "validate",
    "inspect",
    "compare",
    "dataset",
    "studio",
    "bench",
})
EXPECTED_STUDIO_ROUTES = frozenset({
    "/studio",
    "/lab",
    "/markup",
    "/data",
    "/catalog",
    "/rules",
    "/review",
    "/study",
})
OUT_OF_SCOPE_KEYS = (
    ("integration", "Адаптер планов МКД", "План коллег"),
    ("task", "Многоквартирные дома", "План многоквартирного дома"),
    ("data", "Этажность синтетики", "Пачка синтетики"),
)
REQUIRED_V2_MARKERS = (
    "CERTIFICATE_INCONCLUSIVE",
    "WindowKit",
    "СП 7.13130.2013",
    "plinth_ref_m",
    "RICO",
    "Active Height Query",
    "InputRefusal",
    "FALLBACK",
)
ROUTE_GUARANTEES = {
    "/markup": "queue_persistence",
    "/review": "blind_comparison",
    "/study": "ties_supported",
    "/studio": "optimistic_version_guard",
}
CLI_REQUIRED_FLAGS = {
    "realtest": ("--sheets",),
    "vectorize": ("--collect",),
    "serve": ("--review", "--markup"),
}


def _load_module(module_name: str):
    try:
        return importlib.import_module(module_name)
    except ModuleNotFoundError as exc:
        pytest.fail(f"отсутствует модуль {module_name}: {exc}")


def _style_module():
    return _load_module("lume.contracts.style_registry")


def _load_style_context():
    mod = _style_module()
    registry = mod.load_style_registry()
    return mod, registry, {item.item_id: item for item in registry.items}


def _migration_module():
    return _load_module("lume.contracts.migration_registry")


def _require_data_resource(filename: str) -> None:
    try:
        target = resources.files("lume.contracts.data").joinpath(filename)
    except ModuleNotFoundError as exc:
        pytest.fail(f"отсутствует пакет ресурсов lume.contracts.data: {exc}")
    assert target.is_file(), f"не найден упакованный ресурс {filename}"


def _read_tsv_matrix() -> tuple[dict[int, dict[str, str]], Counter[str], int]:
    lines = TSV_PATH.read_text(encoding="utf-8").splitlines()
    header = lines[0].split("\t")
    rows: dict[int, dict[str, str]] = {}
    counts: Counter[str] = Counter()
    without_ev = 0
    for line in lines[1:]:
        parts = line.split("\t")
        item_id = int(parts[0])
        cells = dict(zip(header[3:], parts[3:], strict=True))
        rows[item_id] = cells
        counts.update(cells.values())
        if "E" not in cells.values() and "V" not in cells.values():
            without_ev += 1
    return rows, counts, without_ev


def _base_slot() -> dict[str, float]:
    return {
        "left_pier_m": 0.9,
        "right_pier_m": 0.9,
        "required_shutter_m": 0.6,
        "head_clearance_m": 0.5,
        "required_head_m": 0.3,
        "sill_height_m": 0.9,
        "required_sill_m": 0.6,
        "span_width_m": 2.2,
        "required_span_m": 1.6,
    }


def _assert_frozen_strict(model, field_name: str, value) -> None:
    payload = model.model_dump()
    payload["__unexpected__"] = True
    with pytest.raises(ValidationError):
        type(model).model_validate(payload)
    with pytest.raises(ValidationError):
        setattr(model, field_name, value)


def _code_map(mod) -> dict[str, object]:
    return {
        "E": mod.CellEvidenceCode.ATTESTED_E,
        "V": mod.CellEvidenceCode.ATTESTED_V,
        "H": mod.CellEvidenceCode.HYPOTHESIS_H,
        "?": mod.CellEvidenceCode.UNATTESTED,
    }


def test_style_registry_package_data_and_counts() -> None:
    mod = _style_module()
    _require_data_resource("styles_24x183.json")
    registry = mod.load_style_registry()
    assert len(registry.profiles) == 24
    assert {p.profile_id for p in registry.profiles} == set(range(1, 25))
    assert len(registry.items) == 183
    assert [item.item_id for item in registry.items] == list(range(1, 184))
    _assert_frozen_strict(registry, "profiles", ())
    _assert_frozen_strict(registry.items[0], "name", "changed")


def test_style_registry_matches_tsv_4392_cells() -> None:
    mod = _style_module()
    registry = mod.load_style_registry()
    expected_rows, tsv_counts, tsv_no_ev = _read_tsv_matrix()
    assert dict(tsv_counts) == EXPECTED_CELL_TOTALS
    assert tsv_no_ev == 120
    mapping = _code_map(mod)
    total_cells = 0
    no_ev = 0
    for item in registry.items:
        exp = expected_rows[item.item_id]
        actual = dict(item.evidence_by_profile)
        assert set(actual) == set(exp)
        assert all(actual[pid] is mapping[code] for pid, code in exp.items())
        total_cells += len(actual)
        attested = {mod.CellEvidenceCode.ATTESTED_E, mod.CellEvidenceCode.ATTESTED_V}
        if not (set(actual.values()) & attested):
            no_ev += 1
    assert total_cells == 4392
    assert no_ev == 120


def test_style_catalog_item_metadata_and_125_126_exclusion() -> None:
    mod, registry, by_id = _load_style_context()
    allowed_owners = set(mod.CatalogItemOwner)
    allowed_scopes = set(mod.CatalogItemScope)
    allowed_fallbacks = set(mod.FallbackKind)
    allowed_predicates = set(mod.CapacityPredicateId)
    allowed_rays = set(mod.RayEffectKind)
    allowed_targets = set(mod.ExportTargetKind)
    for item in registry.items:
        assert item.owner in allowed_owners
        assert item.scope in allowed_scopes
        assert item.fallback_policy in allowed_fallbacks
        assert item.geometry_predicate_id in allowed_predicates
        assert item.affects_rays in allowed_rays
        assert item.export_targets
        assert set(item.export_targets) <= allowed_targets
        assert all(1 <= dep <= 183 for dep in (*item.requires, *item.excludes))
    assert 126 in by_id[125].excludes
    assert 125 in by_id[126].excludes


def test_resolve_profile_recipe_honesty_across_all_24_profiles() -> None:
    mod, registry, by_id = _load_style_context()
    unattested = {mod.CellEvidenceCode.HYPOTHESIS_H, mod.CellEvidenceCode.UNATTESTED}
    for profile_id in range(1, 25):
        recipe = mod.resolve_profile_recipe(registry, profile_id)
        assert recipe == mod.resolve_profile_recipe(registry, profile_id)
        assert len(recipe) == 183
        for row in recipe:
            item = by_id[row.item_id]
            raw = item.evidence_by_profile[str(profile_id)]
            if raw in unattested:
                assert row.origin is mod.RecipeOrigin.DETERMINISTIC_FALLBACK
                expected_enabled = item.fallback_policy is mod.FallbackKind.BASE_CONSTRUCTIVE
                assert row.enabled is expected_enabled
            else:
                assert row.origin is mod.RecipeOrigin.ATTESTED_SOURCE
                assert row.enabled is True


def test_resolve_profile_recipe_overrides_and_conflicts() -> None:
    mod = _style_module()
    registry = mod.load_style_registry()
    target = next(
        item.item_id
        for item in registry.items
        if item.evidence_by_profile["6"] is mod.CellEvidenceCode.UNATTESTED
    )
    recipe = mod.resolve_profile_recipe(registry, 6, user_override_ids=frozenset({target}))
    by_id = {row.item_id: row for row in recipe}
    assert by_id[target].origin is mod.RecipeOrigin.DIRECT_USER_OVERRIDE
    assert by_id[target].enabled is True
    with pytest.raises(ValueError):
        mod.resolve_profile_recipe(registry, 6, user_override_ids=frozenset({125, 126}))
    with pytest.raises(ValueError):
        mod.resolve_profile_recipe(registry, 0)
    with pytest.raises(ValueError):
        mod.resolve_profile_recipe(registry, 25)


@pytest.mark.parametrize(
    ("predicate_name", "bad_field", "bad_value"),
    [
        ("SHUTTER_SIDE_PIER", "left_pier_m", 0.2),
        ("HEAD_CLEARANCE", "head_clearance_m", 0.1),
        ("SILL_HEIGHT", "sill_height_m", 0.2),
        ("PORTAL_SPAN", "span_width_m", 1.0),
    ],
)
def test_capacity_predicates_pass_and_fail_with_reason(
    predicate_name: str,
    bad_field: str,
    bad_value: float,
) -> None:
    mod = _style_module()
    predicate = mod.CapacityPredicateId[predicate_name]
    good_slot = mod.SlotGeometryProbe(**_base_slot())
    ok, _ = mod.evaluate_capacity_predicate(predicate, good_slot)
    assert ok is True
    bad_kwargs = _base_slot()
    bad_kwargs[bad_field] = bad_value
    bad_slot = mod.SlotGeometryProbe(**bad_kwargs)
    rejected, reason = mod.evaluate_capacity_predicate(predicate, bad_slot)
    assert rejected is False
    assert isinstance(reason, str) and reason.strip()


def test_scenario_migration_registry_matches_406_index() -> None:
    mod = _migration_module()
    _require_data_resource("migration_406.json")
    index = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
    registry = mod.load_scenario_migration_registry()
    assert registry.baseline_revision == BASELINE_REV
    assert len(registry.entries) == 406
    expected_keys = {
        (s["spec"], s["requirement"], s["scenario"], s["sha256"]) for s in index["scenarios"]
    }
    actual_keys = {
        (e.spec, e.requirement, e.scenario, e.sha256) for e in registry.entries
    }
    assert actual_keys == expected_keys
    assert [p.value for p in mod.ProvenanceMark] == ["[замер]", "[код]", "[дыра]"]
    for entry in registry.entries:
        assert entry.disposition in set(mod.ScenarioDisposition)
        assert entry.provenance in set(mod.ProvenanceMark)
        assert entry.target_spec.startswith("lume-")
        assert entry.rationale.strip()
    _assert_frozen_strict(registry, "baseline_revision", "0" * 40)


def test_scenario_migration_key_classifications() -> None:
    mod = _migration_module()
    registry = mod.load_scenario_migration_registry()
    by_key = {(e.spec, e.requirement, e.scenario): e for e in registry.entries}
    for key in OUT_OF_SCOPE_KEYS:
        assert by_key[key].disposition is mod.ScenarioDisposition.OUT_OF_SCOPE_V2
    chimney = by_key[("facade", "Высота трубы", "Труба на плоской крыше")]
    assert chimney.provenance is mod.ProvenanceMark.HOLE
    assert chimney.disposition is mod.ScenarioDisposition.CHANGE
    window_sizes = by_key[("generation", "Типоразмеры окон дома", "Три типоразмера")]
    assert window_sizes.provenance is mod.ProvenanceMark.HOLE
    assert window_sizes.disposition in {
        mod.ScenarioDisposition.RETIRE,
        mod.ScenarioDisposition.CHANGE,
    }


def test_scenario_migration_added_v2_scenarios() -> None:
    mod = _migration_module()
    registry = mod.load_scenario_migration_registry()
    assert len(registry.added_v2_scenarios) >= 8
    corpus = "\n".join(
        f"{item.scenario_id} {item.target_spec} {item.summary}"
        for item in registry.added_v2_scenarios
    )
    for marker in REQUIRED_V2_MARKERS:
        assert marker in corpus, f"в added_v2_scenarios отсутствует маркер {marker}"


def test_interface_registry_cli_20_and_studio_8() -> None:
    mod = _migration_module()
    _require_data_resource("cli_studio_registry.json")
    registry = mod.load_interface_registry()
    assert len(registry.cli_commands) == 20
    cli_by_name = {cmd.name: cmd for cmd in registry.cli_commands}
    assert set(cli_by_name) == EXPECTED_CLI_COMMANDS
    for cmd in registry.cli_commands:
        assert cmd.exit_codes
    for name, flags in CLI_REQUIRED_FLAGS.items():
        assert set(flags) <= set(cli_by_name[name].required_flags)
    assert len(registry.studio_routes) == 8
    route_by_path = {route.path: route for route in registry.studio_routes}
    assert set(route_by_path) == EXPECTED_STUDIO_ROUTES
    for path, guarantee in ROUTE_GUARANTEES.items():
        assert guarantee in route_by_path[path].guarantees
    _assert_frozen_strict(registry, "cli_commands", ())
