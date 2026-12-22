"""Reissue the initial GF8.5 questions and let an expert revise the intent."""

import csv
import json
import sys
from pathlib import Path

from tools.hybrid.gf85 import agents, verify

ROOT = Path("outputs/gf86")


def fresh():
    with Path("docs/hybrid/gf86/new.tsv").open() as f:
        return [
            dict(id="n" + r["house"][1:], text=r["text"], house=r["house"])
            for r in csv.DictReader(f, delimiter="\t")
        ]


def rethink(job, family, option):
    action = agents.MENU[family - 1][option - 1]
    return dict(
        prompt=(
            f"Проверь, правильно ли выбран инструмент «{action}». "
            "Что заказчик просит изменить? Игнорируй то, что просит оставить.\n"
            f"«{job['text']}»\n"
            "1. Тип скатной кровли и отделку входа\n"
            "2. Цвет стен на шведский красный и отделку входа\n"
            "3. Освещённость гостиной и сад в японском стиле\n"
            "Ответь номером настоящей цели, даже если инструмент ошибочен."
        ),
        allowed=[1, 2, 3],
    )


def previous(stage):
    old = agents.load(f"round{stage}.json")
    picks = {k.split("-")[0]: v["pick"] for k, v in old.items() if k.endswith("-team")}
    new = json.loads((ROOT / f"q{stage}.json").read_text())
    return {**picks, **{k: v["pick"] for k, v in new.items()}}


def inputs(stage):
    jobs = fresh()
    if stage == 1:
        return {j["id"]: dict(prompt=agents.question(j, True), allowed=[1, 2, 3]) for j in jobs}
    first = previous(1)
    if stage == 2:
        return {
            j["id"]: agents.follow(
                j, True, agents.load(f"houses/{j['house']}/project.json"), first[j["id"]]
            )
            for j in jobs
        }
    second = previous(2)
    return {
        j["id"]: rethink(j, first[j["id"]], second[j["id"]])
        for j in agents.load("jobs.json") + jobs
    }


def run(check_only):
    for stage in range(1, 4):
        requests = inputs(stage)
        path = ROOT / f"q{stage}.json"
        if not check_only:
            agents.inference(requests, path)
        records = json.loads(path.read_text())
        verify.verify_round(requests, records)
        print(stage, len(records), "verified")


if __name__ == "__main__":
    run("--verify" in sys.argv)
