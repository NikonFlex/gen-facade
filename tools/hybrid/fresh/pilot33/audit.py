"""Приёмка записей из двух загрузчиков и сводка на уровне домов."""

import hashlib
import json
from collections import Counter

from genfacade.datasets import store
from genfacade.schema import ContourKind, Mode, Source, Split
from genfacade.train import corpus, fit

from . import check, families, text
from .generate import dumps, profile


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def step1(root, rows, records):
    counts = {}
    for part in (Split.TRAIN, Split.VAL):
        group = []
        for row, rec in zip(rows, records, strict=True):
            if row["split"] != part:
                continue
            if row["id"] != rec["id"] or row["text"] != rec["messages"][-2]["content"]:
                raise ValueError("Дом и запись шага 1 разошлись")
            group.append(rec)
        path = root / f"{part}.jsonl"
        path.write_text("".join(dumps(r) + "\n" for r in group))
        counts[part] = text.verify(path, group) if group else 0
    return counts


def step4(root, rows, cfg=None):
    cfg = cfg or profile()
    paths = cfg.data.paths.model_copy(update={"samples_dir": root})
    isolated = cfg.model_copy(update={"data": cfg.data.model_copy(update={"paths": paths})})
    source = Source.SYNTHETIC
    if store.ids(root, source) != sorted(r["id"] for r in rows):
        raise ValueError("Состав хранилища изменён")
    info = json.loads(corpus.build(source, isolated).read_bytes())
    if info["skipped"]:
        raise ValueError(info["skipped"])
    expected = {
        (r["split"], name, m): h
        for r in rows
        for m in Mode
        for name, h in r["modes"][m]["hashes"].items()
    }
    loaded = fit.load(source, isolated)
    for part, batch in loaded.parts.items():
        for name, mode, seq in zip(batch.sample, batch.mode, batch.ids, strict=True):
            if expected.pop((part, name, mode), None) != check.digest(loaded.words[t] for t in seq):
                raise ValueError(f"{name}: изменена последовательность {mode}")
    if expected:
        raise ValueError("Пропущена запись шага 4")
    return {
        k: info[k]
        for k in (
            "houses",
            "sequences",
            "tokens",
            "by_split",
            "by_mode",
            "length",
            "skipped",
            "vocabulary",
        )
    }


def coverage(rows):
    pairs = Counter((r["kind"], r["floors"]) for r in rows)
    table = {k: [pairs[k, n] for n in (1, 2, 3)] for k in ContourKind}
    return {
        "by_kind_floors": table,
        "empty": [[k, n] for k in table for n in (1, 2, 3) if not pairs[k, n]],
        "roofs": Counter(r["roof"] for r in rows),
        "floors": Counter(r["floors"] for r in rows),
    }


def summary(root, rows, rejected, records):
    groups = families.report(rows)
    current = groups["current"]
    if (
        groups["wrong_split"]
        or current["counts"]["test"]
        or any(current["keys"][k]["shared"] for k in ("shape", "plan"))
    ):
        raise ValueError("Нарушена изоляция семейств")
    if len(rows) >= 1000 and not all(current["counts"][p] for p in (Split.TRAIN, Split.VAL)):
        raise ValueError("Пустая часть")
    phrases = {r["text"] for r in rows if r["split"] == Split.TRAIN}
    seen = sum(r["text"] in phrases and r["split"] == Split.VAL for r in rows)
    return {
        "attempts": len(rows) + len(rejected),
        "accepted": len(rows),
        "rejected": len(rejected),
        "reasons": Counter(r["reason"] for r in rejected),
        "coverage": {
            part: coverage([r for r in rows if r["split"] == part])
            for part in (Split.TRAIN, Split.VAL)
        }
        | {"rejected": coverage(rejected)},
        "families": groups,
        "max_plan_m": max(r["plan_m"] for r in rows),
        "max_error": {
            m: {k: max(r["modes"][m][k] for r in rows) for k in ("opening_m", "zone_m")}
            for m in Mode
        },
        "distinct_text": len({r["text"] for r in rows}),
        "val_text_seen": seen,
        "distinct_svg": {
            f: len({sha(root / "projects" / r["id"] / f) for r in rows})
            for f in ("facades.svg", "plan.svg")
        },
        "step1": step1(root, rows, records),
        "step4": step4(root, rows),
    }
