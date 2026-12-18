"""gf#162. python -m tools.frontier plan | probe | run."""

import argparse
import hashlib
import json
import shutil
import sys
from enum import StrEnum
from pathlib import Path

from genfacade import config, llm
from genfacade.models import step1_lora
from genfacade.schema import Mode
from genfacade.train import tokens
from tools import frontier_end, frontier_layout, frontier_text
from tools.frontier_calls import SETTINGS, Channel, Journal, Stop, check_gemini, command


class Action(StrEnum):
    PLAN = "plan"
    PROBE = "probe"
    RUN = "run"
    SCORE = "score"
    QWEN = "qwen"


def probe_json(provider, call):
    answer = call(provider, "json", "Верни ровно один JSON-объект с полем floors равным числу 2.")
    try:
        return json.loads(answer) == {"floors": 2}
    except ValueError:
        return False


def probe_layout(provider, call, cfg, pool):
    mode = Mode.BLIND
    # Для проверки транспорта берём только синтетику train.
    target, example = (s.sheet for s in pool.shots[:2])
    bare = tokens.bare(tokens.given_sides(target, mode))
    pool = llm.Pool([llm.shot(example)])
    model = frontier_layout.external(provider, call, pool, "probe")
    prompt = model.prompt(bare, mode, cfg)
    [answer] = model.answers(prompt, bare, 0, cfg, 1)
    return not isinstance(answer, tokens.TokenError)


def check_words(actual, expected):
    if actual != expected:
        raise Stop(f"Словарь чекпойнта ({len(actual)}) отличается от условия ({len(expected)})")


def options(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", type=Action, choices=list(Action))
    parser.add_argument("--abandon-pending", action="store_true",
                        help="Пометить прерванные вызовы отказами без повторной оплаты")
    parser.add_argument("--out", type=Path, default=Path("outputs/frontier/main"))
    parser.add_argument("--providers", nargs="+", choices=list(SETTINGS["models"]),
                        default=list(SETTINGS["models"]))
    parser.add_argument("--steps", nargs="+", choices=("text", "layout", "end"),
                        default=["layout", "text", "end"])
    parser.add_argument("--limit", type=int, default=0, help="Сколько входов из каждого источника")
    parser.add_argument("--manifest", type=Path, default=Path(SETTINGS["manifest"]))
    parser.add_argument("--qwen-pack", type=Path, help="Ответы шага 1 с машины GPU")
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument("--multi-turn", action="store_true")
    parser.add_argument("--json-layout", action="store_true")
    parser.add_argument("--manual-only", action="store_true", help="Шаг 4 без BuildingNet")
    parser.add_argument("--repeats", type=int, default=1, help="Независимые повторы шага 4")
    parser.add_argument("--max-calls", type=int, default=0, help="Предел на одного поставщика")
    args = parser.parse_args(argv)
    if args.repeats < 1 or min(args.limit, args.max_calls) < 0:
        parser.error("Неверные лимиты")
    if len(set(args.providers)) != len(args.providers) or len(set(args.steps)) != len(args.steps):
        parser.error("Повтор поставщика или этапа")
    return args


def _digest(paths):
    sha = hashlib.sha256()
    for path in sorted(paths):
        sha.update(str(path).encode() + b"\0")
        with path.open("rb") as file:
            sha.update(hashlib.file_digest(file, "sha256").digest())
    return sha.hexdigest()


def _save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False))
    tmp.replace(path)


def _identity(args, cfg, models):
    sources = [*Path("tools").glob("frontier*.py"), Path("tools/frontier.toml"),
               *Path("genfacade").rglob("*.py"), *Path("genfacade/config").glob("*.toml")]
    files = []
    if "text" in args.steps:
        files.extend(frontier_text.DATASETS.values())
    if "end" in args.steps:
        files.extend([args.manifest, *frontier_end.inputs(args.manifest, args.limit)])
    if {"layout", "end"}.intersection(args.steps):
        files.append(cfg.models.layout.checkpoint)
        files.extend(cfg.data.paths.samples_dir.glob("*/*.json"))
    if args.qwen_pack:
        files.append(args.qwen_pack / "qwen.json")
    elif {"text", "end"}.intersection(args.steps):
        adapter = step1_lora.predictor_from_env().adapter_dir
        if not adapter:
            raise Stop("Нет адаптера шага 1")
        files.extend([adapter / "adapter_config.json", adapter / "adapter_model.safetensors"])
    return {"code": _digest(sources), "inputs": _digest(files), "models": models,
            "steps": args.steps, "limit": args.limit, "repeats": args.repeats,
            "manual_only": args.manual_only, "multi_turn": args.multi_turn,
            "json_layout": args.json_layout, "vocabulary": tokens.vocabulary(cfg)}


