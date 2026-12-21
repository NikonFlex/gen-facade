"""Привязка просмотра к загруженным записям. Архив только после проверки."""

import json
from pathlib import Path
from shutil import copytree
from sys import argv

import numpy

from genfacade.schema import Mode
from genfacade.train import corpus, tokens
from tools.hybrid.fresh.corpus33 import release, shoot
from tools.hybrid.fresh.pilot33.check import digest

from . import report, split


def sequences(site, rows):
    folder = site / "synthetic"
    expected = {(r["id"], mode): r for r in rows for mode in Mode}
    with numpy.load(folder / corpus.ARRAYS, allow_pickle=False) as data:
        words = data["vocabulary"].tolist()
        encoded = data["ids"]
        start = 0
        for key, end, part, index in zip(
            *(data[k] for k in ("sample", "ends", "split", "mode")), strict=True
        ):
            mode = corpus.MODES[index]
            row = expected.pop((key, mode))
            seq = [words[i] for i in encoded[start:end]]
            if (
                row["split"] != corpus.SPLITS[part]
                or digest(seq) != row["modes"][mode]["hashes"][key]
            ):
                raise ValueError(f"{key} · токены и аудит расходятся")
            prefix = seq.index(tokens.Mark.ANSWER)
            text = " ".join(seq[:prefix]) + "\n\n" + " ".join(seq[prefix:]) + "\n"
            (site / "houses" / key / f"{mode}.txt").write_text(text)
            start = end
        if expected or start != len(encoded):
            raise ValueError("Неполная разметка")


def publish(source, site, *, customize=None):
    rows = release.read(site / "projects.json")
    inputs = release.read(source / "projects.json")
    shoot.check_rows(rows)
    split.verify(rows)
    stats = report.summary(site, inputs, rows)
    if {r["id"] for r in inputs} != {r["id"] for r in rows} | stats["rejected"].keys():
        raise ValueError("Состав серии изменён")
    if len(inputs) != len(rows) + len(stats["rejected"]):
        raise ValueError("Повтор проекта")
    if len({release.sha((site / r["image"]).read_bytes()) for r in rows}) != len(rows):
        raise ValueError("Повтор снимка")
    sequences(site, rows)
    copytree(Path(__file__).with_name("gallery"), site, dirs_exist_ok=True)
    if customize is not None:
        customize(site, stats, rows)
    (site / "report.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n")
    draft = site.parent / "review.zip"
    files = [p for p in site.rglob("*") if p.is_file()]
    release.pack(site, files, draft)
    release.verify(draft)
    draft.rename(site / "corpus.zip")
    print(len(rows), len(files), release.sha((site / "corpus.zip").read_bytes()))


if __name__ == "__main__":
    publish(Path(argv[1]), Path(argv[2]))
