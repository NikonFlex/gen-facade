"""Повтор сцен генератора на заданных входах и подсчёт покрытия."""

import hashlib
import json
import shutil
import subprocess
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from tools.hybrid.fresh.format33 import codec, wire
from tools.hybrid.fresh.world33 import description

HERE = Path(__file__).parent
SITE = Path("tmp/gf31/site")


def invoke(site, command, obj=None):
    node = shutil.which("node")
    if not node:
        raise ValueError("Для сборки сцены нужен Node.js")
    run = subprocess.run(  # noqa: S603 - fixed CLI, input data goes to stdin only
        [node, "--max-old-space-size=512", str(HERE / "runner.mjs"), command, str(site)],
        input=json.dumps(obj, ensure_ascii=False, allow_nan=False),
        capture_output=True,
        text=True,
        timeout=600 if command == "audit" else 15,
        check=False,
    )
    if run.returncode:
        raise ValueError(run.stderr.strip()[:360] or "Сборка остановлена")
    if command == "audit":
        return [json.loads(line) for line in run.stdout.splitlines()]
    return json.loads(run.stdout)


def library(site):
    meta = invoke(site, "cases")
    known = set(meta["defaults"]) | {"upper", "decor", "gableForm"}
    if set(description.BY_NAME) != known:
        raise ValueError(f"Расхождение справочника: {known ^ description.BY_NAME.keys()}")
    if len({r["id"] for r in meta["rows"]}) != len(meta["rows"]):
        raise ValueError("Повтор идентификатора")
    return meta


def sha(value):
    return hashlib.sha256(wire.json_text(value).encode()).hexdigest()


def sources(site):
    paths = [site / "index.html", site / "catalog.json", site / "gallery/projects.json"]
    paths += [
        p for p in HERE.iterdir() if p.suffix in (".py", ".mjs", ".tsv") and p.name != "ui.mjs"
    ]
    paths += list((HERE.parent / "synth").glob("*.mjs"))
    paths += [Path(m.__file__) for m in (wire, codec)]
    hashes = {}
    for p in sorted(paths):
        name = p.relative_to(HERE.parent).as_posix() if p.is_relative_to(HERE.parent) else p.name
        hashes[name] = hashlib.sha256(p.read_bytes()).hexdigest()
    if len(hashes) != len(paths):
        raise ValueError("Повтор имени файла при проверке версии")
    return hashes


def survey(site):
    meta = library(site)
    rows = meta["rows"]
    work = []
    supplied, changed = Counter(), Counter()
    groups = defaultdict(list)
    for row in rows:
        kind, data = row["kind"], row["data"]
        groups[row["group"]].append(row)
        inp = data if kind == "I1" else data["input"]
        supplied.update(inp.keys())
        changed.update(
            k for k, v in inp.items() if k not in meta["defaults"] or v != meta["defaults"][k]
        )
        forms = description.forms(kind, data)
        _, via_yaml = description.parse("yaml", forms["yaml"])
        _, back = description.parse("compact", wire.write(kind, via_yaml))
        work.append(dict(id=row["id"], kind=kind, data=data, back=back))
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = [pool.submit(invoke, site, "audit", work[i::3]) for i in range(3)]
        outcomes = [{} for _ in work]
        for i, job in enumerate(jobs):
            outcomes[i::3] = job.result()
    if [r["id"] for r in outcomes] != [r["id"] for r in rows]:
        raise ValueError("Пропуск, повтор или изменение порядка")
    by_id = {r["id"]: r for r in outcomes}
    totals = {}
    for key, series in groups.items():
        results = [by_id[r["id"]] for r in series]
        totals[key] = dict(
            n=len(series),
            unique=len({sha(r["data"]) for r in series}),
            inputs_sha256=sha([r["data"] for r in series]),
            replay_sha256=sha(results),
            modes=dict(Counter(r.get("mode", "error") for r in results)),
            with_neighbours=sum(bool(r.get("neighbours")) for r in results),
            terraced=sum(bool(r.get("steps")) for r in results),
            applied_codes=len({i for r in results for i in r.get("applied", [])}),
        )
    paths = sources(site)
    return dict(
        sources_sha256=sha(paths),
        studio_sha256=paths["index.html"],
        catalog_sha256=paths["catalog.json"],
        gallery_sha256=paths["projects.json"],
        groups=totals,
        by_kind={
            kind: dict(n=len(records), unique=len({sha(r["data"]) for r in records}))
            for kind in ("G1", "I1")
            if (records := [r for r in rows if r["kind"] == kind])
        },
        fields={k: dict(present=supplied[k], modified=changed[k]) for k in description.BY_NAME},
        control=invoke(site, "experiment"),
        failures=[r for r in outcomes if "error" in r],
    )
