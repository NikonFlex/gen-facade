"""Линейный классификатор намерения по символьным n-граммам. Веса без pickle."""

import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

import numpy


def features(text: str) -> Counter[str]:
    parts = re.findall(r"[a-zа-я0-9]+", text.lower().replace("ё", "е"))
    return Counter(word[i:i+n] for part in parts for word in [f"^{part}$"]
                   for n in (3, 4, 5) for i in range(len(word) - n + 1))


class IntentModel:
    def __init__(self, path: Path):
        with numpy.load(path, allow_pickle=False) as data:
            self.classes = data["classes"].tolist()
            self.index = {term: i for i, term in enumerate(data["terms"].tolist())}
            self.weights = data["weights"]

    def predict(self, text: str) -> tuple[str, float]:
        counts = features(text)
        rows = [self.index[t] for t in counts if t in self.index]
        if not rows:
            return "other", 0.0
        scores = self.weights[rows].sum(axis=0) / numpy.sqrt(len(rows))
        probs = numpy.exp(scores - scores.max())
        return self.classes[int(scores.argmax())], float(probs.max() / probs.sum())


@lru_cache(maxsize=1)
def load(path: Path) -> IntentModel:
    return IntentModel(path)
