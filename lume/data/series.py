"""Экспорт PlanIR и раскладок layout-study. Файлы публикуются одной операцией."""

import json
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from hashlib import file_digest, sha256
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from typing import BinaryIO

from pydantic import BaseModel

from lume import contracts, data
from lume.contracts.base import FROZEN_CONFIG
from lume.data.sampling import Mode, Sampler, SeriesConfig
from lume.data.study import Layout, read_layouts
from lume.data.train_profile import DIGEST


class Sample(BaseModel):
    model_config = FROZEN_CONFIG
    seed: int
    recipe: data.Recipe
    compact: data.CompactSize | None
    plan: contracts.PlanIR
    doors: dict[str, contracts.DoorKind]


def _sample(seed: int, options: data.RichHouseOptions) -> tuple[Sample, Layout]:
    plan, spec, _, yard, kinds = data.house_layout(seed, contracts.make_rng(seed), options)
    entry = tuple(o for o in plan.openings if o.is_main_entrance)
    windows = tuple(o for o in plan.openings if o.opening_id not in kinds)
    if len(entry) != 1 or not windows or entry[0] in windows:
        raise ValueError(f"Нет входа или окон при seed={seed}")
    blank = plan.model_copy(update=dict(openings=entry, mode=contracts.PlanMode.BLANK_CUBE))
    layout = Layout(plan=blank, windows=windows, spec=spec, site=yard.site, seed=seed)
    return Sample(
        seed=seed, recipe=options.recipe, compact=options.compact, plan=plan, doors=kinds
    ), layout


def _range(values):
    return dict(min=min(values), median=median(values), max=max(values))


@dataclass
class _Stats:
    recipes: list[data.Recipe] = field(default_factory=list)
    short: list[float] = field(default_factory=list)
    long: list[float] = field(default_factory=list)
    windows: list[int] = field(default_factory=list)
    doors: Counter = field(default_factory=Counter)
    retries: int = 0
    projection_rejections: int = 0
    memory_rejections: int = 0

    def add(self, sample: Sample, layout: Layout):
        points = [w.start for w in sample.plan.walls]
        x = [p.x for p in points]
        y = [p.y for p in points]
        short, long = sorted((max(x) - min(x), max(y) - min(y)))
        self.short.append(short)
        self.long.append(long)
        self.recipes.append(sample.recipe)
        self.windows.append(len(layout.windows))
        self.doors.update(sample.doors.values())

    def report(self):
        return dict(
            count=len(self.recipes),
            duplicate_retries=self.retries,
            projection_rejections=self.projection_rejections,
            memory_rejections=self.memory_rejections,
            short_m=_range(self.short),
            long_m=_range(self.long),
            windows=_range(self.windows),
            doors=self.doors,
            styles=Counter(r.style_profile_id for r in self.recipes),
            templates=Counter(r.template for r in self.recipes),
            template_roofs=Counter(f"{r.template}/{r.roof}" for r in self.recipes),
            roofs=Counter(r.roof for r in self.recipes),
            storeys=Counter(r.full_storeys for r in self.recipes),
            attics=sum(r.has_attic for r in self.recipes),
        )


type Prepare = Callable[[tuple[data.Record, ...]], object]


def _signature(plan: contracts.PlanIR) -> str:
    points = sorted((w.start.x, w.start.y, w.end.x, w.end.y) for w in plan.walls)
    return sha256(json.dumps(points).encode()).hexdigest()


def _manifest(directory: Path):
    try:
        report = json.loads((directory / "report.json").read_bytes())["result"]
        if report["split"] != data.Split.TRAIN:
            raise ValueError("Допустим только TRAIN")
        config = SeriesConfig.model_validate(report["config"])
        for name in ("plans.jsonl", "layouts.jsonl"):
            if _digest(directory / name) != report["sha256"][name]:
                raise ValueError(f"Нарушена контрольная сумма {name}")
        return config, report["sha256"]
    except (KeyError, TypeError) as err:
        raise ValueError(f"Повреждён манифест {directory}") from err


