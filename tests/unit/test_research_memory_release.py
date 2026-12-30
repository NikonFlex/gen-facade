"""Приёмка опубликованных решений на пустой машине."""

import hashlib
import json
from pathlib import Path

import pytest


def test_portable_evidence_in_precheck_and_version_guard(tmp_path: Path) -> None:
    from research_memory.generated.enums import RefusalCode
    from research_memory.service import MemoryService
    from research_memory.state import MemoryRefusal

    directory = tmp_path / "docs" / "research-memory"
    directory.mkdir(parents=True)
    source = directory.parent / "experiment.md"
    quote = "Стабилизация аркады на четырёх планах."
    note = " Стабилизация аркады в поле не проверена."
    source.write_text("# Аркада\n" + quote + note, encoding="utf-8")
    row = {
        "id": "cc-arcade", "stage": "full", "topic": "architecture",
        "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "path": "docs/experiment.md", "locator": "line:2",
        "parts": [
            {"end": len(quote), "verdict": "verified", "reason": "Сверены четыре макета"},
            {"end": len(quote + note), "verdict": "insufficient", "reason": "Нет натурной серии"},
        ],
    }
    registry = directory / "coverage.jsonl"
    signature = registry.with_suffix(".sha256")

    def publish() -> None:
        registry.write_text(json.dumps(row), encoding="utf-8")
        signature.write_text(hashlib.sha256(registry.read_bytes()).hexdigest(), encoding="ascii")

    publish()
    service = MemoryService(repo_root=tmp_path, state_dir=tmp_path / "state")
    service.build_index()
    question = "стабилизация аркады"
    hit = service.search(question)[0]
    assert "cc-arcade#p0" in hit.related_ids
    assert "Сверены четыре макета" in hit.outcome
    assert "Нет натурной серии" in hit.limitations
    check = service.precheck(query=question)
    assert "cc-arcade#p0" in check.context_text
    row["parts"][0]["reason"] = "Исправлено обоснование"
    publish()
    with pytest.raises(MemoryRefusal) as stale:
        service.validate_precheck(check.check_id, protocol_hash="")
    assert stale.value.code == RefusalCode.PRECHECK_STALE
    source.write_text("# Аркада\nИная стабилизация аркады", encoding="utf-8")
    assert "cc-arcade#p0" not in service.search(question)[0].related_ids
    registry.write_text("[]", encoding="ascii")
    with pytest.raises(MemoryRefusal) as corrupted:
        service.search(question)
    assert corrupted.value.code == RefusalCode.INDEX_UNREADABLE


def test_query_selects_applicable_cards_in_a_mixed_report(tmp_path: Path) -> None:
    from research_memory.service import MemoryService

    docs = tmp_path / "docs"
    registry = docs / "research-memory"
    registry.mkdir(parents=True)
    source = docs / "report.md"
    source.write_text("# Контроль\nАркада\nПалитра\nDPP\nDPP сравнение", encoding="utf-8")
    cards = []
    for key, word, line in (
        ("a", "Аркада", 2), ("z", "Палитра", 3),
        ("b", "DPP", 4), ("c", "DPP сравнение", 5),
    ):
        cards.append({
            "record_id": key, "title": word, "kind": "experiment", "verdict": "verified",
            "topic": "architecture", "evidence_class": "observation", "body": word,
            "source_path": "docs/report.md", "locator": f"line:{line}", "quote": word,
            "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            "applicability": f"{word} в тесте", "revision_trigger": "Новая версия",
        })
    (registry / "memory_cards.json").write_text(
        json.dumps({"schema_version": "1.0.0", "cards": cards}), encoding="utf-8"
    )
    service = MemoryService(repo_root=tmp_path, state_dir=tmp_path / "state")
    service.build_index()
    hit = service.search("палитра")[0]
    assert "Палитра" in hit.conditions
    assert "Аркада" not in hit.conditions
    assert "Аркада" not in hit.outcome
    assert set(service.search("DPP сравнение")[0].related_ids) == {"b", "c"}
