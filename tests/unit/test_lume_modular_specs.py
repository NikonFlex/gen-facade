"""Контрактные тесты формализации ДП/SMC и 15 модульных спек LUME-2 (gf#879)."""

from __future__ import annotations

import importlib
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FORMALISM_REL = "docs/research/dp-smc-formalism.md"
FORMALISM_PATH = ROOT / FORMALISM_REL
SPECS_DIR = ROOT / "openspec" / "specs"
UNVERIFIED_TAG = "[" + "не проверено]"

REQUIRED_ANCHORS = (
    "src-целевое-распределение-трёх-тактов",
    "src-условный-дп-и-ancestral-sampling",
    "src-траекторный-smc-и-веса-частиц",
    "src-целочисленные-микролюксы-и-классы-затенения",
    "src-декомпозиция-сертификатов-и-статусы-поиска",
    "src-микростенд-полного-перебора",
)

LUME_SPEC_MODULES = (
    "contracts",
    "ingest",
    "geometry",
    "rays",
    "metrics-core",
    "inference",
    "intent",
    "compiler",
    "model",
    "cad",
    "data",
    "pipeline",
    "studio",
    "cli",
    "bench",
)

PROCESS_PURPOSE = re.compile(r"^## Purpose\s*\nТип: процесс\.", re.M)
REQ_SPLIT = re.compile(r"^### Requirement:\s*(.+?)\s*$", re.M)
SCENARIO_SPLIT = re.compile(r"^#### Scenario:\s*(.+?)\s*$", re.M)
SRC_LINE_PAT = re.compile(r"^\*\*Источник:\*\*.*docs/research/", re.M)


def _split_requirements(spec_text: str) -> list[tuple[str, str]]:
    match = re.search(r"^## Requirements\s*$(.*?)(?=^## |\Z)", spec_text, re.M | re.S)
    assert match is not None, "в спеке отсутствует раздел '## Requirements'"
    parts = REQ_SPLIT.split(match.group(1))
    return list(zip(parts[1::2], parts[2::2], strict=True))


def _assert_scenarios_present(module: str, req_title: str, req_body: str) -> None:
    parts = SCENARIO_SPLIT.split(req_body)
    scenarios = list(zip(parts[1::2], parts[2::2], strict=True))
    assert scenarios, f"lume-{module}: у '{req_title}' нет ни одного Scenario"
    for scn_title, scn_body in scenarios:
        for keyword in ("GIVEN", "WHEN", "THEN"):
            assert re.search(rf"\b{keyword}\b", scn_body), (
                f"lume-{module} / {req_title} / {scn_title}: отсутствует {keyword}"
            )


def test_dp_smc_formalism_anchors_and_no_unverified() -> None:
    assert FORMALISM_PATH.is_file(), f"не найден {FORMALISM_REL}"
    text = FORMALISM_PATH.read_text(encoding="utf-8")
    for anchor in REQUIRED_ANCHORS:
        tag = f'<a id="{anchor}"></a>'
        assert tag in text, f"в {FORMALISM_REL} отсутствует якорь #{anchor}"
    assert UNVERIFIED_TAG not in text.lower(), (
        f"в {FORMALISM_REL} не должно быть маркера {UNVERIFIED_TAG}"
    )


@pytest.mark.parametrize("module", LUME_SPEC_MODULES)
def test_lume_modular_spec_structure(module: str) -> None:
    spec_path = SPECS_DIR / f"lume-{module}" / "spec.md"
    assert spec_path.is_file(), f"не найдена спека {spec_path.relative_to(ROOT)}"
    text = spec_path.read_text(encoding="utf-8")
    assert PROCESS_PURPOSE.search(text), f"lume-{module}: ожидается 'Тип: процесс.' в Purpose"
    reqs = _split_requirements(text)
    assert len(reqs) >= 2, f"lume-{module}: найдено {len(reqs)} требований, требуется >= 2"
    for req_title, req_body in reqs:
        assert SRC_LINE_PAT.search(req_body), (
            f"lume-{module}: требование '{req_title}' без **Источник:** на docs/research/"
        )
        _assert_scenarios_present(module, req_title, req_body)


def test_lume_inference_references_dp_smc_formalism() -> None:
    spec_path = SPECS_DIR / "lume-inference" / "spec.md"
    assert spec_path.is_file(), "не найдена спека openspec/specs/lume-inference/spec.md"
    text = spec_path.read_text(encoding="utf-8")
    assert f"{FORMALISM_REL}#src-" in text, (
        f"lume-inference обязан ссылаться на {FORMALISM_REL}#src-..."
    )


def test_sdd_validators_and_dead_paths_pass(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.syspath_prepend(str(ROOT / "tools"))
    for mod_name in ("spec_check", "source_check", "paths_check"):
        mod = importlib.import_module(mod_name)
        assert mod.run(ROOT) == [], f"{mod_name}.run вернул нарушения"
    req_status = importlib.import_module("req_status")
    assert req_status.run(ROOT, write=False) == [], "req_status.run вернул нарушения"
    context_check = importlib.import_module("context_check")
    cfg = json.loads((ROOT / "tools" / "context_check.json").read_text(encoding="utf-8"))
    cfg["docs"] = [*cfg["docs"], FORMALISM_REL, "openspec/specs/lume-*/spec.md"]
    assert context_check.dead_paths(ROOT, cfg) == [], "context_check.dead_paths нашёл битые пути"
