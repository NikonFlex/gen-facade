"""Unit tests for GF7 policy, Russian prompts, keyword baseline, and CLI runner."""

import json
import math
from pathlib import Path

import pytest

from tools.hybrid.gf7 import policy, run


class FakeQwen:
    """Fake single-prompt Qwen returning scripted 10-digit logits."""

    def __init__(self, responses: list[list[float]]) -> None:
        self.responses = list(responses)
        self.prompts: list[str] = []

    def logits(self, prompts: list[str]) -> list[list[float]]:
        assert len(prompts) == 1, "Must send exactly one prompt per call"
        self.prompts.append(prompts[0])
        return [self.responses.pop(0)]


def _logits(d1: float, d2: float, d3: float) -> list[float]:
    row = [-10.0] * 10
    row[1], row[2], row[3] = d1, d2, d3
    return row


def _sample_row(house_id: str, *, first_ok: bool = True) -> dict:
    base_res = {"living": 120.5, "privateRays": 6, "garden": 3.2}
    trials = []
    for idx in range(9):
        if idx == 0 and not first_ok:
            trials.append(
                {"id": idx, "label": f"t{idx}", "ok": False, "reason": "простенок < 50 см"}
            )
        else:
            trials.append(
                {
                    "id": idx,
                    "label": f"t{idx}",
                    "ok": True,
                    "result": {
                        "living": 140.0 if idx < 3 else 118.0,
                        "privateRays": 2 if 3 <= idx < 6 else 6,
                        "garden": 6.4 if idx >= 6 else 3.2,
                    },
                    "project": {},
                }
            )
    return {"id": house_id, "base": {"project": {}, "result": base_res}, "trials": trials}


def test_ids_same_and_different_tools() -> None:
    assert policy.ids(0, 0) == [0, 1, 2]
    assert policy.ids(1, 1) == [3, 4, 5]
    assert policy.ids(2, 2) == [6, 7, 8]
    assert policy.ids(0, 1) == [0, 3, 4]
    assert policy.ids(1, 2) == [3, 6, 7]
    assert policy.ids(2, 0) == [6, 0, 1]
    with pytest.raises(ValueError):
        policy.ids(3, 0)
    with pytest.raises(ValueError):
        policy.ids(0, -1)


def test_choose_uses_digits_1_2_3_only() -> None:
    # Digit 0 and 9 are huge and must be ignored.
    raw = [99.0, 1.0, 5.0, 2.0, -1.0, -1.0, -1.0, -1.0, -1.0, 99.0]
    assert policy.choose(raw) == 1
    assert policy.choose(_logits(4.0, 1.0, 2.0)) == 0
    assert policy.choose(_logits(1.0, 2.0, 9.0)) == 2
    with pytest.raises(ValueError):
        policy.choose([0.0] * 9)
    with pytest.raises(ValueError):
        policy.choose(_logits(math.nan, 0.0, 0.0))


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Сделайте гостиную максимально светлой, солнца мало.", 0),
        ("Не нужна панорама в сад, главное — больше дневного света в гостиной.", 0),
        ("Очень важно, чтобы с улицы не просматривалась спальня, важна приватность.", 1),
        ("Свет не критичен, приоритет — скрыть спальню от взглядов прохожих.", 1),
        ("Хочу панорамное остекление гостиной с видом на сад и низкий подоконник.", 2),
        ("Вместо приватности спальни важнее окна в пол на террасу и в сад.", 2),
        ("Не нужно закрывать спальню от улицы, но хочется ярче гостиную.", 0),
        ("Главное без обзора спальни с дороги, хотя можно и светлее.", 1),
        ("Сделайте выходной вид в сад через витражную стену гостиной.", 2),
    ],
)
def test_keyword_handles_synonyms_negations_and_priority(text: str, expected: int) -> None:
    assert policy.keyword(text) == expected


