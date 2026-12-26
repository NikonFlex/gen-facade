"""Красные тесты: lume-seed, запрет genfacade->lume и сторож LUME_CLEAN_ROOM (gf#876)."""

from __future__ import annotations

import importlib
import importlib.util
import shutil
import sys
import tomllib
import typing
from collections.abc import Mapping
from enum import StrEnum
from pathlib import Path
from types import ModuleType

import numpy
import pytest
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[2]
SEED_PATH = ROOT / "docs" / "agents" / "lume-seed.py"
GUARD_PATH = ROOT / ".agents" / "guards" / "guard.py"
CODE_MD = ROOT / "docs" / "agents" / "code.md"
PYPROJECT = ROOT / "pyproject.toml"
MIN_SEED_LINES = 55
MAX_SEED_LINES = 85

CLEAN_ROOM_DENY_CASES = [
    pytest.param("path", str(ROOT / "genfacade/cli.py"), id="abs-path-genfacade-cli"),
    pytest.param("path", "genfacade/pipeline.py", id="rel-path-genfacade-pipeline"),
    pytest.param("command", "cat genfacade/cli.py", id="cmd-cat"),
    pytest.param("command", "rg schema ./genfacade", id="cmd-rg"),
    pytest.param("command", "git show HEAD:genfacade/cli.py", id="cmd-git-show"),
    pytest.param(
        "command", 'python3 -c "from genfacade import cli"', id="cmd-python-import",
    ),
]
CLEAN_ROOM_ALLOW_CASES = [
    pytest.param("path", str(ROOT / "lume/cli.py"), id="path-lume-cli"),
    pytest.param("path", str(ROOT / "docs/agents/lume-seed.py"), id="path-lume-seed"),
    pytest.param("command", "pytest -q tests/lume", id="cmd-pytest-lume"),
    pytest.param("command", "sh tools/check.sh --fast", id="cmd-check-fast"),
    pytest.param("command", "lint-imports", id="cmd-lint-imports"),
]
SAMPLE_CONTRACT_INIT = (
    "import json\n"
    "from importlib import resources\n"
    "from pydantic import BaseModel\n\n"
    "class SampleContract(BaseModel):\n"
    "    ok: bool\n\n"
    "def load_sample() -> SampleContract:\n"
    '    raw = resources.files("lume.contracts.data").joinpath("sample.json")\n'
    '    return SampleContract.model_validate(json.loads(raw.read_text(encoding="utf-8")))\n\n'
    "SAMPLE = load_sample()\n"
)


def _load_module(name: str, path: Path) -> ModuleType:
    assert path.is_file(), f"не найден файл {path}"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None, f"не удалось загрузить spec {path}"
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _load_seed() -> ModuleType:
    return _load_module("_lume_seed_under_test", SEED_PATH)


def _load_guard(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    monkeypatch.syspath_prepend(str(ROOT / "tools"))
    return _load_module("_guard_clean_room_test", GUARD_PATH)


def _load_pyproject() -> dict[str, typing.Any]:
    return tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))


def _find_seed_model(seed: ModuleType) -> type[BaseModel]:
    models = [
        obj
        for obj in vars(seed).values()
        if isinstance(obj, type)
        and issubclass(obj, BaseModel)
        and obj is not BaseModel
        and obj.__module__ == seed.__name__
    ]
    assert models, "lume-seed.py обязан экспортировать замороженную Pydantic-модель"
    return models[0]


def _find_enum_fields(
    model_cls: type[BaseModel], state_cls: type[StrEnum], refusal_cls: type[StrEnum],
) -> tuple[str, str]:
    state_fields = [n for n, f in model_cls.model_fields.items() if f.annotation is state_cls]
    refusal_fields = [
        n
        for n, f in model_cls.model_fields.items()
        if f.annotation is refusal_cls or refusal_cls in typing.get_args(f.annotation)
    ]
    assert state_fields, f"в {model_cls.__name__} нет поля типа {state_cls.__name__}"
    assert refusal_fields, f"в {model_cls.__name__} нет поля типа {refusal_cls.__name__}"
    return state_fields[0], refusal_fields[0]


def _extract_seed_types(
    seed: ModuleType,
) -> tuple[type[BaseModel], type[StrEnum], type[StrEnum], type[StrEnum]]:
    model_cls = _find_seed_model(seed)
    refusal_cls = getattr(seed, "RefusalCode", None)
    assert isinstance(refusal_cls, type) and issubclass(refusal_cls, StrEnum)
    assert len(refusal_cls) >= 1, "RefusalCode обязан содержать хотя бы один код"
    transitions = getattr(seed, "TRANSITIONS", None)
    assert isinstance(transitions, Mapping) and len(transitions) >= 2
    first_state, first_event = next(iter(transitions))
    assert isinstance(first_state, StrEnum) and isinstance(first_event, StrEnum)
    return model_cls, type(first_state), type(first_event), refusal_cls


