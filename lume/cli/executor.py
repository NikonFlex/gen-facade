"""Локальное исполнение. Машиночитаемый отчёт на stdout или в каталоге результата."""

import json
from dataclasses import asdict
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from statistics import median

from lume import contracts, data, metrics_core, model, pipeline
from lume.contracts.style_palettes import get_style_rule
from lume.contracts.style_registry import load_style_registry
from lume.metrics_core import rules
from lume.pipeline import baselines, showcase, training

from . import CommandRequest, Outcome


def _generate(req, plan):
    fmt = contracts.InputFormat
    request = pipeline.GenerationRequest(
        plan=plan,
        mode=contracts.PlanMode.BLANK_CUBE,
        brief=req.brief or f"стиль {req.style}",
        seed=req.seed or 0,
        input_format=fmt.GENPLAN_SVG_PX if plan.lstrip().startswith(b"<") else fmt.METRIC_JSON,
        provider_mode=pipeline.ProviderMode.ANALYTIC_PRIOR,
    )
    run = pipeline.generate_portfolio(request)
    if not isinstance(run, pipeline.Portfolio) or not run.solutions:
        raise ValueError(str(run))
    return dict(
        result=run.result.model_dump(mode="json"),
        mask=run.z_plus_mask,
        sheets=[s.sheet.model_dump(mode="json") for s in run.solutions],
    )


def _plans(req, raw):
    if not raw:
        raise ValueError("Нет плана")
    if req.command.name == "run":
        return _generate(req, raw)
    plans = json.loads(raw)
    return [
        _generate(req, json.dumps(p).encode())
        for p in (plans if isinstance(plans, list) else [plans])
    ]


def _raster(raw):
    image = data.vectorize_facade_raster(raw)
    if image.failure:
        raise ValueError(image.failure)
    return _sheet(image.sheet.model_dump_json()) | dict(sheet=image.sheet.model_dump(mode="json"))


@lru_cache(maxsize=3)
def _methods(profile, seed):
    item = _example(profile, seed)
    inputs = item.rich_case.case.inputs
    functions = (
        baselines.run_rule_based_baseline,
        baselines.run_random_valid_baseline,
        baselines.run_raster_vectorize_baseline,
    )
    variants = [f(inputs.plan, inputs.site, inputs.spec, item.seed) for f in functions]
    reports = baselines.compare_methods_on_case({v.method_id: v for v in variants})
    return {"AnalyticPrior": asdict(item.metrics)} | {k: asdict(v) for k, v in reports.items()}


@lru_cache(maxsize=4)
def _example(style, seed):
    return pipeline.build_showcase_house(style, seed)


def _train(req, folder, raw):
    seed = req.seed or 0
    case = data.synthesize_case(
        seed,
        contracts.make_rng(seed),
        metrics_core.total_flux_ulx,
        data.Recipe(style_profile_id=req.style),
    )
    body = raw if req.source else case.inputs.model_dump_json().encode()
    pin = data.SourcePin(source_id="lume", version="1", body_sha256=sha256(body).hexdigest())
    record = data.Record(data.Split.TRAIN, pin, lambda: body)
    options = training.TrainingOptions(output=folder, queue=folder.parent, seed=seed)
    report = pipeline.train_sft(
        (record,), model.ModelConfig.compact(model.Architecture.MASKGIT), options
    )
    return dict(sha256=report.sha256, losses=report.losses)


def _sheet(raw):
    sheet = data.FacadeMarkupSheet.model_validate_json(raw)
    plan, spec = data.markup_to_plan_and_spec(sheet)
    return dict(
        brief=data.synthesize_brief_from_markup(sheet),
        plan=plan.model_dump(mode="json"),
        spec=spec.model_dump(mode="json"),
        measured=dict(
            openings=len(plan.openings),
            roof=sheet.roof_kind,
            eave_m=sheet.eave_height_m,
            ridge_m=sheet.ridge_height_m,
        ),
    )


def _ablation(item):
    source = item.rich_case.case.inputs
    bare = item.details.model_copy(update=dict(decor_placements=()))
    inputs = metrics_core.MetricsEvaluationInput(
        plan=item.plan,
        sheet=item.sheet,
        spec=source.spec,
        details=bare,
        reference_plan=source.plan,
        requested_roof=item.roof_kind,
    )
    return dict(
        full=asdict(item.metrics.alignment),
        without_decor=asdict(metrics_core.evaluate_five_metric_groups(inputs).alignment),
    )


