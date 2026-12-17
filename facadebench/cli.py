"""Command line and paired comparison with fixed denominators."""

import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import median

from shapely.errors import GEOSException

from . import Task, evaluate
from .report import CURRENT, VERSIONS, validate_profile


def _task(path):
    return Task.model_validate_json(path.read_text(encoding="utf-8-sig"))


def _item(folder, key, task, profile):
    files = [p for p in (folder / f"{key}.json", folder / f"{key}.svg") if p.is_file()]
    if not files:
        return {"status": "MISSING"}
    if len(files) > 1:
        return {"status": "INVALID", "error": "Два ответа с одним ID"}
    try:
        source = files[0]
        if source.suffix == ".json":
            source = json.loads(source.read_text(encoding="utf-8-sig"))
            if not isinstance(source, dict):
                raise ValueError("Ожидался JSON-объект")
            if isinstance(source.get("refusal"), dict):
                return {"status": "REFUSED", "refusal": source["refusal"]}
        return evaluate(source, task=task, profile=profile).to_dict()
    except (ValueError, OSError, GEOSException, ArithmeticError) as exc:
        return {"status": "INVALID", "error": str(exc)}


def _summarize(items):
    keys = sorted({key for item in items.values() for key in item.get("checks", {})})
    summary = {}
    for key in keys:
        observations = [item["checks"][key] for item in items.values() if "checks" in item]
        numbers = [o["value"] for o in observations if isinstance(o["value"], int | float)]
        summary[key] = dict(
            counts=dict(Counter(o["status"] for o in observations)),
            median=median(numbers) if numbers else None,
            n=len(numbers),
        )
    return dict(
        counts=dict(Counter(item["status"] for item in items.values())),
        metrics=summary,
        items=items,
    )


def compare(folders, tasks, *, profile=CURRENT):
    """Match predictions by file stem against an independent task directory."""
    expected = {p.stem: _task(p) for p in sorted(Path(tasks).glob("*.json"))}
    if not expected:
        raise ValueError("Нет заданий JSON")
    for task in expected.values():
        validate_profile(profile, task)
    methods = {}
    for directory in folders:
        folder = Path(directory)
        if not folder.is_dir() or folder.name in methods:
            raise ValueError(f"Каталог не найден или имя повторяется: {folder}")
        methods[folder.name] = _summarize(
            {k: _item(folder, k, t, profile) for k, t in expected.items()}
        )
    return dict(profile=f"facadebench/{profile}", total=len(expected), methods=methods)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="facadebench")
    cmd = parser.add_subparsers(required=True)
    single = cmd.add_parser("evaluate")
    single.add_argument("source", type=Path)
    single.add_argument("--task", type=Path)
    single.add_argument("--metrics", help="IDs or groups separated by commas")
    single.add_argument("--html", type=Path)
    batch = cmd.add_parser("compare")
    batch.add_argument("folders", nargs="+", type=Path)
    batch.add_argument("--tasks", required=True, type=Path)
    for sub in (single, batch):
        sub.add_argument("--json", type=Path)
        sub.add_argument("--profile", choices=VERSIONS, default=CURRENT)
    args = parser.parse_args(argv)
    try:
        if hasattr(args, "source"):
            result = evaluate(
                args.source,
                profile=args.profile,
                task=_task(args.task) if args.task else None,
                metrics=args.metrics.split(",") if args.metrics else None,
            )
            if args.html:
                result.save_html(args.html)
            data = result.to_dict()
        else:
            data = compare(args.folders, args.tasks, profile=args.profile)
        output = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)
        if args.json:
            args.json.write_text(output + "\n", encoding="utf-8")
        else:
            print(output)
    except (ValueError, OSError, GEOSException, ArithmeticError) as exc:
        parser.error(str(exc))
