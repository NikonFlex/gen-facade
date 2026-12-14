"""ReST-EM (gf#269, Singh et al. 2023, arXiv:2312.06585): отбор лучших ответов модели шага 4.

Круг: модель отвечает на дома `Split.TRAIN` в обоих режимах (`blind`, `with_openings`), брак
после привязки отсеивает валидатор, из годных остаются самые правдоподобные — по оценке дома
`realism.house_scores` против эталона `Split.TRAIN`; верхняя доля ответов каждого дома —
`keep_share` от `samples_per_house`. Отобранные ответы сохраняются папкой источника, откуда их
читает `train/corpus.py`.

    houses(source, split, cfg)                     дома источника и части; не TRAIN — отказ
    reference(ref_source, cfg, without=None)       стены эталона, кроме дома without
    run(source, cfg, out, *, sampler, keep_share,
        samples_per_house, ref_source=None)        круг отбора и запись в out/<source>

Сэмплер — функция `(лист, режим, сколько) -> Answer | TokenError`; круг получает её снаружи,
поэтому проверяется без GPU и чекпойнта. Сэмплеру идёт уже `tokens.given_sides` дома: в глухом
режиме окна плана заделаны, и валидатор не ищет их на фасаде.

Эталон и кандидаты — строго `Split.TRAIN`: `Split.TEST` не попадает ни туда, ни туда (иначе
отбор по тем же домам, на которых меряют, завышает метрику, gf#213). Эталонный дом с тем же
именем, что кандидат, исключается: иначе его стены находят в эталоне сами себя.

Запись безопасна: `--out` не заходит в каталоги чтения (в том числе ссылкой), а очищается только
то, что записал прошлый круг (`rest_em.sample_modes` в описи источника).
"""

import json
import math
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import NamedTuple

import numpy

from genfacade import validate
from genfacade.config import Config
from genfacade.datasets import store
from genfacade.metrics import blind_density, realism
from genfacade.schema import FacadeSheet, HouseScore, Mode, Sample, Source, Split
from genfacade.snap import snap
from genfacade.train import tokens
from genfacade.train.tokens import Answer, TokenError

# Что отдаёт сэмплер: годный ответ или срыв последовательности; пачка со срывом не валит круг.
Sampler = Callable[[FacadeSheet, Mode, int], Sequence[Answer | TokenError]]
# Служебное поле описи источника: что записано кругом ReST-EM (режим каждого ответа).
LABEL = "rest_em"


class Round(NamedTuple):
    """Статистика круга: сколько кандидатов, сколько прошло валидатор и сколько отобрано."""

    total_candidates: int
    valid: int
    selected: int
    good_share: float


class Candidate(NamedTuple):
    """Годный ответ дома с оценкой правдоподобия — из таких круг и берёт верхнюю долю."""

    home: Sample
    mode: Mode
    sheet: FacadeSheet
    score: float


def houses(source: Source, split: Split, cfg: Config) -> dict[str, Sample]:
    """Дома источника заданной части: смешанное хранилище фильтруется, TEST и пустой TRAIN —
    отказ."""
    if split is not Split.TRAIN:
        raise ValueError(f"{split} не участвует ни в отборе, ни в эталоне: отбор по домам "
                         "мерки завышает метрику (gf#213)")
    root = cfg.data.paths.samples_dir
    found = {name: store.read(root, source, name) for name in store.ids(root, source)}
    if not found:
        raise ValueError(f"в {root / source} нет домов источника {source}")
    part = {name: sample for name, sample in found.items() if sample.split is split}
    if not part:
        raise ValueError(f"в {root / source} нет домов части {split}")
    return part


def reference(ref_source: Source, cfg: Config, without: str | None = None) -> numpy.ndarray:
    """Признаки стен эталона (только TRAIN), кроме дома without; пусто — если эталона нет."""
    return _aside(_walls_by_house(ref_source, cfg), without)