def exclusions(config: SeriesConfig):
    seen = set()
    digests = []
    for directory in config.exclude:
        _, hashes = _manifest(directory)
        digests.append(hashes["plans.jsonl"])
        with (directory / "plans.jsonl").open("rb") as stream:
            seen.update(_signature(Sample.model_validate_json(line).plan) for line in stream)
    return seen, digests


@dataclass
class _Builder:
    sampler: Sampler
    seen: set[str]
    prepare: Prepare | None
    stats: _Stats = field(default_factory=_Stats)

    def group(self, index: int):
        reason = "повтор корпуса"
        for retry in range(self.sampler.config.attempts):
            options = self.sampler.group(index, retry)
            seed = int(self.sampler.rng.random() * (1 << 53))
            batch = [_sample(seed, option) for option in options]
            walls = _signature(batch[0][0].plan)
            if walls in self.seen:
                self.stats.retries += 1
                continue
            if any(_signature(row.plan) != walls for row, _ in batch):
                raise ValueError("Разные стены в экспериментальной паре")
            try:
                if self.prepare is not None:
                    for _, layout in batch:
                        self.prepare((layout.record(data.Split.TRAIN),))
            except data.UncertifiedCase as exc:
                self.stats.projection_rejections += 1
                reason = str(exc)
                continue
            except MemoryError as exc:
                self.stats.memory_rejections += 1
                reason = str(exc)
                continue
            self.seen.add(walls)
            return batch
        raise ValueError(f"Исчерпаны попытки подбора корпуса {index + 1}: {reason}")

    def write(self, plans: BinaryIO, layouts: BinaryIO):
        excluded = len(self.seen)
        while len(self.stats.recipes) < self.sampler.config.count:
            for row, layout in self.group(len(self.seen) - excluded):
                plans.write(row.model_dump_json().encode() + b"\n")
                layouts.write(layout.model_dump_json().encode() + b"\n")
                self.stats.add(row, layout)
        return self.stats.report() | dict(unique_walls=len(self.seen) - excluded, excluded=excluded)


def _digest(path: Path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def export_series(config: SeriesConfig, seed: int, output: Path, *, prepare: Prepare | None = None):
    if output.exists():
        raise FileExistsError(f"Каталог уже существует: {output}")
    if config.verify_training != (prepare is not None):
        raise ValueError("Передайте prepare при verify_training и только тогда")
    sampler = Sampler(config, seed)
    seen, digests = exclusions(config)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp)
        plans, layouts = stage / "plans.jsonl", stage / "layouts.jsonl"
        with plans.open("wb") as left, layouts.open("wb") as right:
            result = _Builder(sampler, seen, prepare).write(left, right)
        result.update(
            config=config.model_dump(mode="json"),
            seed=seed,
            excluded_sha256=digests,
            split=data.Split.TRAIN,
            sha256={path.name: _digest(path) for path in (plans, layouts)},
        )
        if sampler.reference:
            result["reference"] = dict(count=len(sampler.reference), sha256=DIGEST)
        (stage / "report.json").write_text(
            json.dumps(dict(command="dataset", result=result), indent=2)
        )
        stage.rename(output)
    return result


def training_records(directory: Path, *, style: int | None = None) -> tuple[data.Record, ...]:
    """Одна ветвь парного опыта за вызов: одинаковые стены запрещены внутри TRAIN."""
    config, digests = _manifest(directory)
    if config.mode is Mode.EXPERIMENTAL:
        if not config.styles or style not in config.styles:
            raise ValueError("Укажите стиль одной ветви опыта")
    elif style is not None:
        raise ValueError("Выбор ветви доступен в experimental")
    path = directory / "layouts.jsonl"
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != digests[path.name]:
        raise ValueError("Нарушена контрольная сумма раскладок")
    layouts = tuple(Layout.model_validate_json(line) for line in raw.splitlines())
    if len(layouts) != config.count:
        raise ValueError("Неполный набор")
    records = tuple(
        item.record(data.Split.TRAIN)
        for item in layouts
        if style is None or item.spec.style_profile_id == style
    )
    read_layouts(records, training_only=True)
    return records
