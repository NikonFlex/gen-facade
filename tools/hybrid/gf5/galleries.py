"""Rebuild the two additional galleries from scored experiments."""

import shutil
import subprocess
import sys
from pathlib import Path

from . import report
from .budget import OUT, read, save


def build(series):
    if series not in {"441", "451"}:
        raise ValueError("Unknown series")
    node = shutil.which("node")
    if not node:
        raise FileNotFoundError("node")
    source = OUT / f"series{series}"
    if series == "451":
        from .pairs import NAMES

        labels = NAMES
        net = "hybrid"
        summary = (
            "Новая серия из 48 домов. У сети и среднего прироста пары с проверкой зазоров "
            "одна и та же первая правка. Сеть выбирает две оставшиеся попытки с учётом дома. "
            "Подготовка на 145 домах. В сравнении по умолчанию лучший алгоритм на этой серии."
        )
    else:
        labels = report.LABELS
        net = read(OUT / "selection.json")["network"]
        summary = (
            "48 новых домов после выбора сети на 9 настроечных домах. Обучение на 40 домах. "
            "В сравнении по умолчанию лучший алгоритм на этих 48 домах."
        )
    data = read(source / "all-results.json")
    rows = data["3"]["methods"]
    gallery = dict(
        title=f"Свет и приватность · серия {series}",
        summary=summary,
        network=net,
        methods=[dict(method=n, label=v, **rows[n]) for n, v in labels.items()],
        cases=data["cases"],
    )
    save(source / "gallery.json", gallery)
    subprocess.run(  # noqa: S603 - fixed script, allowlisted series, no shell
        [
            node,
            Path(__file__).with_name("gallery") / "build.mjs",
            "--gallery",
            source / "gallery.json",
            "--index",
            source / "index.json",
            "--out",
            OUT / "site" / series,
        ],
        check=True,
    )


if __name__ == "__main__":
    build(sys.argv[1])
