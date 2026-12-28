"""Две автономные формы без названий методов и ключа. Только для локального пилота."""

import base64
import hashlib
import json
import random
import sys
from pathlib import Path

from archive import OUT, panel, read, write_csv

from tools.final_eval import freeze, score


def verify_scores(root, names):
    directory = root / "blind"
    for method in ("gpt", "anchor"):
        frozen = read(root / "scores/blind" / f"{method}.json")
        for name in names:
            manual = freeze.load(directory, "manual", name)
            cells = score.house(directory, method, name, manual)
            if list(cells["Окна 0.50"]) != frozen[name]["window"]:
                raise ValueError(f"{name} {method} — расхождение F1")


def schedule(names, scores):
    rng = random.Random(934)  # noqa: S311
    rng.shuffle(names)
    rows = []
    for group in range(2):
        for i, name in enumerate(names):
            method = ("manual", "anchor")[(group + i) % 2]
            left, right = ("gpt", method) if (group + i // 2) % 2 else (method, "gpt")
            rows.append(dict(pair=len(rows) + 1, house=name, a=left, b=right, repeat=0))
    for index in (2, len(names) + 4):
        original = rows[index]
        rows.append(
            dict(
                pair=len(rows) + 1,
                house=original["house"],
                a=original["b"],
                b=original["a"],
                repeat=original["pair"],
            )
        )
    for row in rows:
        for side in ("a", "b"):
            row[side + "_status"] = scores[row[side]][row["house"]]["status"]
    return rows


def encode(root, method, name):
    payload = (root / "2afc/blind" / method / f"{name}.png").read_bytes()
    if not payload.startswith(b"\x89PNG") or int.from_bytes(payload[16:20]) != 1800:
        raise ValueError(f"Формат карточки {method} {name}")
    return base64.b64encode(payload).decode("ascii"), payload[20:24]


def render(root, rows, form):
    photos, pairs = {}, []
    for row in rows:
        ids, heights = [], set()
        for side in "ab" if form == "A" else "ba":
            photo, height = encode(root, row[side], row["house"])
            heights.add(height)
            identifier = hashlib.sha256(photo.encode()).hexdigest()[:20]
            photos[identifier] = photo
            ids.append(identifier)
        if len(heights) != 1:
            raise ValueError("Разные размеры пары")
        if ids[0] == ids[1]:
            raise ValueError(f"Две одинаковые картинки в паре {row['pair']}")
        pairs.append(ids)
    data = json.dumps(dict(form=form, pairs=pairs, photos=photos))
    template = Path(__file__).with_name("form.html").read_text()
    (OUT / f"form-{form}.html").write_text(template.replace("/*DATA*/null", data))


def main(root):
    freeze.verify(root)
    names = panel(root)
    verify_scores(root, names)
    scores = {m: read(root / "scores/blind" / f"{m}.json") for m in ("manual", "anchor", "gpt")}
    usable = [n for n in names if all(s[n]["status"] != "REFUSED" for s in scores.values())]
    rows = schedule(usable, scores)
    write_csv("private-key.csv", rows)
    for form in ("A", "B"):
        render(root, rows, form)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
