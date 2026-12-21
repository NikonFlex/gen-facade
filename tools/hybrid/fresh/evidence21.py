"""Аудит gf#825. Только чтение снимка и публичных исходников, без генерации домов."""

import argparse
import ast
import csv
import hashlib
import itertools
import json
import re
import tomllib
from collections import Counter
from enum import StrEnum
from functools import cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "docs/hybrid/gf21"
LIST_SHA = "bc46ea560a8fea52e57677ebf8f8d43f04c088fee55385a1d4bcaa324bfcf063"
PROGRAM_SHA = "04c6d7313c61f010b747d22c0259222f6eb073cefa3ba39f71dd879c01d546c6"
PUBLIC_SHA = "1a108dee673bd06ef8f3f71758bc511527dd2e43a535e90d9c7e950d54a7c190"
CONFIG_FILES = {
    name: ROOT / "genfacade/config" / f"{name}.toml"
    for name in ("derive", "sheet", "styles", "drawing", "checks")
}
STAGES = ("schema", "draw", "rules", "studio")


class Basis(StrEnum):
    DIRECT = "direct_source"
    ANALOGY = "analogy"
    HYPOTHESIS = "hypothesis"


class Relation(StrEnum):
    UNKNOWN = "unknown"
    ALTERNATIVE = "alternative"
    CANDIDATE = "candidate_pair"
    CHECK = "check_overlap"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def _tsv(name):
    with (DATA / name).open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file, delimiter="\t", quoting=csv.QUOTE_NONE))
    for row in rows:
        require(None not in row and all(row.values()), f"empty cell: {name} {row}")
    return rows


def _snapshot():
    raw = (DATA / "inventory.list").read_bytes()
    require(hashlib.sha256(raw).hexdigest() == LIST_SHA, "inventory.list changed")
    result = []
    section = ""
    for line in raw.decode().splitlines():
        if line.startswith("#"):
            section = line[1:]
            continue
        name, module, note, *case = line[2:].split("|")
        result.append(
            dict(
                id=len(result) + 1,
                section=section,
                status=line[0],
                name=name,
                module=module,
                note=note,
                case=case[0] if case else None,
            )
        )
    return result


def load():
    return {
        "inventory": _snapshot(),
        "coverage": _tsv("inventory-coverage.tsv"),
        "program": _tsv("inventory-map.tsv"),
        "questions": _tsv("evidence-questions.tsv"),
        "limits": _tsv("evidence-limits.tsv"),
        "sources": _tsv("evidence-sources.tsv"),
        "parameters": json.loads((DATA / "evidence-parameters.json").read_text()),
    }


def _unique(rows, numeric=False):
    result = {}
    for row in rows:
        key = int(row["id"]) if numeric else row["id"]
        require(key not in result, f"duplicate id {key}")
        result[key] = row.copy()
    return result


def _numbers(value):
    numbers = list(map(int, value.split(",")))
    require(len(numbers) == len(set(numbers)), f"duplicate edge {value}")
    return numbers


def _refs(value, sources):
    keys = value.split(",")
    require(len(keys) == len(set(keys)), f"duplicate source {value}")
    for key in keys:
        require(key in sources, f"lost reference {key}")


def _sources(rows):
    sources = _unique(rows)
    public = []
    for key, row in sources.items():
        path, anchor = row["path"], row["anchor"]
        if path.startswith("https://"):
            require(row["license"] == "citation-only" and len(anchor) > 5, key)
            public.append(f"{key} {path} {anchor}\n")
            continue
        file = (ROOT / path).resolve()
        require(file.is_relative_to(ROOT) and file.is_file(), f"missing {path}")
        require(file.suffix in {".md", ".py", ".js", ".mjs", ".tsv", ".toml", ".json"}, path)
        content = file.read_text()
        require(anchor in content, f"lost anchor {path} {anchor}")
        row["line"] = content.count("\n", 0, content.index(anchor)) + 1
    require(hashlib.sha256("".join(public).encode()).hexdigest() == PUBLIC_SHA, "citation drift")
    return sources


def _d39():
    tree = ast.parse((ROOT / "genfacade/schema.py").read_text())
    classes = {node.name: node for node in tree.body if isinstance(node, ast.ClassDef)}
    with (DATA.parent / "d39-elements.tsv").open() as file:
        rows = list(csv.DictReader(file, delimiter="\t"))
    require(len({r["schema"] for r in rows}) == len(rows) == 14, "D39 enum set")
    for row in rows:
        name = row["schema"]
        require(name in classes, f"missing enum {name}")
        values = [
            ast.literal_eval(node.value)
            for node in classes[name].body
            if isinstance(node, ast.Assign)
        ]
        require(values == row["values"].split(",") and len(values) == int(row["n"]), name)
    return len(rows)