def run(source: Source, cfg: Config, out: Path, *, sampler: Sampler, keep_share: float,
        samples_per_house: int, ref_source: Source | None = None) -> Round:
    """Круг отбора: сэмплы на каждый (дом, режим), валидатор, отбор верхней доли, запись в out."""
    _checked_arguments(keep_share, samples_per_house)
    ref_source = ref_source or cfg.models.layout.reference.source
    _check_out(out, cfg.data.paths.samples_dir, source, ref_source)
    homes = houses(source, Split.TRAIN, cfg)
    refs = _walls_by_house(ref_source, cfg)
    total, valid, candidates = 0, 0, []
    for name, home in homes.items():
        ref = _aside(refs, name)
        if not len(ref):
            raise ValueError(f"эталон {ref_source} без дома {name} пуст — ранжировать не с чем")
        for mode in Mode:
            answers = list(sampler(tokens.given_sides(home.sheet, mode), mode,
                                   samples_per_house))
            total += len(answers)
            for sheet in _accepted(answers, cfg):
                valid += 1
                if (score := _score(sheet, ref, cfg, mode)) is not None:
                    candidates.append(Candidate(home, mode, sheet, score))
    picked = _top(candidates, samples_per_house, keep_share)
    _save(out, source, picked)
    return Round(total, valid, len(picked), valid / total if total else 0.0)


def _accepted(answers: Sequence[Answer | TokenError], cfg: Config) -> Iterator[FacadeSheet]:
    """Ранжировать и сохранять тот же лист, который прошёл проверку после шага 5."""
    for answer in answers:
        if isinstance(answer, TokenError):
            continue
        sheet = snap(answer.sheet, cfg.checks)
        if not validate.errors(validate.validate(sheet, cfg.checks)):
            yield sheet


def _checked_arguments(keep_share: float, samples_per_house: int) -> None:
    if not 0.0 < keep_share <= 1.0:
        raise ValueError(f"keep_share {keep_share} вне (0, 1]")
    if samples_per_house < 1:
        raise ValueError(f"samples_per_house {samples_per_house} меньше одного")


def _walls_by_house(source: Source, cfg: Config) -> dict[str, numpy.ndarray]:
    """Признаки стен каждого дома эталона: дома читаются раз на круг, а не на каждого кандидата."""
    return {name: realism.walls([sample.sheet], cfg.metrics.realism)
            for name, sample in houses(source, Split.TRAIN, cfg).items()}


def _aside(walls: dict[str, numpy.ndarray], without: str | None) -> numpy.ndarray:
    rest = [w for name, w in walls.items() if len(w) and name != without]
    if not rest:
        return numpy.zeros((0, 0))
    return numpy.vstack(rest)


def _score(sheet: FacadeSheet, ref: numpy.ndarray, cfg: Config, mode: Mode) -> float | None:
    """Оценка дома по `metrics.realism.house_score`; оценка не посчиталась — кандидат без ранга."""
    metrics = cfg.metrics.realism
    found: dict[HouseScore, float | None] = realism.house_scores(
        realism.walls([sheet], metrics), ref, metrics)
    base = found[metrics.house_score]
    layout = cfg.models.layout
    if mode is Mode.BLIND and layout.blind_density_weight:
        bonus = blind_density.house_density_score(sheet, layout.blind_target_windows_per_wall)
        return (base or 0.0) + layout.blind_density_weight * bonus
    return base


