import pytest

from tools.hybrid.gf83 import agents


def test_mask_rejects_repeated_decisions_and_nonfinite_values():
    assert agents.pick([10, 9, 8, 7, 6, 5, 4, 3, 2, 1], 6, [1]) == 2
    with pytest.raises(ValueError):
        agents.pick([0, 0, float("nan")] + [1] * 7, 6, [])
    with pytest.raises(ValueError):
        agents.pick([1.0] * 10, 2, [1, 2])


def test_only_selected_result_enters_next_prompt():
    menu = [(2, "вариант А"), (1, "вариант Б")]
    house = {"project": {"input": {"roof": "shed", "finish": "base"}}}
    trial = {"ok": False, "reason": "outlets", "evidence": {"flow": {"missingWalls": [4, 6]}}}
    house["trials"] = [None, {"ok": False, "reason": "secret"}, trial]
    role = agents.TEAM[0]
    p1 = agents.prompt(house, menu, [], role)
    assert "secret" not in p1 and "4,6" not in p1
    step = agents.play(house, menu, 1, role)
    p2 = agents.prompt(house, menu, [step], agents.TEAM[1])
    assert "secret" not in p2 and "4,6" in p2
    assert "вариант А" not in p2.split("Ответь одной цифрой.")[-1] and "вариант Б" in p2
    assert step["trial"] == 2


def test_fixed_menu_does_not_depend_on_any_hidden_scores():
    house = {"trials": [{"label": str(i)} for i in range(10)]}
    with pytest.raises(ValueError):
        agents.menu_for("471-h07", house)