def _partition_transitions(
    seed: ModuleType, model_cls: type[BaseModel], state_field: str,
) -> tuple[list[tuple[object, object, object]], list[tuple[object, object, object]]]:
    normal: list[tuple[object, object, object]] = []
    refusal: list[tuple[object, object, object]] = []
    for (src, event), dst in seed.TRANSITIONS.items():
        record = model_cls(**{state_field: src})
        try:
            updated = seed.advance(record, event)
        except ValueError:
            refusal.append((src, event, dst))
            continue
        assert getattr(updated, state_field) is dst
        assert getattr(record, state_field) is src
        normal.append((src, event, dst))
    return normal, refusal


def _build_wheel_repo(tmp_path: Path, imports: tuple[str, ...]) -> Path:
    repo = tmp_path / "mini_repo"
    repo.mkdir()
    shutil.copy2(PYPROJECT, repo / "pyproject.toml")
    (repo / "README.md").write_text("clean-room wheel smoke\n", encoding="utf-8")
    for pkg in imports:
        pkg_dir = repo / Path(*pkg.split("."))
        pkg_dir.mkdir(parents=True, exist_ok=True)
        (pkg_dir / "__init__.py").write_text("", encoding="utf-8")
    (repo / "lume" / "cli" / "__init__.py").write_text(
        'def main() -> int:\n    print("lume 0.1.0")\n    return 0\n', encoding="utf-8",
    )
    data_dir = repo / "lume" / "contracts" / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "__init__.py").write_text("", encoding="utf-8")
    (data_dir / "sample.json").write_text('{"ok": true}\n', encoding="utf-8")
    (repo / "lume" / "contracts" / "__init__.py").write_text(
        SAMPLE_CONTRACT_INIT, encoding="utf-8",
    )
    return repo


def _make_call(guard: ModuleType, kind: str, value: str):
    return guard.Call(**{kind: value})


def test_seed_exists_line_count_and_header():
    """Затравка docs/agents/lume-seed.py содержит 55..85 строк и ключевую пометку."""
    assert SEED_PATH.is_file(), f"не найден {SEED_PATH}"
    text = SEED_PATH.read_text(encoding="utf-8")
    line_count = len(text.splitlines())
    assert MIN_SEED_LINES <= line_count <= MAX_SEED_LINES, (
        f"ожидалось {MIN_SEED_LINES}..{MAX_SEED_LINES} строк, получено {line_count}"
    )
    assert "Повтори устройство, а не имена" in text


def test_seed_exports_frozen_model_enums_and_rng_protocol():
    """Затравка экспортирует frozen-модель, StrEnum, TRANSITIONS, advance и @runtime_checkable."""
    seed = _load_seed()
    model_cls, _, _, _ = _extract_seed_types(seed)
    assert model_cls.model_config.get("frozen") is True
    assert model_cls.model_config.get("extra") == "forbid"
    assert callable(getattr(seed, "advance", None))
    rng_proto = getattr(seed, "Rng", None)
    assert isinstance(rng_proto, type) and getattr(rng_proto, "_is_runtime_protocol", False)
    assert isinstance(numpy.random.default_rng(7), rng_proto)


def test_seed_advance_enforces_transition_table_and_refusal_rules():
    """advance() проверяет таблицу TRANSITIONS и обязательность/запрет RefusalCode."""
    seed = _load_seed()
    model_cls, state_cls, event_cls, refusal_cls = _extract_seed_types(seed)
    state_field, refusal_field = _find_enum_fields(model_cls, state_cls, refusal_cls)
    normal, refusal = _partition_transitions(seed, model_cls, state_field)
    assert normal, "в TRANSITIONS должен быть хотя бы один обычный переход"
    assert refusal, "в TRANSITIONS должен быть хотя бы один переход в состояние отказа"
    first_refusal = next(iter(refusal_cls))
    src_ok, ev_ok, _ = normal[0]
    with pytest.raises(ValueError):
        seed.advance(model_cls(**{state_field: src_ok}), ev_ok, refusal=first_refusal)
    src_bad, ev_bad, dst_bad = refusal[0]
    failed = seed.advance(model_cls(**{state_field: src_bad}), ev_bad, refusal=first_refusal)
    assert getattr(failed, state_field) is dst_bad
    assert getattr(failed, refusal_field) is first_refusal
    forbidden = next(
        (s, e) for s in state_cls for e in event_cls if (s, e) not in seed.TRANSITIONS
    )
    with pytest.raises(ValueError):
        seed.advance(model_cls(**{state_field: forbidden[0]}), forbidden[1])


