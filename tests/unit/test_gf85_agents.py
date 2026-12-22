import pytest

from tools.hybrid.gf85 import agents


def test_decisions_are_blind_to_gold_and_untried_results():
    assert agents.choose([10, 4, 9, 8], [1, 3]) == 3
    with pytest.raises(ValueError):
        agents.choose([1, 2, float("nan")], [2])
    jobs, gold = agents.jobs()
    assert len(set(j["text"] for j in jobs)) == len(jobs) == len(gold) == 90
    assert all(set(j) == {"id", "house", "text"} for j in jobs)
    assert all(
        sorted(gold[j["id"]] for j in jobs if j["house"] == f"h{i:02}") == [1, 2, 3]
        for i in range(1, 31)
    )
    assert agents.question(jobs[0], True) != agents.question(jobs[0], False)
    assert jobs[0]["text"] in agents.question(jobs[0], True)


def test_next_prompt_only_sees_returned_action():
    j = dict(id="j", text="Хочу заменить кровлю", house="h")
    row = dict(input=dict(roof="flat", finish="base"))
    q = agents.follow(j, True, row, 1, 2, "нет выпуска")
    assert "нет выпуска" in q["prompt"] and "Эксперт" in q["prompt"]
    assert q["allowed"] == [1, 3, 4, 5, 6]
    assert "Дизайнер" in agents.follow(j, True, row, 2)["prompt"]