def _bind(folder, identity):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "manifest.json"
    if path.exists():
        if json.loads(path.read_text()) != identity:
            raise Stop("Манифест изменился. Для нового опыта укажите другой --out")
    elif any(folder.iterdir()):
        raise Stop("Каталог без манифеста уже занят")
    else:
        _save(path, identity)


def plan(args, cfg):
    budget = {}
    if "layout" in args.steps:
        counts = frontier_layout.counts(cfg, args.limit, not args.manual_only)
        for source, houses in counts.items():
            first = sum(houses.values()) * len(Mode)
            print(f"{source}: {len(houses)} домов, до {first} первичных вызовов")
            series = args.repeats * (1 + args.json_layout)
            budget[source] = first * cfg.baselines.llm.attempts * series
    if "text" in args.steps:
        budget["text"] = frontier_text.budget(args.limit, multi_turn=args.multi_turn)
    if "end" in args.steps:
        budget["end"] = frontier_end.budget(cfg, args.manifest, args.limit,
                                            cfg.baselines.llm.attempts)
    return budget


def _weights(cfg):
    import torch

    checkpoint = torch.load(cfg.models.layout.checkpoint, map_location="cpu", weights_only=True)
    check_words(list(checkpoint["vocabulary"]), tokens.vocabulary(cfg))
    frontier_layout.local_model(cfg)


def _probe(args, cfg, models):
    folder = args.out.with_name(args.out.name + "-probe")
    _bind(folder, {"models": models, "settings": SETTINGS})
    pool = llm.Pool.load(cfg)
    checks = {}
    with Journal(folder, models, 2) as journal:
        for provider in models:
            try:
                checks[provider] = {"json": probe_json(provider, journal)}
                checks[provider]["layout_decode"] = probe_layout(provider, journal, cfg, pool)
            except (ValueError, RuntimeError) as exc:
                checks[provider] = {"error": str(exc)}
        result = {"checks": checks, "calls": journal.stats()}
    _save(folder / "probe.json", result)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return int(any(row.get("error") or not all(row.values()) for row in checks.values()))


def _pack_inputs(args):
    # На GPU для шага 1 достаточно текстов, без SVG, датасета раскладок и их весов.
    files = [*Path("tools").glob("frontier*.py"), *Path("genfacade").rglob("*.py"),
             *Path("genfacade/config").glob("*.toml")]
    if "text" in args.steps:
        files.extend(frontier_text.DATASETS.values())
    if "end" in args.steps:
        files.append(args.manifest)
    return {"signature": _digest(files), "limit": args.limit, "multi_turn": args.multi_turn,
            "steps": sorted({"text", "end"}.intersection(args.steps))}


def _offline(*args):
    raise Stop("В подготовке Qwen внешние вызовы запрещены")


def _local_cases(args):
    result = {}
    for case in frontier_end._cases(args.manifest, args.limit):
        try:
            answer = frontier_text.predict(frontier_text.Control.LOCAL, _offline,
                                           case.id, case.text, None)
            result[case.id] = answer.model_dump(mode="json")
        except RuntimeError as exc:
            result[case.id] = {"failure": str(exc)}
    return result


def _prepare_qwen(args, cfg):
    if args.qwen_pack or not {"text", "end"}.intersection(args.steps):
        raise Stop("Для qwen нужны исходные тексты или сквозной набор")
    predictor = frontier_text._local()
    adapter = predictor.adapter_dir
    if adapter is None:
        raise Stop("Нет адаптера шага 1")
    weights = _digest([adapter / "adapter_config.json", adapter / "adapter_model.safetensors"])
    source = {"inputs": _pack_inputs(args), "weights": weights, "base": predictor.base_model}
    _bind(args.out, source)
    frontier_text.preflight()
    pack = dict(source)
    if "text" in args.steps:
        pack["text"] = frontier_text.run(cfg, args.out / "text", [], _offline, args.limit,
                                         multi_turn=args.multi_turn)
    if "end" in args.steps:
        pack["end"] = _local_cases(args)
    _save(args.out / "qwen.json", pack)
    print(args.out / "qwen.json")
    return 0


