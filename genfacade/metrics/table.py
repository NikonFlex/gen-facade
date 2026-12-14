"""Таблица метрик (`evaluation: Метрики одной командой`, gf#16): папка листов → строка таблицы.

Папка результатов метода:

    <папка>/<дом>.json   — лист фасадов (FacadeSheet); ответ, который не разобрался, —
                           любой другой JSON, например {"error": "…"}: он считается невалидным

Пять групп ТЗ и две свои:
- valid       — доля домов, у которых лист разобран и его SVG читается обратно;
- geometry    — доля домов без ошибок геометрии: семь видов брака и разбор SVG;
- plan        — согласованность с планом: проёмы плана на месте, запретные зоны пусты, углы;
- structure   — расстояние Вассерштейна величин стены до эталона в долях разброса эталона,
                среднее по величинам; меньше — ближе к эталону;
- diversity   — среднее расстояние между раскладками случайных пар стен, признаки — в долях
                разброса эталона;
- description — доля выполненных требований описания, видных на чертеже;
- fid, kid    — визуальное сходство растров стен с эталоном (visual.py, gf#143); меньше — ближе;
                считаются по разобранным листам, без torch-fidelity — None;
- svd         — SVD-метрика Beyond Segmentation, вспомогательная: рядом окна на стену;
- rules       — метрика правдоподобия, слой правил (gf#210): средняя доля выполненных случаев
                правил свода, включённых в метрику (`use = ["metric"]`, config/guidelines.toml);
- c2st, density, coverage — слой «отличим ли от настоящего» против эталона (realism.py):
                c2st 0,5 — не отличить, 1,0 — разделимы; density ≈ 1 и coverage ≈ 1 — как эталон.
                Все три — средние по `[realism] subsets` подвыборкам, уравнивающим метод с
                эталоном (density и coverage — только когда стен метода больше);
- c2st_sd     — разброс c2st: стандартное отклонение одиночных подвыборок, из которых среднее.
Доли — от всех домов папки: неразобранный дом не проходит ни одной проверки.
"""

import json
import sys
from pathlib import Path
from statistics import mean
from typing import NamedTuple

import numpy
from pydantic import ValidationError

from genfacade import guidelines
from genfacade.config import Config
from genfacade.metrics import bootstrap, measures, prompt, realism, visual
from genfacade.render.svg import sheet_svg
from genfacade.schema import FacadeSheet, HouseScore, Rule, Violation
from genfacade.validate import DEFECTS, errors, validate_svg

METRICS = "metrics.json"
GEOMETRY = {Rule.SVG_PARSE, *DEFECTS}
PLAN = {Rule.PLAN_OPENING, Rule.FORBIDDEN, Rule.CORNER}
# Слой «отличим ли»: ключи строки в порядке (*c2st_subsets, *density_coverage_subsets). Оценки дома
# — по члену HouseScore: добавили оценку — колонка появилась сама, строка и COLUMNS из одного места.
REALISM = ("c2st", "c2st_sd", "density", "coverage")
HOUSE_COLUMNS = {s: f"house_{s}" for s in HouseScore}
COLUMNS = ("valid", "geometry", "plan", "structure", "diversity", "description",
           "prompt", "prompt_coverage", "fid", "kid",
           "svd", "rules", *REALISM, *HOUSE_COLUMNS.values(), "windows_per_wall")


class Item(NamedTuple):
    """Дом из папки: лист (None — не разобран) и ошибки валидатора на его SVG."""

    name: str
    sheet: FacadeSheet | None
    errors: list[Violation]


class Reference(NamedTuple):
    """Эталон: значения величин структуры, разброс признаков стен, признаки Inception растров
    стен (None — torch-fidelity не установлен) и признаки стен для слоя «отличим ли»."""

    structure: dict[str, list[float]]
    scale: list[float]
    inception: numpy.ndarray | None
    realism: numpy.ndarray


def load(folder: Path, cfg: Config, expected_ids: set[str] | None = None) -> list[Item]:
    if expected_ids is not None:
        return [_item(path, cfg) if (path := folder / f"{name}.json").is_file()
                else Item(name, None, []) for name in sorted(expected_ids)]
    return [_item(p, cfg) for p in sorted(folder.glob("*.json")) if p.name != METRICS]


def _item(path: Path, cfg: Config) -> Item:
    try:
        sheet = FacadeSheet.model_validate_json(path.read_text())
    except ValidationError:
        return Item(path.stem, None, [])
    # Проверяется то, что на чертеже: лист рисуется и читается обратно.
    svg = sheet_svg(sheet, cfg, annotations=False)
    return Item(path.stem, sheet, errors(validate_svg(svg, sheet, cfg.checks)))


def valid(item: Item) -> bool:
    return item.sheet is not None and Rule.SVG_PARSE not in _rules(item)


def _scale(values) -> float:
    return float(realism.reference_scale(numpy.asarray(values)))