def _reverse(inventory, coverage):
    rows = _unique(coverage, numeric=True)
    require(rows.keys() == inventory.keys(), "incomplete reverse map")
    for n, item in inventory.items():
        row = rows[n]
        require(all(item[k] == row[k] for k in ("name", "status")), f"snapshot drift {n}")
        for field in ("variants", "related"):
            item[field] = [] if row[field] == "-" else _numbers(row[field])
        links = sorted(item["variants"] + item["related"])
        require(links == sorted(item["program"]), f"reverse edges {n}")
        item["gap"] = None if row["gap"] == "—" else row["gap"]
        require(bool(links) != bool(item["gap"]), f"unexplained inventory gap {n}")


@cache
def _config(name):
    require(name in CONFIG_FILES, name)
    return tomllib.loads(CONFIG_FILES[name].read_text())


def _parameters(selector):
    if selector == "-":
        return {}
    result = {}
    for part in selector.split("+"):
        path, _, fields = part.partition(":")
        name, *keys = path.split(".")
        data = _config(name)
        for key in keys:
            require(key in data, f"lost table {part}")
            data = data[key]
        for field in fields.split(",") if fields else data:
            require(field in data and field not in result, f"invalid field {field} in {part}")
            result[field] = data[field]
    return result


def _tasks(program, bounds):
    lines = []
    start = 1
    for task, end in enumerate(bounds, 827):
        section = []
        for n in range(start, end + 1):
            row = program[n]
            row["task"] = task
            section.append(f"{n} {row['priority']} {row['name']}\n")
        file = ROOT / f"docs/tasks/gf-{task:04}.md"
        if file.is_file():
            matches = re.findall(r"^- \[[ xX]\] (\d+) · (P\d) · (.+)$", file.read_text(), re.M)
            require(section == [" ".join(m) + "\n" for m in matches], f"task drift {task}")
        lines.extend(section)
        start = end + 1
    require(hashlib.sha256("".join(lines).encode()).hexdigest() == PROGRAM_SHA, "program drift")


def _questions(book, sources):
    questions = _unique(book["questions"])
    require(set(questions) == {f"Q{i:03}" for i in range(1, 130)}, "missing question")
    require(len({q["question"] for q in questions.values()}) == len(questions), "duplicate text")
    for key, q in questions.items():
        q.update(program=[], test="caseTest")
        if key in {"Q016", "Q017", "Q026", "Q030", "Q089"}:
            _refs("geometry,geometryTest", sources)
            q.update(numeric_code="geometry", numeric_test="geometryTest")
        require(q["example"] != q["counterexample"], key)
        _refs(",".join([q["code"], q["context"], q["test"]]), sources)
        for field in ("legacy_test", "baseline_test"):
            if q[field] != "-":
                _refs(q[field], sources)
        for field in ("allow", "deny"):
            q[field] = [] if q[field] == "0" else _numbers(q[field])
            require(set(q[field]) <= set(range(1, 184)), f"unknown peer {key}")
    return questions


def _stages(row, sources):
    for stage in STAGES:
        if row[stage] == "?":
            continue
        ref = row[stage].removeprefix("~")
        _refs(ref, sources)
        path = sources[ref]["path"]
        require(path.startswith(("genfacade/", "tools/hybrid/fresh/")), f"stage {ref}")
        if stage == "studio":
            require(path.endswith("/synth/ui.mjs"), f"studio {ref}")


def _link(row, result):
    sources = result["sources"]
    _refs(row["source"], sources)
    _stages(row, sources)
    row["public"] = sources[row["source"]]["path"].startswith("https://")
    key = row["question"]
    require(key in result["questions"], f"lost question {key}")
    q = result["questions"][key]
    require(q["topic"] == f"gf{row['task']}", f"wrong family {key}")
    n = int(row["id"])
    q["program"].append(n)
    old = [] if row["inventory"] == "-" else _numbers(row["inventory"])
    require(old or row["gap"] != "—", f"unexplained gap {n}")
    for i in old:
        require(i in result["inventory"], f"lost inventory {i}")
        result["inventory"][i]["program"].append(n)
    row.update(
        id=n,
        inventory=old,
        basis=Basis(row["basis"]),
        acceptance="unknown",
        parameters=_parameters(row["parameter"]),
        samples={},
    )


def _samples(result, samples):
    for sample in samples:
        source = sample["source"]
        _refs(source, result["sources"])
        for n in _numbers(sample["ids"]):
            require(n in result["program"], f"unknown sample id {n}")
            row = result["program"][n]
            require(source not in row["samples"], f"duplicate sample {n} {source}")
            row["samples"][source] = sample["values"]


def _studio(program):
    lib = json.loads((ROOT / "tools/hybrid/fresh/synth/library.json").read_text())
    for n, profile in ((37, "board"), (41, "crown")):
        casing = lib["casings"][profile]
        observed = {f"{k}_m": casing[k] for k in ("side", "head", "depth")}
        require(program[n]["samples"]["trim20"] == observed, f"trim drift {profile}")
    cut = program[53]["samples"]["fan20"]["cut_ratio"]
    require(lib["grids"]["fan"]["cuts"] == [cut], "fan drift")