def load_pack(args):
    pack = json.loads((args.qwen_pack / "qwen.json").read_text())
    if pack.get("inputs") != _pack_inputs(args) or not pack.get("weights"):
        raise Stop("Код или задания изменились, пересоберите пакет Qwen")
    if "end" in args.steps:
        expected = {c.id for c in frontier_end._cases(args.manifest, args.limit)}
        if set(pack["end"]) != expected:
            raise Stop("В пакете недостаёт ответов для сквозной проверки")
        for reply in pack["end"].values():
            if "failure" not in reply:
                frontier_end.Step1Response.model_validate(reply)
    if "text" in args.steps:
        for name, records in frontier_text._records(args.limit).items():
            for control in frontier_text.Control:
                if pack["text"][name][control]["n"] != len(records):
                    raise Stop("Неполный контрольный набор Qwen")
    return pack


def _series(args, cfg, call):
    common = cfg, args.out, args.providers, call, args.limit
    result = {}
    for step in args.steps:
        path = args.out / f"{step}.json"
        if path.exists():
            result[step] = json.loads(path.read_text())
            continue
        print(f"Этап {step}", flush=True)
        result[step] = _stage(step, args, common)
        _save(path, result[step])
    return result


def _stage(name, args, common):
    cfg, folder, providers, call, limit = common
    ctx = cfg, folder / name, providers, call, limit
    if name == "text":
        result = frontier_text.run(*ctx, local=not args.qwen_pack, multi_turn=args.multi_turn)
        if args.qwen_pack:
            for dataset, controls in args.pack["text"].items():
                result[dataset].update(controls)
        return result
    if name == "end":
        return frontier_end.run(*ctx, manifest=args.manifest, attempts=cfg.baselines.llm.attempts,
                                prepared=args.pack.get("end"))
    return frontier_layout.run(*ctx, buildingnet=not args.manual_only, repeats=args.repeats,
                               attempts=cfg.baselines.llm.attempts, json_layout=args.json_layout)


def _report(folder, cfg, report):
    from tools import frontier_report

    if "layout" in report:
        report["scores"] = frontier_layout.score(cfg, folder / "layout", report["layout"])
    _save(folder / "report.json", report)
    frontier_report.write(folder, report, cfg)
    print(folder / "summary.md")


def _run(args, cfg, models, cap):
    if args.max_calls < cap:
        raise Stop(f"Нужно явное разрешение --max-calls {cap} на поставщика")
    args.pack = load_pack(args) if args.qwen_pack else {}
    _channels(models)
    if not args.qwen_pack and {"text", "end"}.intersection(args.steps):
        frontier_text.preflight()
    _bind(args.out, _identity(args, cfg, models))
    with Journal(args.out, models, cap) as journal:
        if args.abandon_pending:
            journal.abandon_pending()
        result = _series(args, cfg, journal)
        result["calls"] = journal.stats()
    _save(args.out / "calls.json", result["calls"])
    _report(args.out, cfg, result)
    return int(any(row["failed"] for row in result["calls"].values()))


def _channels(models):
    for provider, model in models.items():
        binary = command(provider, model)[0]
        if not shutil.which(binary):
            raise Stop(f"Нет CLI {binary}")
    if Channel.GEMINI in models:
        check_gemini(models[Channel.GEMINI])


def main(argv=None):
    args = options(argv)
    cfg = config.load()
    if args.checkpoint:
        settings = cfg.models.layout.model_copy(update={"checkpoint": args.checkpoint})
        cfg = cfg.model_copy(update={"models": cfg.models.model_copy(update={"layout": settings})})
    models = {p: SETTINGS["models"][p] for p in args.providers}
    if args.action is Action.QWEN:
        return _prepare_qwen(args, cfg)
    if args.action is Action.SCORE:
        manifest = json.loads((args.out / "manifest.json").read_text())
        files = [*manifest["steps"], "calls"]
        _report(args.out, cfg, {s: json.loads((args.out / f"{s}.json").read_text()) for s in files})
        return 0
    budget = {"probe": 2} if args.action is Action.PROBE else plan(args, cfg)
    cap = sum(budget.values())
    print(f"{models}\nПредел на одного: {budget} = {cap}, всего {len(models) * cap}, "
          f"из них DeepSeek {cap if Channel.DEEPSEEK in models else 0}", flush=True)
    if args.action is Action.PROBE:
        if args.max_calls != cap:
            raise Stop("Для проверки укажите --max-calls 2")
        return _probe(args, cfg, models)
    if {"layout", "end"}.intersection(args.steps):
        _weights(cfg)
    if args.action is Action.PLAN:
        return 0
    return _run(args, cfg, models, cap)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (Stop, ValueError, RuntimeError, OSError) as exc:
        sys.exit(f"Остановлено: {exc}")
