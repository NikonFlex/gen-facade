"""Замороженная контрольная выборка из 50 реальных источников без утечки ответов."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
BENCHMARK = ROOT / "tests" / "fixtures" / "research_memory_eval_50.json"
ACCEPTANCE_BENCHMARK = ROOT / "tests" / "fixtures" / "research_memory_acceptance_50.json"


def _load_cases(path: Path = BENCHMARK) -> tuple[int, list[dict]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return int(data["min_hits_top5"]), list(data["cases"])


@pytest.mark.parametrize("bench_path", [BENCHMARK, ACCEPTANCE_BENCHMARK])
def test_benchmark_has_50_distinct_existing_sources_without_answer_leakage(bench_path):
    min_hits, cases = _load_cases(bench_path)
    assert len(cases) == 50
    assert min_hits == 48
    expected_paths = [case["expected_path"] for case in cases]
    assert len(set(expected_paths)) == 50
    for case in cases:
        target = ROOT / case["expected_path"]
        assert target.is_file(), f"missing real source: {case['expected_path']}"
        query = case["question"].lower()
        stem = target.stem.lower()
        # Не допускаем утечки имени файла или номера задачи в вопросе
        assert stem not in query, f"filename stem leaked in {case['id']}: {stem}"
        assert not re.search(r"gf#?\d{3,4}", query), f"task id leaked in {case['id']}: {query}"


@pytest.fixture(scope="module")
def built_service(tmp_path_factory):
    from research_memory.service import MemoryService

    state_dir = tmp_path_factory.mktemp("rm-eval-state")
    svc = MemoryService(repo_root=ROOT, state_dir=state_dir)
    svc.build_index()
    return svc


def _run_eval(svc, bench_path: Path) -> None:
    min_hits, cases = _load_cases(bench_path)

    hits_hybrid = 0
    hits_lexical = 0
    misses: list[dict] = []
    for case in cases:
        expected = case["expected_path"]
        hybrid = svc.search(case["question"], limit=5, mode="hybrid")
        lexical = svc.search(case["question"], limit=5, mode="lexical")
        hybrid_paths = [hit.path for hit in hybrid]
        lexical_paths = [hit.path for hit in lexical]
        if expected in hybrid_paths:
            hits_hybrid += 1
        else:
            misses.append({"id": case["id"], "expected": expected, "got": hybrid_paths})
        if expected in lexical_paths:
            hits_lexical += 1

    assert hits_hybrid >= min_hits, (
        f"{bench_path.name}: hybrid top-5={hits_hybrid}/50 < {min_hits}; "
        f"lexical={hits_lexical}/50; misses={misses}"
    )
    assert hits_hybrid >= hits_lexical


def test_search_eval_50_hits_threshold_and_beats_lexical_baseline(built_service):
    _run_eval(built_service, BENCHMARK)


def test_search_acceptance_50_hits_threshold_and_beats_lexical_baseline(built_service):
    _run_eval(built_service, ACCEPTANCE_BENCHMARK)


def test_dpp_paraphrase_returns_gf863_with_conditions_and_outcomes(built_service):
    hits = built_service.search(
        "Как получить три разных полноценных фасада отталкиванием вариантов?",
        limit=5,
    )
    assert hits
    gf863_hits = [h for h in hits if "gf863-results.md" in h.path]
    assert gf863_hits, f"expected gf863-results.md in top-5, got {[h.path for h in hits]}"
    entry = gf863_hits[0]
    combined = f"{entry.title} {entry.snippet} {entry.conditions} {entry.outcome}"
    assert "dpp" in combined.lower()
    assert "27/48" in combined or ("27" in combined and "48" in combined)
    assert "34/48" in combined or ("34" in combined and "независим" in combined.lower())
    assert "независим" in combined.lower()
    assert entry.limitations
    assert entry.score > 0