def _matrix(result, groups):
    ids = result["program"].keys()
    matrix = {n: dict.fromkeys(ids, Relation.UNKNOWN) for n in ids}
    for q in result["questions"].values():
        for field, mode in (("allow", Relation.CANDIDATE), ("deny", Relation.CHECK)):
            for a, b in itertools.product(q["program"], q[field]):
                require(a != b and matrix[a][b] in (Relation.UNKNOWN, mode), f"conflict {a} {b}")
                matrix[a][b] = matrix[b][a] = mode
    for group in groups:
        require(set(group) <= ids and len(group) == len(set(group)), f"bad group {group}")
        for a, b in itertools.combinations(group, 2):
            require(matrix[a][b] != Relation.CANDIDATE, f"alternative {a} {b}")
            matrix[a][b] = matrix[b][a] = Relation.ALTERNATIVE
    return matrix


def index(book):
    inventory = _unique(book["inventory"], numeric=True)
    require(book["inventory"] == _snapshot(), "inventory drift")
    for row in inventory.values():
        row["program"] = []
    program = _unique(book["program"], numeric=True)
    require(set(program) == set(range(1, 184)), "missing program id")
    params = book["parameters"]
    _tasks(program, params["ranges"])
    sources = _sources(book["sources"])
    questions = _questions(book, sources)
    limits = _unique(book["limits"])
    require(set(limits) == {q["topic"] for q in questions.values()}, "topic drift")
    result = dict(
        inventory=inventory, program=program, questions=questions, sources=sources, limits=limits
    )
    for row in program.values():
        _link(row, result)
    _reverse(inventory, book["coverage"])
    for q in questions.values():
        require(q["program"] or q["topic"] in params["topics"], f"empty {q['id']}")
    _samples(result, params["samples"])
    _studio(program)
    result["matrix"] = _matrix(result, params["alternatives"])
    result["report"] = _report(result)
    return result


def geometry(program):
    """Независимые числовые примеры Q016, Q017, Q026, Q030 и Q089. Размеры в метрах."""
    w, h = 1.2, 1.5
    side_gap = 0.12
    shutter = program[46]["parameters"]
    width = w * shutter["share"]
    lamp = program[133]["samples"]["creek"]["width_mm"] / 1000
    return {
        "arch_radius_m": min(w / 2, h),
        "circle_possible": w == h,
        "casing_fits": [program[n]["parameters"]["width_m"] <= side_gap for n in (37, 38)],
        "shutter_pair_fits": [min(0.65, right) >= width for right in (0.65, 0.50)],
        "lamella_spacing_m": program[46]["samples"]["AD"]["louver_spacing_in"] * 0.0254,
        "drawing_step_m": shutter["louver_step_m"],
        "lighting_pair_fits": [min(left, 0.3) >= lamp for left in (0.3, 0.1)],
    }


def _stats(rows):
    totals = Counter(row["basis"] for row in rows)
    public = sum(r["public"] and r["basis"] == Basis.DIRECT for r in rows)
    return {
        **{k: totals[k] for k in Basis},
        "total": len(rows),
        "direct_public": public,
        "direct_local": totals[Basis.DIRECT] - public,
        "mapped": sum(bool(r["inventory"]) for r in rows),
        "with_config": sum(bool(r["parameters"]) for r in rows),
        "with_values": sum(bool(r["parameters"] or r["samples"]) for r in rows),
        "studio": sum(not r["studio"].startswith(("?", "~")) for r in rows),
    }


def _report(result):
    rows = list(result["program"].values())
    old = list(result["inventory"].values())
    modules = {
        result["sources"][row[k]]["path"]
        for row in rows
        for k in ("draw", "rules")
        if row[k] in result["sources"]
    }
    return {
        "accepted_21": None,
        "stages": {s: sum(not r[s].startswith(("?", "~")) for r in rows) for s in STAGES},
        "d39_enums": _d39(),
        "variants": sum(len(r["variants"]) for r in old),
        "related": sum(len(r["related"]) for r in old),
        "matrix": Counter(
            result["matrix"][a][b] for a, b in itertools.combinations(result["program"], 2)
        ),
        "inventory": Counter(r["status"] for r in old),
        "unmapped": sum(not r["program"] for r in old),
        "questions": len(result["questions"]),
        "priorities": {
            p: _stats([r for r in rows if r["priority"] == p]) for p in ("P0", "P1", "P2")
        },
        "families": {t: _stats([r for r in rows if r["task"] == t]) for t in range(827, 837)},
        "links": sum(len(r["inventory"]) for r in rows),
        "baseline_modules": sorted(modules),
        "geometry": geometry(result["program"]),
    }


def validate(book):
    return index(book)["report"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="вся карта и матрица")
    args = parser.parse_args()
    report = index(load()) if args.json else validate(load())
    print(json.dumps(report, ensure_ascii=False, indent=2))
