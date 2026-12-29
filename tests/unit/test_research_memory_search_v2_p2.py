"""Красные/зелёные тесты Search v2 вариант 2 (общность, без путей бенчмарка)."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from research_memory.service import MemoryService


def _build_repo_svc(tmp_path: Path, files: dict[str, str]) -> MemoryService:
    from research_memory.service import MemoryService
    root = tmp_path / "repo"
    root.mkdir(parents=True, exist_ok=True)
    for rel_path, body in files.items():
        dst = root.joinpath(rel_path)
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(body, encoding="utf-8")
    svc = MemoryService(repo_root=root, state_dir=tmp_path / "state")
    svc.build_index()
    return svc


def test_inflected_russian_triggers_same_concepts_as_nominative() -> None:
    """Падежные формы и составные числительные не ломают сопоставление понятий."""
    from research_memory.text import match_concepts
    c_nom, _ = match_concepts("трехмерный набор данных разметка")
    c_inf, _ = match_concepts("трехмерных построек размечать компоненты")
    assert "dataset_3d" in c_nom
    assert "dataset_3d" in c_inf
    assert "annotation_labeling" in c_inf
    assert "dataset_corpus" in c_nom


def test_compound_russian_numerals_normalized_at_query_time() -> None:
    """Составные числительные вроде 'сорока восьми' переводятся в '48'."""
    from research_memory.text import normalize_query_numbers
    nums = normalize_query_numbers(["на", "сорок", "восемь", "план"])
    assert "48" in nums
    nums_inf = normalize_query_numbers(["из", "двадцать", "пять", "зданий"])
    assert "25" in nums_inf


def test_authoritative_catalog_doc_beats_noisy_task_mentions(tmp_path: Path) -> None:
    """Канал каталога и заголовка ставит первичный документ выше шумной задачи."""
    svc = _build_repo_svc(
        tmp_path,
        {
            "docs/research/entity-alpha.md": (
                "# EntityAlpha: Learning to Label 3D Components\n\n"
                "Краткая карточка корпуса для разметки трёхмерных объектов.\n"
            ),
            "docs/tasks/gf-0999.md": (
                "# gf#999 — Большой журнал отладки\n\n"
                + ("упоминание компонента и разметки построек в тесте\n" * 40)
            ),
            "docs/papers.md": (
                "# Литература\n\n"
                "- [EntityAlpha](research/entity-alpha.md) — набор данных "
                "для разметки компонентов трёхмерных зданий.\n"
            ),
        },
    )
    hits = svc.search("Какой набор данных учит размечать компоненты трёхмерных зданий?", limit=5)
    assert hits
    assert hits[0].path == "docs/research/entity-alpha.md"
    assert any(h.path == "docs/tasks/gf-0999.md" for h in hits) or len(hits) >= 2


def test_top_level_canonical_doc_beats_multiple_task_logs(tmp_path: Path) -> None:
    """Актуальный документ верхнего уровня документации важнее заметок задач."""
    svc = _build_repo_svc(
        tmp_path,
        {
            "docs/corpora.md": (
                "# Корпуса и выборки\n\n"
                "Сводный каталог всех доступных наборов данных, разбиений и лицензий.\n"
            ),
            "docs/tasks/gf-0101.md": (
                "# gf#101 — Скачивание\n\nНабор данных лицензии разбиения проверка.\n"
            ),
            "docs/tasks/gf-0102.md": (
                "# gf#102 — Конверсия\n\nНабор данных лицензии разбиения конверсия.\n"
            ),
            "docs/tasks/gf-0103.md": (
                "# gf#103 — Очистка\n\nНабор данных лицензии разбиения очистка.\n"
            ),
        },
    )
    hits = svc.search("Где описан сводный каталог наборов данных и лицензий?", limit=5)
    assert hits
    assert hits[0].path == "docs/corpora.md"


def test_snippet_built_only_for_final_top_limit(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """SearchHit и сниппет строятся только после отбора top-limit, а не для всех кандидатов."""
    files = {
        f"docs/research/doc-{i:02d}.md": (
            f"# Документ {i}\n\n"
            "Общая терминология геометрической решётки фасада.\n"
        )
        for i in range(12)
    }
    svc = _build_repo_svc(tmp_path, files)

    from research_memory import service

    calls = 0
    orig = service._snippet_from_body

    def counted_snippet(body: str, q_tokens: set[str]) -> str:
        nonlocal calls
        calls += 1
        return orig(body, q_tokens)

    monkeypatch.setattr(service, "_snippet_from_body", counted_snippet)
    hits = svc.search("геометрическая решётка фасада", limit=3)
    assert len(hits) == 3
    assert calls <= 3