def reference(items: list[Item], cfg: Config) -> Reference:
    sheets = _sheets(items)
    walls = [measures.features(f, s.spec) for s in sheets for f in s.facades]
    scale = [_scale(col) for col in zip(*walls, strict=True)] if walls else [1.0] * 5
    return Reference(measures.structure(sheets), scale, _inception(sheets, cfg),
                     realism.walls(sheets, cfg.metrics.realism))


def _inception(sheets: list[FacadeSheet], cfg: Config) -> numpy.ndarray | None:
    if not visual.available():
        return None
    return visual.features(visual.masks(sheets, cfg.metrics.visual), cfg.metrics.visual)


def _sheets(items: list[Item]) -> list[FacadeSheet]:
    return [i.sheet for i in items if i.sheet is not None]


def row(items: list[Item], ref: Reference, cfg: Config,
        prompts: dict[str, str] | None = None) -> dict:
    """Строка таблицы и подробности по папке."""
    n, sheets = len(items), _sheets(items)
    walls = [(f, s.spec) for s in sheets for f in s.facades]
    checks = {name: sum(check(s) for s in sheets) / n
              for name, check in measures.DESCRIPTION.items()} if n else {}
    distances = _structure(sheets, ref, cfg)
    rules = _guidelines(sheets, cfg)
    prompt_metrics = _prompt_metrics(items, cfg, prompts)
    prompt_count = prompt_metrics.pop("prompt_count")
    return {
        "count": n,
        "valid": _share(sum(map(valid, items)), n),
        "geometry": _share(sum(i.sheet is not None and not _rules(i) & GEOMETRY
                               for i in items), n),
        "plan": _share(sum(i.sheet is not None and not _rules(i) & PLAN for i in items), n),
        "structure": _mean([d for d in distances.values() if d is not None]),
        "diversity": _diversity(walls, ref, cfg),
        "description": _mean(list(checks.values())),
        **prompt_metrics,
        **_visual(sheets, ref, cfg),
        "svd": _mean([measures.svd_score(f, spec, cfg.metrics.svd) for f, spec in walls]),
        "rules": _mean(list(rules.values())),
        **_realism(sheets, ref, cfg),
        "windows_per_wall": _mean([len(measures.windows(f)) for f, _ in walls]),
        "details": {"structure": distances, "description": checks, "rules": rules,
                    "errors": _counts(items), "walls": len(walls),
                    "rasters": len(walls) if ref.inception is not None else 0,
                    "prompt_count": prompt_count,
                    "invalid_ids": [i.name for i in items if not valid(i)]},
    }


def _prompt_metrics(items: list[Item], cfg: Config,
                    prompts: dict[str, str] | None) -> dict[str, float | None]:
    """Соответствие описанию и датчик покрытия (gf#400): усреднение по разобранным домам."""
    catalog = (prompts if prompts is not None
               else {k: v["text"] for k, v in prompt.load_prompts(cfg).items()})
    scores, covs = [], []
    for item in items:
        if item.sheet is None:
            continue
        text = catalog.get(item.name)
        if not text:
            continue
        ev = prompt.evaluate(text, item.sheet, cfg)
        covs.append(ev.coverage)
        if ev.score is not None:
            scores.append(ev.score)
    return {"prompt": _mean(scores), "prompt_coverage": _mean(covs), "prompt_count": len(scores)}


def _guidelines(sheets: list[FacadeSheet], cfg: Config) -> dict[str, float]:
    """Правила свода, включённые в метрику: доля выполненных случаев по всем домам папки."""
    return {key: round(mean(ok for cases in houses for ok in cases), 4)
            for key, houses in guidelines.metric_cases(sheets, cfg) if any(houses)}


def _realism(sheets: list[FacadeSheet], ref: Reference, cfg: Config) -> dict:
    ours = realism.walls(sheets, cfg.metrics.realism)
    if not len(ours) or not len(ref.realism):
        return dict.fromkeys((*REALISM, *HOUSE_COLUMNS.values()))
    a, b = realism.standardized(ours, ref.realism)
    settings, seed = cfg.metrics.realism, cfg.metrics.seed
    dc = realism.density_coverage_subsets(a, b, settings, numpy.random.default_rng(seed))
    c = realism.c2st_subsets(a, b, numpy.random.default_rng(seed), settings.subsets)
    dc, c = dc or (None, None), c or (None, None)
    return {**dict(zip(REALISM, map(_round, (*c, *dc)), strict=True)),
            **_houses(sheets, ref, cfg)}


def _houses(sheets: list[FacadeSheet], ref: Reference, cfg: Config) -> dict:
    """Средние по домам строки обе оценки дома (gf#245): каждый дом — против всего эталона."""
    settings = cfg.metrics.realism
    scores = [realism.house_scores(realism.walls([s], settings), ref.realism, settings)
              for s in sheets]

    def column(k: HouseScore) -> float | None:
        return _mean([v for s in scores if (v := s[k]) is not None])

    return {HOUSE_COLUMNS[k]: _round(column(k)) for k in HouseScore}


def _round(v: float | None) -> float | None:
    return None if v is None else round(v, 4)