def _top(candidates: list[Candidate], samples_per_house: int,
         keep_share: float) -> list[Candidate]:
    """Верхние ответы каждого дома: доля `keep_share` от `samples_per_house`, хотя бы один.
    Общая квота на дом. Сначала победители обоих режимов, затем вторые места и так далее.
    Ничьи разрешаются порядком сэмплера — он у круга один, поэтому повторный прогон даёт тот же
    набор (gf#269)."""
    keep = max(1, math.ceil(samples_per_house * keep_share))
    groups: dict[str, list[Candidate]] = {}
    for candidate in candidates:
        groups.setdefault(candidate.home.id, []).append(candidate)
    picked: list[Candidate] = []
    for name in sorted(groups):
        # Бонус плотности неположителен и есть лишь у BLIND. Сравнение сырых оценок
        # двух режимов вытеснило бы именно те примеры, на которых нужно дообучаться.
        ranked = sorted(groups[name], key=lambda c: -c.score)
        ranks: dict[Mode, int] = dict.fromkeys(Mode, 0)
        order = []
        for item in ranked:
            order.append((ranks[item.mode], item))
            ranks[item.mode] += 1
        picked += [item for _, item in sorted(order, key=lambda pair: pair[0])[:keep]]
    return picked


# ——— запись ———

def _check_out(out: Path, samples_dir: Path, source: Source, ref_source: Source) -> None:
    """Отказ до правки файлов: out не каталог чтения (в том числе ссылкой) и не чужой каталог."""
    root = samples_dir.resolve()
    protected = {root, (root / source).resolve(), (root / ref_source).resolve()}
    for path in (out.resolve(), (out / source).resolve()):
        if path in protected:
            raise ValueError(f"выход {out} совпадает с каталогом чтения {path}: "
                             "отобранное пишется в отдельную папку, вход не трогается")
    if out.is_dir():
        foreign = [p.name for p in out.iterdir() if p.is_file() and not p.name.startswith("_")]
        if foreign:
            raise ValueError(f"в {out} посторонние файлы {sorted(foreign)}: выход — отдельная "
                             "папка, чужие файлы круг не трогает")
    target = out / source
    if target.is_dir():
        previous = sample_modes(out, source)
        served = sorted(p.name for p in target.iterdir()
                        if p.is_file() and not p.name.startswith("_")
                        and p.stem not in previous)
        if served:
            raise ValueError(f"в {target} файлы без метки rest_em {served}: "
                             "очищать чужие ответы круг не станет")


def sample_modes(root: Path, source: Source) -> dict[str, Mode]:
    """Режим каждого ответа прошлого круга из описи источника (`rest_em.sample_modes`, gf#269):
    такой ответ корпус пишет одним режимом, а не обоими. Описи нет — пусто; поле не словарь —
    отказ, а не молчаливая потеря данных."""
    path = root / source / store.MANIFEST
    if not path.is_file():
        return {}
    found = json.loads(path.read_text()).get(LABEL, {}).get("sample_modes", {})
    if not isinstance(found, dict):
        raise ValueError(f"в {path} поле {LABEL}.sample_modes — не словарь")
    return {str(name): Mode(mode) for name, mode in found.items()}


def _clean(root: Path, previous: dict[str, Mode]) -> None:
    """Убрать ровно ответы прошлого круга: всё прочее в папке (`_manifest.json`, корпус) —
    не наше."""
    for name in previous:
        for path in (root / f"{name}.json", root / f"{name}.part"):
            path.unlink(missing_ok=True)


def _save(out: Path, source: Source, picked: list[Candidate]) -> None:
    """Сохранить отобранные дома отдельными примерами и записать опись с их режимами."""
    root = out / source
    root.mkdir(parents=True, exist_ok=True)
    _clean(root, sample_modes(out, source))
    modes: dict[str, str] = {}
    ranked: dict[tuple[str, Mode], int] = {}
    for candidate in picked:
        key = (candidate.home.id, candidate.mode)
        rank = ranked.get(key, 0)
        ranked[key] = rank + 1
        name = f"{candidate.home.id}__{candidate.mode.value}__{rank}"
        store.write(candidate.home.model_copy(update={"id": name, "sheet": candidate.sheet}), out)
        modes[name] = candidate.mode.value
    store.write_manifest(out, source, extra={LABEL: {"sample_modes": modes}})