def test_seed_passes_lume_ast_guards(tmp_path: Path):
    """tools.lume_ast_guards.scan_root не находит нарушений в копии lume-seed.py."""
    assert SEED_PATH.is_file(), f"не найден {SEED_PATH}"
    shutil.copy2(SEED_PATH, tmp_path / SEED_PATH.name)
    lume_ast_guards = importlib.import_module("tools.lume_ast_guards")
    assert lume_ast_guards.scan_root(tmp_path) == []


def test_code_md_documents_clean_room_and_markers():
    """docs/agents/code.md фиксирует lume-seed.py, LUME_CLEAN_ROOM=1 и метки переноса."""
    text = CODE_MD.read_text(encoding="utf-8")
    for required in ("docs/agents/lume-seed.py", "LUME_CLEAN_ROOM=1", "[замер]", "[код]", "[дыра]"):
        assert required in text, f"в docs/agents/code.md отсутствует {required!r}"


def test_agent_rules_are_synced(monkeypatch: pytest.MonkeyPatch):
    """Копии правил сред совпадают с docs/agents/code.md."""
    monkeypatch.syspath_prepend(str(ROOT / "tools"))
    agent_rules = importlib.import_module("tools.agent_rules")
    assert agent_rules.run(ROOT, write=False) == []


def test_pyproject_genfacade_no_lume_contract():
    """pyproject.toml задаёт обратный запрет импорта genfacade -> lume."""
    contracts = _load_pyproject()["tool"]["importlinter"]["contracts"]
    matches = [item for item in contracts if item.get("id") == "genfacade-no-lume"]
    assert len(matches) == 1, "ожидался единственный контракт genfacade-no-lume"
    contract = matches[0]
    assert contract.get("type") == "forbidden"
    assert contract.get("source_modules") == ["genfacade"]
    assert contract.get("forbidden_modules") == ["lume"]


def test_pyproject_lume_contracts_package_data():
    """В pyproject.toml указаны точные пакеты package-data для JSON-реестров lume.contracts."""
    pkg_data = _load_pyproject()["tool"]["setuptools"]["package-data"]
    assert "lume*" not in pkg_data, "wildcard 'lume*' не работает в setuptools 68.1.2"
    assert pkg_data.get("lume.contracts") == ["data/*.json"]
    assert pkg_data.get("lume.contracts.data") == ["*.json"]


@pytest.mark.slow
def test_wheel_smoke_installs_pydantic_and_package_data(tmp_path: Path):
    """wheel_smoke успешно ставит wheel с зависимостью pydantic и JSON из lume.contracts.data."""
    wheel_smoke = importlib.import_module("tools.wheel_smoke")
    repo = _build_wheel_repo(tmp_path, wheel_smoke.LUME_IMPORTS)
    assert wheel_smoke.run_wheel_smoke(repo) == 0


def _assert_clean_room_verdict(
    monkeypatch: pytest.MonkeyPatch, kind: str, value: str, expected_deny: bool,
) -> None:
    monkeypatch.setenv("LUME_CLEAN_ROOM", "1")
    guard = _load_guard(monkeypatch)
    verdict, reason = guard.decide(_make_call(guard, kind, value), ROOT)
    expected = guard.Verdict.DENY if expected_deny else guard.Verdict.ALLOW
    assert verdict is expected, f"ожидался {expected} для {kind}={value!r}: {reason}"
    if expected_deny:
        assert reason, "при отказе clean_room должна быть непустая причина"


@pytest.mark.parametrize(("kind", "value"), CLEAN_ROOM_DENY_CASES)
def test_clean_room_denies_genfacade_reads(
    monkeypatch: pytest.MonkeyPatch, kind: str, value: str,
):
    """При LUME_CLEAN_ROOM=1 сторож блокирует чтение, поиск и импорт genfacade."""
    _assert_clean_room_verdict(monkeypatch, kind, value, expected_deny=True)


@pytest.mark.parametrize(("kind", "value"), CLEAN_ROOM_ALLOW_CASES)
def test_clean_room_allows_lume_and_gates(
    monkeypatch: pytest.MonkeyPatch, kind: str, value: str,
):
    """При LUME_CLEAN_ROOM=1 сторож пропускает чтение lume/, затравки и штатные проверки."""
    _assert_clean_room_verdict(monkeypatch, kind, value, expected_deny=False)


def test_clean_room_inactive_allows_genfacade(monkeypatch: pytest.MonkeyPatch):
    """Без LUME_CLEAN_ROOM чтение genfacade/cli.py остаётся разрешённым."""
    monkeypatch.delenv("LUME_CLEAN_ROOM", raising=False)
    guard = _load_guard(monkeypatch)
    verdict, reason = guard.decide(guard.Call(path=str(ROOT / "genfacade/cli.py")), ROOT)
    assert verdict is guard.Verdict.ALLOW, f"ожидался ALLOW без LUME_CLEAN_ROOM: {reason}"