def _visual(sheets: list[FacadeSheet], ref: Reference, cfg: Config) -> dict:
    ours = _inception(sheets, cfg)
    if ours is None or ref.inception is None:
        return {"fid": None, "kid": None}
    return visual.scores(ours, ref.inception, cfg.metrics.visual)


def _rules(item: Item) -> set[Rule]:
    return {v.rule for v in item.errors}


def _structure(sheets: list[FacadeSheet], ref: Reference, cfg: Config) -> dict:
    """Масштаб задаёт только эталон. При σ < SCALE_EPS оставляем исходные единицы."""
    ours, out = measures.structure(sheets), {}
    for name, theirs in ref.structure.items():
        if not ours[name] or not theirs:
            out[name] = None
            continue
        d = measures.wasserstein(ours[name], theirs, cfg.metrics.quantile_points)
        out[name] = round(d / _scale(theirs), 4)
    return out


def _diversity(walls: list, ref: Reference, cfg: Config) -> float | None:
    if len(walls) < 2:
        return None
    x = numpy.array([measures.features(f, spec) for f, spec in walls]) / ref.scale
    rng = numpy.random.default_rng(cfg.metrics.seed)
    pairs = measures.pairs(len(x), cfg.metrics.pairs, rng)
    return round(float(numpy.mean([numpy.linalg.norm(x[i] - x[j]) for i, j in pairs])), 4)


def _counts(items: list[Item]) -> dict:
    out: dict[str, int] = {"unparsed": sum(i.sheet is None for i in items)}
    for i in items:
        for rule in _rules(i):
            out[rule] = out.get(rule, 0) + 1
    return out


def _share(k: int, n: int) -> float | None:
    return round(k / n, 4) if n else None


def _mean(values: list[float]) -> float | None:
    return round(mean(values), 4) if values else None


def _intervals(items: list[Item], targets: list[Item], ref: Reference, cfg: Config,
               prompts: dict[str, str] | None) -> dict:
    columns = ("valid", "geometry", "plan", "rules", "prompt", *HOUSE_COLUMNS.values(),
               "structure", "c2st", "density", "coverage", "fid", "kid")
    ci: dict = dict.fromkeys(columns)
    if len(items) < 2:
        return ci
    w = bootstrap.weights(len(items), cfg)
    ci["valid"] = bootstrap.average(w, list(map(valid, items)))
    for key, defects in (("geometry", GEOMETRY), ("plan", PLAN)):
        ci[key] = bootstrap.average(w, [i.sheet is not None and not _rules(i) & defects
                                        for i in items])
    sheets = _sheets(items)
    if len(sheets) < 2:
        return ci
    ci["prompt"] = bootstrap.average(w, [_prompt_metrics([i], cfg, prompts)["prompt"]
                                         for i in items])
    subset = w[:, [i.sheet is not None for i in items]]
    ci["rules"] = bootstrap.rules(subset, sheets, cfg)
    ci["structure"] = bootstrap.structure(subset, sheets, ref.structure, cfg)
    scores = [_houses([s], ref, cfg) for s in sheets]
    for column in HOUSE_COLUMNS.values():
        ci[column] = bootstrap.average(subset, [score[column] for score in scores])
    target_sheets = [i.sheet for i in targets]
    ci.update(bootstrap.wall_intervals(w, [i.sheet for i in items], target_sheets, cfg))
    return ci


def run(folders: list[Path], ref_folder: Path, cfg: Config, out: Path,
        prompts: dict[str, str] | None = None, *, paired: set[Path] | None = None,
        expected_ids: set[str] | None = None) -> Path:
    """Строка на папку против эталона из ref_folder → metrics.json в out и таблица в консоль."""
    if not visual.available():
        print("fid и kid не считаются: нет torch-fidelity — pip install -e '.[visual]'",
              file=sys.stderr)
    targets = load(ref_folder, cfg, expected_ids)
    ref = reference(targets, cfg)
    ids = {i.name for i in targets}
    rows = {}
    for folder in folders:
        matched = paired is not None and folder in paired
        items = load(folder, cfg, ids if matched else None)
        result = row(items, ref, cfg, prompts)
        if matched:
            result["details"]["ci"] = _intervals(items, targets, ref, cfg, prompts)
        rows[str(folder)] = result
    report = {"reference": str(ref_folder), "rows": rows,
              "invalid_reference_ids": [i.name for i in targets if not valid(i)]}
    out.mkdir(parents=True, exist_ok=True)
    (out / METRICS).write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(table(report))
    return out / METRICS


def table(report: dict) -> str:
    """Строки таблицы для консоли: папка и колонки COLUMNS."""
    names = list(report["rows"])
    width = max((len(n) for n in names), default=0) + 2
    lines = ["папка".ljust(width) + "".join(c.rjust(17) for c in COLUMNS)]
    for name in names:
        r = report["rows"][name]
        lines.append(name.ljust(width) + "".join(str(r[c]).rjust(17) for c in COLUMNS))
    return "\n".join(lines)
