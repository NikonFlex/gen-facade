"""TDD-тесты новой поисковой архитектуры v2 (фрагменты, точные понятия, каналы, диагностика)."""

from __future__ import annotations

from pathlib import Path


def _build_svc(repo: Path, state_dir: Path):
    from research_memory.service import MemoryService

    svc = MemoryService(repo_root=repo, state_dir=state_dir)
    svc.build_index()
    return svc


def test_long_document_tail_section_is_found_without_truncation(tmp_path: Path):
    repo = tmp_path / "repo"
    target = repo / "docs" / "research" / "long_study.md"
    target.parent.mkdir(parents=True)
    padding = ("Обычный абзац с общими словами о фасаде и плане.\n\n") * 650
    target.write_text(
        f"# Длинное исследование\n\n{padding}\n## Финальный вывод по редкой метрике\n\n"
        "Редкий термин кванториум-альфа проверен на 12 домах.\n",
        encoding="utf-8",
    )
    svc = _build_svc(repo, tmp_path / "rm")
    hits = svc.search("кванториум-альфа", limit=5)
    assert hits and hits[0].path == "docs/research/long_study.md"
    assert "кванториум-альфа" in hits[0].snippet.lower()


def test_concept_expansion_rejects_false_substring_match():
    from research_memory.text import expand_concepts

    expanded = expand_concepts("Как получить три разных полноценных фасада отталкиванием?")
    assert "ray_physics" not in expanded
    assert "луч" not in expanded
    assert "освещенность" not in expanded
    assert "diversity_repulsion" in expanded


def test_incoming_link_description_boosts_target_document(tmp_path: Path):
    repo = tmp_path / "repo"
    (repo / "docs").mkdir(parents=True)
    (repo / "docs" / "catalog.md").write_text(
        "# Каталог\n\nКраткая заметка.\n", encoding="utf-8"
    )
    (repo / "docs" / "README.md").write_text(
        "# Указатель\n\n"
        "- [Сводный реестр проверенных фасадов и калибровки](catalog.md) — подробное описание.\n",
        encoding="utf-8",
    )
    svc = _build_svc(repo, tmp_path / "rm")
    hits = svc.search("Сводный реестр проверенных фасадов и калибровки", limit=5)
    assert hits and hits[0].path == "docs/catalog.md"


def _make_docs(tmp_path: Path, files: dict[str, str]):
    repo = tmp_path / "repo"
    for rel, content in files.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(content, encoding="utf-8")
    return _build_svc(repo, tmp_path / "rm")


def test_primary_source_beats_passing_mention(tmp_path: Path):
    svc = _make_docs(
        tmp_path,
        {
            "docs/research/primary.md": (
                "# Полихромный анализ фасадов\n\n"
                "Подробная методика полихромного анализа и измерения контраста.\n"
            ),
            "docs/tasks/gf-0100.md": (
                "# gf#100 — Другая задача\n\n"
                "В тексте один раз упомянут полихромный анализ без деталей.\n"
            ),
        },
    )
    hits = svc.search("полихромный анализ", limit=5)
    assert hits and hits[0].path == "docs/research/primary.md"


def test_diagnostic_mode_reports_channels_and_triggered_concepts(tmp_path: Path):
    svc = _make_docs(
        tmp_path,
        {
            "docs/research/alpha.md": (
                "# Отталкивание вариантов DPP\n\nПроверка разнообразия и строгих троек.\n"
            ),
        },
    )
    diag = svc.diagnose_search("Как получить три разных фасада отталкиванием?", limit=5)
    assert "ray_physics" not in diag["concepts"]
    assert "diversity_repulsion" in diag["concepts"]
    assert diag["hits"]
    assert "channels" in diag["hits"][0]
    assert diag["hits"][0]["path"] == "docs/research/alpha.md"


def test_duplicate_versions_collapse_by_path_in_top_results(tmp_path: Path):
    svc = _make_docs(
        tmp_path,
        {
            "docs/research/one.md": "# Уникальный опыт омега\n\nОписание метода омега.\n",
            "docs/research/two.md": "# Смежный отчёт омега\n\nСравнение с методом омега.\n",
        },
    )
    hits = svc.search("метод омега", limit=5)
    paths = [h.path for h in hits]
    assert len(paths) == len(set(paths))
    assert "docs/research/one.md" in paths
    assert "docs/research/two.md" in paths
