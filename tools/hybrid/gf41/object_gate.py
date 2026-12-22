"""Диагностический фильтр смешанных просьб. Только изменение размеров проёма."""

import hashlib
import json
import re
from pathlib import Path

from tools.hybrid.gf41 import paired, replay, scope

SIZE = (
    r"(?:увелич|уменьш|расшир|суз|раздвин|зауз|удлин|укорот|приподним|"
    r"пониз|измен|поменя|шире|уже|выше|ниже|широк|узк|высок|низк)\w*"
)
OPENING = r"(?:окн|окон|двер|проем|входн)\w*"
FINISH = (
    r"(?:акцент|вставк|отделк|облицов|полос|отступ|переплет|рам|"
    r"обрам|расклад|цвет|материал|фон|стен|наличник|зон|выделен)\w*"
)


def flags(text):
    broad = False
    for part in re.split(
        r"[,.;!?]|\b(?:и|а|но|только|зато|при этом)\b", text.lower().replace("ё", "е")
    ):
        words = part.split()
        if not any(re.fullmatch(OPENING, w) for w in words):
            continue
        for i, word in enumerate(words):
            if not re.fullmatch(SIZE, word):
                continue
            broad = True
            if "не" in words or "без" in words or "оставь" in words:
                continue
            if any(re.fullmatch(FINISH, w) for w in words):
                continue
            if any(re.fullmatch(OPENING, w) for w in words[max(0, i - 5) : i + 6]):
                return True, True
    return broad, False


def measure(rows):
    return [
        dict(
            target=sum(y for _, y in rows),
            other=sum(not y for _, y in rows),
            tp=sum(flags(t)[k] and y for t, y in rows),
            fp=sum(flags(t)[k] and not y for t, y in rows),
        )
        for k in (0, 1)
    ]


def score():
    path = Path("tmp/neon-object.json")
    pairs = json.loads(path.read_text())
    scope.require(len(pairs) == 24 and len({t for a, b in pairs for t in (a, b)}) == 48)
    data = dict(
        digest=hashlib.sha256(path.read_bytes()).hexdigest(),
        fresh=measure([(t, i == 0) for pair in pairs for i, t in enumerate(pair)]),
        both=sum(flags(a)[1] and not flags(b)[1] for a, b in pairs),
    )
    for label, src in (("scope", scope.GOLD), ("paired", paired.GOLD)):
        rows = [
            (t, r[-1] == "refuse") for d in json.loads(src.read_text()) for r in d for t in r[:-1]
        ]
        data[label] = measure(rows)
    print(data)
    (replay.OUT / "object-gate.json").write_text(json.dumps(data))


if __name__ == "__main__":
    score()
