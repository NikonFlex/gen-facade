"""Проверка решений без повторной загрузки модели или перезаписи журналов."""

from tools.hybrid.gf85 import agents


def verify_round(prompts, recorded):
    if prompts.keys() != recorded.keys():
        raise ValueError("Key mismatch")
    for key, inp in prompts.items():
        row = recorded[key]
        if (
            row["input"] != inp
            or type(row["tokens"]) is not int
            or not 1 <= row["tokens"] <= 256
            or len(row["logits"]) != 10
            or type(row["pick"]) is not int
            or row["pick"] != agents.choose(row["logits"], inp["allowed"])
        ):
            raise ValueError(key)
    return len(prompts)


def main():
    texts, gold = agents.jobs()
    if texts != agents.load("jobs.json") or gold != agents.load("gold.json"):
        raise ValueError("Text or label mismatch")
    prompts = {
        f"{j['id']}-{mode}": dict(prompt=agents.question(j, bool(i)), allowed=[1, 2, 3])
        for j in texts
        for i, mode in enumerate(("solo", "team"))
    }
    total = verify_round(prompts, agents.load("round1.json"))
    for stage in (2, 3):
        total += verify_round(agents.prepare(stage), agents.load(f"round{stage}.json"))
    print("Verified decisions", total)


if __name__ == "__main__":
    main()
