"""Сравнение представлений идентичных значений, включая полный ответ шага 1."""

import hashlib
import json
import math
from importlib.metadata import version
from pathlib import Path
from statistics import median
from urllib.parse import unquote

from genfacade.models.step1_schema import Step1Patch, Step1Response
from genfacade.schema import HouseSpec
from tools.hybrid.fresh.format33 import cases, codec, wire

REV = "cdbee75f17c01a7cc42f958dc650907174af0554"
TOKENIZER = (
    Path.home()
    / ".cache/huggingface/hub/models--Qwen--Qwen3-4B-Instruct-2507/snapshots"
    / REV
    / "tokenizer.json"
)
SHA = "aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4"
PILOT = Path("tmp/gf33/site")
GALLERY = Path("tmp/gf31/site/gallery/projects.json")
EXTRA_RULE = (
    "P1 <floors> <roof_kind> <style> then space-separated key=value. "
    "Use - for absent slots, {key=value ...} for maps, [a,b] for lists, "
    "JSON quotes for text."
)


def counter(path=TOKENIZER):
    from tokenizers import Tokenizer

    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA:
        raise ValueError("Версия токенизатора не совпадает с протоколом")
    tokenizer = Tokenizer.from_file(str(path))
    return lambda s: len(tokenizer.encode(s, add_special_tokens=False).ids)


def gallery(path):
    projects = {}
    for row in json.loads(path.read_bytes()):
        link = row["href"].split("#gf25=", 1)[1]
        projects[row["id"]] = json.loads(unquote(link))
    if len(projects) != 120:
        raise ValueError("Нужна полная галерея 3.1")
    return projects


def patch(response):
    p = Step1Response.model_validate(response).patch
    reduced = p.model_dump(mode="json", exclude_defaults=True)
    if Step1Patch.model_validate(reduced) != p:
        raise ValueError("Потери при исключении умолчаний")
    return reduced


def house(pilot, name):
    source = json.loads((pilot / "synthetic" / f"{name}.json").read_bytes())
    spec = HouseSpec.model_validate(source["sheet"]["spec"])
    reduced = spec.model_dump(mode="json", exclude_defaults=True)
    if HouseSpec.model_validate(reduced) != spec:
        raise ValueError(f"Потеря параметров дома {name}")
    return reduced


def pilot_data(root):
    replies = {}
    for part in ("train", "val"):
        for line in (root / f"{part}.jsonl").read_text().splitlines():
            row = json.loads(line)
            if row["id"] in replies:
                raise ValueError("Повтор записи шага 1")
            replies[row["id"]] = json.loads(row["messages"][-1]["content"])
    if len(replies) != 1000:
        raise ValueError("Нужно 1000 разных идентификаторов")
    return replies


def representations(kind, data):
    expected = wire.json_text(data)
    compact = codec.compact(kind, data)
    view = codec.render_yaml(kind, data)
    plain = codec.parse(kind, compact)
    back = codec.read_yaml(kind, view)
    via_yaml = codec.read_yaml(kind, codec.render_yaml(kind, plain))
    if not all(wire.json_text(x) == expected for x in (back, plain, via_yaml)):
        raise ValueError(f"Потеря данных при переводе {kind}")
    if codec.compact(kind, back) != compact:
        raise ValueError("Нестабильная каноническая форма")
    result = {"json": expected, "yaml": view, "compact": compact, "body": compact.partition(" ")[2]}
    if kind == "P1":
        result["named"] = codec.compact("N1", data)
        if wire.json_text(codec.parse("N1", result["named"])) != expected:
            raise ValueError("Потеря данных в именованном варианте")
    return result


def stats(counts):
    return {
        "mean": round(sum(counts) / len(counts), 3),
        "median": median(counts),
        "p95": sorted(counts)[math.ceil(0.95 * len(counts)) - 1],
        "max": max(counts),
        "total": sum(counts),
    }


def summarize(rows):
    a, b = [sum(r[k] for r in rows) for k in ("json", "compact")]
    return {
        "n": len(rows),
        "compact_shorter": sum(r["compact"] < r["json"] for r in rows),
        "ties": sum(r["compact"] == r["json"] for r in rows),
        "saved_pct": round((a - b) * 100 / a, 2),
        "tokens": {k: stats([r[k] for r in rows]) for k in rows[0]},
    }


def group(kind, documents, count):
    unique = {}
    rows = []
    for data in documents:
        forms = representations(kind, data)
        sizes = {k: count(s) for k, s in forms.items()}
        unique[forms["json"]] = sizes
        rows.append(sizes)
    return {
        "all": summarize(rows),
        "unique": summarize(list(unique.values())),
        "input_sha256": hashlib.sha256(wire.json_text(documents).encode()).hexdigest(),
    }


def survey(pilot, path, tokenizer):
    count = counter(tokenizer)
    replies = pilot_data(pilot)
    manual = list(cases.examples().values())
    return {
        "tokenizer": {
            "revision": REV,
            "sha256": SHA,
            "special": False,
            "library": version("tokenizers"),
            "yaml": version("pyyaml"),
        },
        "rule_example": {"text": EXTRA_RULE, "tokens": count(EXTRA_RULE)},
        "pilot_patch": group("P1", [patch(r) for r in replies.values()], count),
        "pilot_response": group("R1", list(replies.values()), count),
        "pilot_spec": group("H1", [house(pilot, key) for key in replies], count),
        "gallery": group("G1", list(gallery(path).values()), count),
        "manual_patch": group("P1", [p for r in manual if (p := patch(r))], count),
        "manual_response": group("R1", manual, count),
    }
