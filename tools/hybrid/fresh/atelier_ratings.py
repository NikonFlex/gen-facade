"""D33. Порядок средних оценок изображений при изменении класса генерации."""

import csv
import hashlib
import re
from itertools import combinations
from pathlib import Path
from statistics import mean

ROOT = Path("tmp/hybrid/fresh/at-research")
DOC = Path("docs/hybrid")


def compare(low, high):
    wins = sum(y > x for x in low for y in high)
    ties = sum(y == x for x in low for y in high)
    total = len(low) * len(high)
    return wins, ties, total - wins - ties, (wins + 0.5 * ties) / total


def read(name, sha):
    path = ROOT / name
    if hashlib.sha256(path.read_bytes()).hexdigest() != sha:
        raise ValueError("Изменился исходный файл")
    with path.open() as stream:
        values = list(csv.DictReader(stream))
    data = [[] for _ in range(4)]
    for r in values:
        label = re.search(r"_class([0-3])\.(jpg|png)$", r["filename"])
        v = float(r["rating"])
        if not label or not 0 <= v <= 100:
            raise ValueError(r)
        data[int(label[1])].append(v)
    if len({r["filename"] for r in values}) != 2000 or any(len(d) != 500 for d in data):
        raise ValueError("Состав классов")
    return data


def main():
    with (DOC / "atelier-ratings.tsv").open("w") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow("scale low high mean_low mean_high wins ties losses agreement".split())
        for line in (DOC / "atelier-inputs.sha256").read_text().splitlines():
            sha, name = line.split()
            data = read(name, sha)
            for i, j in combinations(range(4), 2):
                writer.writerow(
                    [
                        name.split("_ratings")[0],
                        i,
                        j,
                        round(mean(data[i]), 4),
                        round(mean(data[j]), 4),
                        *compare(data[i], data[j]),
                    ]
                )


if __name__ == "__main__":
    main()
