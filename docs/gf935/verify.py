"""Проверка ключа, геометрии и изоляции пилота на вымышленных ответах."""

# ruff: noqa: S101
import json
import sys
from pathlib import Path
from unittest.mock import patch

from build import deck
from measure import BASE, SEEDS, TARGET, diff, trials
from readout import check, readout


def verify(root, folder):
    cards, key = deck(root)
    private = json.loads((folder / "private.json").read_text())
    html = (folder / "pilot935.html").read_text()
    assert key == private["key"] and not any(s in html for s in (TARGET, BASE, "st-"))
    assert sum(a == b for a, b in cards) == 1
    assert len({k["house"] for k in key if k["kind"] == "main"}) == 15
    for card, item in zip(cards, key, strict=True):
        if item["kind"] == "reverse":
            assert card == cards[item["source"]][::-1]
    for _, _, plans in trials(root, SEEDS[0], BASE):
        assert diff(*plans) == diff(*plans[::-1]) > 0 and diff(plans[0], plans[0]) == 0
    votes(private)


def votes(private):
    answers = []
    for item in private["key"]:
        if item["kind"] == "main":
            choice = "a" if item["left"] == TARGET else "b"
        elif item["kind"] == "reverse":
            choice = "b" if answers[item["source"]]["pick"] == "a" else "a"
        else:
            choice = "tie"
        answers.append(dict(a="yes", b="yes", pick=choice, ms=40000))
        if item["kind"] != "main":
            assert check(answers[-1], item, answers)
    file = dict(version=private["version"], role="owner", answers=answers)
    with patch("readout.compare") as compare:
        readout(private, file)
        votes = compare.call_args.args[0]
        assert len(votes) == 15 and set(votes.values()) == {1}
    try:
        readout(private, dict(file, role="panel"))
    except ValueError:
        return
    raise AssertionError("Принята чужая роль")


if __name__ == "__main__":
    verify(*map(Path, sys.argv[1:]))
