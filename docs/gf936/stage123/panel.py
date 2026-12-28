"""Десять локальных форм из показанных в браузере SVG пилота gf935."""

import hashlib
import json
import random
import sys
from pathlib import Path


def assignments(keys, rnd):
    primary = [i for i, r in enumerate(keys) if r["kind"] == "main"]
    if len(primary) != 15 or len({keys[i]["house"] for i in primary}) != 15:
        raise ValueError("Ожидалось 15 основных пар")
    rnd.shuffle(primary)
    for k in range(10):
        left = {j for i, j in enumerate(primary) if (i + k % 5) % 2 == k // 5}
        extra = rnd.sample(primary, 2)
        same = next(i for i, v in enumerate(keys) if v["kind"] == "same")
        order = [(j, "main") for j in primary] + [(j, "reverse") for j in extra] + [(same, "same")]
        for _ in range(1000):
            rnd.shuffle(order)
            if all(order.index((j, "reverse")) - order.index((j, "main")) >= 4 for j in extra):
                break
        else:
            raise ValueError("Не удалось разнести повторы")
        yield k, order, left


def assemble(keys, images, schedule):
    k, order, left = schedule
    person = ("A" if k < 5 else "B") + str(k % 5 + 1)
    cards = []
    hidden = []
    for j, kind in order:
        if kind == "same":
            if images[j][0] != images[j][1]:
                raise ValueError("Разные изображения в контроле")
            cards.append(images[j])
            hidden.append([None, kind, None])
            continue
        if keys[j]["left"] not in {"mlp-mask","knn-prior"}:
            raise ValueError("Неизвестный метод в ключе")
        pick = (j in left) != (kind == "reverse")
        reverse = (keys[j]["left"] == "mlp-mask") != pick
        cards.append(images[j][::-1] if reverse else images[j])
        hidden.append([keys[j]["house"], kind, int(not pick) if kind != "same" else None])
    token = hashlib.sha256(json.dumps([person, cards]).encode()).hexdigest()[:16]
    return dict(id=person, version=token, cards=cards), hidden


def main(source, key, folder):
    images = json.loads(source.read_text())
    keys = json.loads(key.read_text())["key"]
    template = Path(__file__).with_name("questionnaire.html").read_text()
    if len(images) != 18 or len(keys) != 18:
        raise ValueError("Неверное число показов")
    index = {}
    folder.mkdir(exist_ok=True)
    for schedule in assignments(keys, random.Random(936)):  # noqa: S311 — воспроизводимый порядок анкет
        data, hidden = assemble(keys, images, schedule)
        output = folder / (data["id"] + ".html")
        output.write_text(template.replace("DATASET", json.dumps(data, ensure_ascii=False)))
        index[data["id"]] = dict(
            version=data["version"],
            order=hidden,
            group="architect" if schedule[0] < 5 else "viewer",
        )
    (folder.parent / "key936.json").write_text(json.dumps(index, indent=2))


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
