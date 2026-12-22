"""Подготовка перемешанных заданий GF7 (jobs.json, gold.json) из requests.tsv."""

from __future__ import annotations

import csv
import json
import os
import random
from pathlib import Path

DEFAULT_TSV = Path("docs/hybrid/gf7/requests.tsv")
DEFAULT_OUT = Path("outputs/gf7")
GOALS = ("light", "privacy", "garden")
EXPECTED_HEADER = ("house", *GOALS)
EXPECTED_HOUSES = tuple(f"h{i:02d}" for i in range(1, 13))
SHUFFLE_SEED = 782


def _write_atomic(path: Path, payload: object) -> None:
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    content = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    try:
        tmp.write_text(content, encoding="utf-8")
        os.replace(tmp, path)
    except Exception:
        if tmp.exists():
            tmp.unlink()
        raise


def load_requests(tsv_path: Path) -> list[tuple[str, str, str]]:
    """Читает и валидирует 12x3 запросов из TSV в порядке (house, goal, text)."""
    with tsv_path.open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.reader(fh, delimiter="\t"))
    if not rows or tuple(rows[0]) != EXPECTED_HEADER:
        raise ValueError(f"Bad header in {tsv_path}: expected {EXPECTED_HEADER}")
    data = rows[1:]
    if len(data) != len(EXPECTED_HOUSES):
        raise ValueError(f"Expected 12 house rows, got {len(data)}")
    pairs: list[tuple[str, str, str]] = []
    seen_texts: set[str] = set()
    for expected_house, row in zip(EXPECTED_HOUSES, data, strict=True):
        if len(row) != 4:
            raise ValueError(f"Row for {expected_house} must have 4 columns")
        house = row[0].strip()
        if house != expected_house:
            raise ValueError(f"Expected house {expected_house}, got {house!r}")
        for goal, raw_text in zip(GOALS, row[1:], strict=True):
            text = raw_text.strip()
            if not text:
                raise ValueError(f"empty text for {house}/{goal}")
            if text in seen_texts:
                raise ValueError(f"duplicate text for {house}/{goal}: {text!r}")
            seen_texts.add(text)
            pairs.append((house, goal, text))
    return pairs


def run(tsv_path: Path = DEFAULT_TSV, out_dir: Path = DEFAULT_OUT) -> tuple[Path, Path]:
    jobs_path = out_dir / "jobs.json"
    gold_path = out_dir / "gold.json"
    if jobs_path.exists() or gold_path.exists():
        raise FileExistsError(f"Refusing to overwrite existing outputs in {out_dir}")
    pairs = load_requests(tsv_path)
    random.Random(SHUFFLE_SEED).shuffle(pairs)  # noqa: S311
    jobs: list[dict[str, str]] = []
    gold: dict[str, str] = {}
    for idx, (house, goal, text) in enumerate(pairs, start=1):
        jid = f"j{idx:02d}"
        jobs.append({"id": jid, "text": text, "house": house})
        gold[jid] = goal
    out_dir.mkdir(parents=True, exist_ok=True)
    _write_atomic(jobs_path, jobs)
    _write_atomic(gold_path, gold)
    return jobs_path, gold_path


if __name__ == "__main__":
    run()