def _describe(item):
    return dict(
        id=item.house_id,
        profile=item.style_profile_id,
        style=item.style_label,
        status=item.result.model_dump(mode="json"),
        mask=item.z_plus_mask,
    )


def _study(req, item):
    if req.command.name == "inspect":
        return _describe(item)
    match req.command.name:
        case "compare":
            reports = _methods(req.style, req.seed)
            return {k: reports[k] for k in ("AnalyticPrior", baselines.Method.RULE)}
        case "ablation":
            return _ablation(item)
        case "bench":
            return _methods(req.style, req.seed)
        case "realtest":
            return dict(
                source="synthetic",
                metrics=asdict(item.metrics),
                sheet=item.sheet.model_dump(mode="json"),
            )


def _analyse(req, item):
    source = item.rich_case.case.inputs
    match req.command.name:
        case "synth":
            return source.model_dump(mode="json")
        case "dataset":
            return dict(
                split=data.Split.TRAIN,
                sha256=sha256(source.model_dump_json().encode()).hexdigest(),
                manifest=source.manifest.model_dump(mode="json"),
            )
        case "calibrate":
            flux = metrics_core.slot_flux_ulx(item.rich_case.case.table)
            return dict(median_flux_ulx=median(flux.values()))
        case "extract":
            return dict(
                walls=len(item.plan.walls),
                openings=len(item.plan.openings),
                roof=item.roof_kind,
                style=item.style_label,
            )
        case "validate":
            return dict(
                certificate=contracts.GenerationResult.model_validate(item.result).z_minus,
                checks=asdict(item.metrics.geometry),
            )
        case "eval":
            return asdict(item.metrics)
    return _study(req, item)


_SNAPSHOT_PROFILES: tuple[int, ...] = tuple(range(1, 25))


@lru_cache(maxsize=2)
def _snapshot(profiles: tuple[int, ...] = _SNAPSHOT_PROFILES):
    result = []
    for profile in profiles:
        seed = 25 if profile == 5 else 28 if profile == 9 else profile
        rich = data.synthesize_rich_house(
            seed, contracts.make_rng(seed), metrics_core.total_flux_ulx, showcase._options(profile)
        )
        source = rich.case.inputs
        result.append(
            dict(
                id=source.spec.house_id,
                manifest=source.manifest.model_dump(mode="json"),
                style=get_style_rule(profile).label,
                yard=rich.yard.chosen_option_id,
            )
        )
    return result


def _input(req, raw, folder):
    from dataclasses import replace

    if req.command.name in ("realtest", "extract", "validate", "inspect"):
        return _sheet(raw)
    source = data.Example.model_validate_json(raw)
    item = _example(source.spec.style_profile_id, source.seed)
    if source.manifest != item.rich_case.case.inputs.manifest:
        raise ValueError("Исходный пример не воспроизводится")
    return _perform(
        replace(req, source=None, style=item.style_profile_id, seed=item.seed), b"", folder
    )


def _perform(req, raw, folder):
    match req.command.name:
        case "run" | "batch":
            return _plans(req, raw)
        case "vectorize":
            return _raster(raw)
        case "train":
            return _train(req, folder, raw)
    if req.source is not None:
        return _input(req, raw, folder)
    match req.command.name:
        case "rules":
            return [i.geometry_rule for i in load_style_registry().items]
        case "guidelines":
            return dict(
                corner_m=rules.CORNER_MARGIN_M,
                pane_m=rules.PANE_MIN_M,
                style=get_style_rule(req.style).model_dump(mode="json"),
            )
        case "studio":
            return _snapshot(_SNAPSHOT_PROFILES)
        case "serve":
            snap = _snapshot(_SNAPSHOT_PROFILES)
            return dict(port=req.port, review=snap[:2], queue=[x["id"] for x in snap])
    item = _example(req.style, req.seed)
    if req.command.name == "export":
        return pipeline.export_showcase_bundle(item, folder).model_dump(mode="json")
    return _analyse(req, item)


def execute(req: CommandRequest) -> Outcome:
    name = req.command.name
    folder = req.output or Path("outputs") / name
    raw = req.source.read_bytes() if req.source else b""
    try:
        result = _perform(req, raw, folder)
    except training.TrainingRejected:
        return Outcome.EXECUTION
    report = json.dumps(dict(command=name, result=result), ensure_ascii=False, allow_nan=False)
    if req.output or name in ("serve", "studio", "train", "export"):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "report.json").write_text(report)
    else:
        print(report)
    return Outcome.SUCCESS