def test_prompts_contain_only_allowed_info() -> None:
    req = "Хотим светлую гостиную, но не в ущерб приватности спальни."
    p1 = policy.first_prompt(req)
    assert req in p1
    assert "1" in p1 and "2" in p1 and "3" in p1
    assert "gold" not in p1.lower()

    row_ok = _sample_row("h01", first_ok=True)
    p2_ok = policy.second_prompt(req, 0, row_ok["base"]["result"], row_ok["trials"][0])
    assert req in p2_ok
    assert "120.5" in p2_ok or "120" in p2_ok
    assert "140" in p2_ok
    assert "6" in p2_ok and "3.2" in p2_ok
    assert "проверки пройдены" in p2_ok
    assert "принято" not in p2_ok.lower()
    assert "+30/20/10 см" in p2_ok
    assert "+40/−40/+20 см" in p2_ok
    assert "+30 и ниже, все гостиные +20 и ниже, только ниже" in p2_ok
    assert "следующие две" in p2_ok and "первые две" in p2_ok

    with pytest.raises(ValueError, match="ok"):
        policy.second_prompt(
            req, 0, row_ok["base"]["result"], {"ok": 1, "result": row_ok["base"]["result"]}
        )
    with pytest.raises(ValueError, match="ok"):
        policy.second_prompt(req, 0, row_ok["base"]["result"], {"ok": "true"})

    row_bad = _sample_row("h01", first_ok=False)
    p2_bad = policy.second_prompt(req, 0, row_bad["base"]["result"], row_bad["trials"][0])
    assert "простенок < 50 см" in p2_bad
    assert "отказ" in p2_bad.lower() or "отклон" in p2_bad.lower()


def test_runner_writes_choices_resumes_and_validates(tmp_path: Path) -> None:
    jobs_path = tmp_path / "jobs.json"
    rows_dir = tmp_path / "rows"
    out_dir = tmp_path / "choices"
    rows_dir.mkdir()
    (rows_dir / "h01.json").write_text(json.dumps(_sample_row("h01")), encoding="utf-8")
    (rows_dir / "h02.json").write_text(
        json.dumps(_sample_row("h02", first_ok=False)), encoding="utf-8"
    )
    jobs = [
        {"id": "j01", "house": "h01", "text": "Главное — панорама гостиной в сад."},
        {"id": "j02", "house": "h02", "text": "Больше света в гостиной."},
    ]
    jobs_path.write_text(json.dumps(jobs, ensure_ascii=False), encoding="utf-8")

    fake = FakeQwen(
        [
            _logits(0.0, 0.0, 5.0),
            _logits(4.0, 0.0, 0.0),
            _logits(5.0, 0.0, 0.0),
            _logits(0.0, 5.0, 0.0),
        ]
    )
    paths = run.RunPaths(jobs=jobs_path, rows=rows_dir, out=out_dir)
    processed = run.run_jobs(paths, fake)
    assert processed == 2
    assert len(fake.prompts) == 4

    c1 = json.loads((out_dir / "j01.json").read_text(encoding="utf-8"))
    assert c1["id"] == "j01"
    assert c1["goal"] == 2 and c1["second"] == 0 and c1["keyword"] == 2
    assert len(c1["prompts"]) == 2
    assert len(c1["logits"]) == 2 and len(c1["logits"][0]) == 10
    assert len(c1["seconds"]) == 2 and all(s >= 0.0 for s in c1["seconds"])

    # Resumable: second run skips completed jobs without calling fake Qwen.
    assert run.run_jobs(paths, FakeQwen([])) == 0

    # Rejects job containing gold/goal leakage.
    bad_jobs = tmp_path / "bad_jobs.json"
    bad_jobs.write_text(
        json.dumps([{"id": "j03", "house": "h01", "text": "hi", "goal": 1}]), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="goal"):
        run.run_jobs(run.RunPaths(jobs=bad_jobs, rows=rows_dir, out=tmp_path / "c2"), FakeQwen([]))
