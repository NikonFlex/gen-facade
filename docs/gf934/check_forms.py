"""Искусственные ответы создаются только во временном каталоге."""

import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from archive import OUT
from tally import MIN_VOTES, report


def artificial(rows, forms, target, i):
    left, right = ("a", "b") if i % 2 == 0 else ("b", "a")
    votes = [left if row["a"] == target else right for row in rows]
    return dict(participant=f"F0{i}", form=forms[i % 2], experience="other", answers=votes)


def verify(forms, key, target):
    with (OUT / f"private-{key}.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    with TemporaryDirectory() as path:
        folder = Path(path)
        for i in range(MIN_VOTES + 1):
            data = artificial(rows, forms, target, i)
            (folder / f"{i}.json").write_text(json.dumps(data))
            summary = report(folder, forms)
            results = summary["comparisons"].values()
            if i + 1 < MIN_VOTES and any("support" in x for x in results):
                raise ValueError("Открыты результаты при нехватке голосов")
        if summary["consistency"] != 1 or any(x["support"] != 1 for x in results):
            raise ValueError("Нарушена зеркальность ключей или повторов")
        (folder / "duplicate.json").write_text(json.dumps(data))
        try:
            report(folder, forms)
        except ValueError as exc:
            if "Повтор" in str(exc):
                return
            raise
        raise ValueError("Повторный код участника принят")


if __name__ == "__main__":
    verify("AB", "key", "gpt")
    verify("CD", "style", "full")
    print("Обе панели прошли проверку на искусственных ответах")
