"""Этап 4 (gf#718): panel → Response или Skip → analyze_panel, бутстрэп домов.
Пилотный опыт (gf#389): слепой набор листов, попарные 2AFC-голоса и сведение
человеческого рейтинга с автоматическими метриками.

Папка опыта:

    <опыт>/sheets/<непрозрачный>.svg   листы без названий строк — их и видит оценщик
    <опыт>/manifest.json               тайна сервера: какой лист чей, пары, контроль и повторы
    <опыт>/votes/<оценщик>.jsonl       голоса, по строке на пару
    <опыт>/report.json                 разбор: качество оценщиков, рейтинг, согласие
    <опыт>/summary.md                  те же числа таблицами для docs/metrics-results.md и ВКР

Слепота держится на том, что страница получает только непрозрачные имена листов: названия
строк (модель, GenPlan, random, reference) есть только в manifest.json на сервере.

Рейтинг — Bradley–Terry с ничьими, модель Davidson: сила метода π_i и параметр ничьих ν,

    P(i лучше j) = π_i / (π_i + π_j + ν√(π_iπ_j)),
    P(ничья)     = ν√(π_iπ_j) / (π_i + π_j + ν√(π_iπ_j)).

Оценка — максимальное правдоподобие итерациями Ньютона на чистом numpy; доверительные
интервалы — бутстрэп голосов. Межэкспертная согласованность — Krippendorff’s α для номинальных
ответов (своя реализация: зависимости scipy в проекте нет). Согласие с автоматическими метриками —
ранговая корреляция Спирмена (p — перестановочный тест) и ROC-AUC метрики против решения
большинства «годен / брак». У метрик «меньше — лучше» знак переворачивается: положительная
корреляция всегда означает «метрика согласна с человеком».
"""

import hashlib
import itertools
import json
import math
import re
from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, replace
from enum import StrEnum
from pathlib import Path

import numpy
from pydantic import BaseModel, StrictBool, TypeAdapter

from genfacade.config import Config
from genfacade.metrics import calibrate, panel_stats, realtest
from genfacade.metrics.panel_stats import GROUPS, HOUSES, ITERATIONS, METHODS, SEED
from genfacade.render.svg import sheet_svg
from genfacade.schema import CalibrationRow, FacadeSheet, Mode

MANIFEST = "manifest.json"
SHEETS = "sheets"
VOTES = "votes"
REPORT = "report.json"
SUMMARY = "summary.md"
VOTE_LOCK = "votes.lock"
TABLE_FOLDERS = frozenset({"rows", "half", "slices"})  # подпапки realtest, это не строки
SHEET_NAME = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}\.svg$")
RATER_NAME = re.compile(r"^[\w][\w .-]{0,63}$")
#: Метрики, у которых меньше — лучше (metrics/table.py): согласие с человеком считается с минусом.
LOWER_BETTER = frozenset({"fid", "kid", "c2st", "structure"})
#: Колонки metrics.json, которые сравниваются с рейтингом людей.
METRICS = ("fid", "kid", "c2st", "density", "coverage", "rules", "structure", "plan")
FIT_ITERATIONS = 100
FIT_TOLERANCE = 1e-9
MAX_STEP = 5.0         # шаг Ньютона за итерацию: без предела разделение уводит силу в -∞
RIDGE = 1e-2           # слабая регуляризация: при полном разделении MLE уходит в бесконечность
TIE_START = 0.5
EXACT_PERMUTATIONS = 7   # до стольких методов p-value Спирмена — точный перебор перестановок
SHUFFLES = 5000          # больше — перемешивание с фиксированным seed
MIN_POINTS = 3           # меньше методов — корреляция не считается
DIGITS = 3


class StudyError(Exception):
    """Опыт не собран или не читается: текст — что именно не так."""


class PairKind(StrEnum):
    """Вид пары в наборе: обычная, контроль внимания и повтор для самосогласованности."""

    BASE = "base"
    ATTENTION = "attention"
    REPEAT = "repeat"


class Choice(StrEnum):
    """Ответ оценщика на пару."""

    LEFT = "left"
    RIGHT = "right"
    TIE = "tie"


class StudyOptions(BaseModel):
    """Что построить: дома и пары на оценщика, контроль, повторы, seed и режим realtest."""

    houses: int
    pairs_per_rater: int
    attention_pairs: int
    repeat_pairs: int
    seed: int = 0
    mode: Mode = Mode.WITH_OPENINGS


class Vote(BaseModel):
    """Голос оценщика: выбор на паре и необязательные отметки «годен» у каждого листа."""

    rater: str
    pair_id: str
    choice: Choice
    left_good: bool | None = None
    right_good: bool | None = None


def options(cfg: Config) -> StudyOptions:
    """Параметры опыта из config/metrics.toml, раздел [human_study]."""
    settings = cfg.metrics.human_study
    return StudyOptions(houses=settings.houses, pairs_per_rater=settings.pairs_per_rater,
                        attention_pairs=settings.attention_pairs,
                        repeat_pairs=settings.repeat_pairs, seed=settings.seed,
                        mode=Mode.WITH_OPENINGS)


def rows(root: Path, mode: Mode) -> dict[str, Path]:
    """Строки realtest режима: имя строки → папка с листами <дом>.json."""
    folder = root / mode
    if not folder.is_dir():
        raise StudyError(f"нет папки режима {mode}: {folder}")
    found = {path.name: path for path in sorted(folder.iterdir())
             if path.is_dir() and path.name not in TABLE_FOLDERS and any(path.glob("*.json"))}
    if calibrate.REFERENCE not in found:
        raise StudyError(f"в {folder} нет папки {calibrate.REFERENCE} с настоящими домами")
    return found


def houses(methods: dict[str, Path], count: int) -> list[str]:
    """Дома набора — первые count настоящих домов (0 — все)."""
    names = sorted(path.stem for path in methods[calibrate.REFERENCE].glob("*.json"))
    if not names:
        raise StudyError(f"в {methods[calibrate.REFERENCE]} нет листов")
    return names if count == 0 else names[:count]


def _sheet(folder: Path, house: str) -> FacadeSheet | None:
    """Лист дома строки; отказ модели и неразобранный ответ листом не считаются."""
    path = folder / f"{house}.json"
    if not path.is_file():
        return None
    data = json.loads(path.read_text())
    if realtest.REFUSED in data:
        return None
    try:
        return FacadeSheet.model_validate(data)
    except ValueError as error:
        raise StudyError(f"лист {path} не читается: {error}") from error


def _opaque(seed: int, house: str, method: str) -> str:
    """Непрозрачное имя листа: по нему нельзя угадать ни дом, ни строку."""
    digest = hashlib.sha256(f"{seed}:{house}:{method}".encode()).hexdigest()
    return f"s{digest[:16]}.svg"


def _catalog(methods: dict[str, Path], names: list[str], out: Path, cfg: Config,
             seed: int) -> dict[tuple[str, str], str]:
    """Нарисовать листы в sheets/ под непрозрачными именами: (дом, строка) → имя файла."""
    folder = out / SHEETS
    folder.mkdir(parents=True, exist_ok=True)
    found = {}
    for method, path in methods.items():
        for house in names:
            sheet = _sheet(path, house)
            if sheet is None:
                continue
            name = _opaque(seed, house, method)
            (folder / name).write_text(sheet_svg(sheet, cfg))
            found[house, method] = name
    if len({method for _, method in found}) < 2:
        raise StudyError("в наборе меньше двух строк с листами: сравнивать нечего")
    return found


def _pair(methods: dict[str, Path], first: str, second: str) -> tuple[str, str]:
    """Пара строк в порядке списка методов: так контроль и базовые пары совпадают."""
    order = list(methods)
    return (first, second) if order.index(first) < order.index(second) else (second, first)


def _attention(names: list[str], methods: dict[str, Path],
               sheets: dict[tuple[str, str], str], limit: int,
               rng: numpy.random.Generator) -> list[tuple[str, tuple[str, str]]]:
    """Контрольные пары reference против random: по дому, где есть оба листа."""
    if CalibrationRow.RANDOM not in methods:
        return []
    pair = _pair(methods, calibrate.REFERENCE, CalibrationRow.RANDOM)
    candidates = [(house, pair) for house in names if (house, pair[0]) in sheets
                  and (house, pair[1]) in sheets]
    if not candidates:
        return []
    order = rng.permutation(len(candidates))[:limit]
    return [candidates[i] for i in sorted(order)]


def _balanced(candidates: list[tuple[str, tuple[str, str]]], count: int,
              rng: numpy.random.Generator) -> list[tuple[str, tuple[str, str]]]:
    """До count пар, поровну по домам: по кругу из перемешанных групп дома."""
    groups: dict[str, list[tuple[str, str]]] = {}
    for house, pair in candidates:
        groups.setdefault(house, []).append(pair)
    for house, pairs in groups.items():
        groups[house] = [pairs[i] for i in rng.permutation(len(pairs))]
    order = list(groups)
    picked = []
    while len(picked) < count and any(groups[house] for house in order):
        for house in order:
            if groups[house] and len(picked) < count:
                picked.append((house, groups[house].pop(0)))
    return picked


def _base(names: list[str], methods: dict[str, Path], sheets: dict[tuple[str, str], str],
          skip: set[tuple[str, tuple[str, str]]], count: int,
          rng: numpy.random.Generator) -> list[tuple[str, tuple[str, str]]]:
    """Пары разных строк одного дома, кроме контроля внимания."""
    candidates = [(house, pair) for house in names
                  for pair in itertools.combinations(
                      [m for m in methods if (house, m) in sheets], 2)
                  if (house, pair) not in skip]
    return _balanced(candidates, count, rng)


def _orient(pairs: list[dict], rng: numpy.random.Generator) -> None:
    """Слепой порядок пар: ровно половина пар показана в обратном порядке (position bias)."""
    flips = [True] * (len(pairs) // 2) + [False] * (len(pairs) - len(pairs) // 2)
    for pair, flip in zip(pairs, (flips[i] for i in rng.permutation(len(pairs))), strict=True):
        pair["flipped"] = bool(flip)


def _show(house: str, pair: tuple[str, str], sheets: dict[tuple[str, str], str],
          flipped: bool, kind: PairKind) -> dict:
    """Пара для манифеста; flipped — строки поменяны местами."""
    first, second = pair if not flipped else pair[::-1]
    return {"house": house, "left": sheets[house, first], "right": sheets[house, second],
            "kind": kind, "flipped": flipped}


def _make_attention(found: list[tuple[str, tuple[str, str]]],
                    sheets: dict[tuple[str, str], str],
                    rng: numpy.random.Generator) -> list[dict]:
    """Контроль внимания: reference против random, ожидаемый ответ — где настоящий дом."""
    controls = [_show(house, pair, sheets, False, PairKind.ATTENTION) for house, pair in found]
    _orient(controls, rng)
    for control in controls:
        reference = sheets[control["house"], calibrate.REFERENCE]
        control["expect"] = Choice.LEFT if control["left"] == reference else Choice.RIGHT
    return controls


def _make_pairs(names: list[str], methods: dict[str, Path],
                sheets: dict[tuple[str, str], str], settings: StudyOptions,
                rng: numpy.random.Generator) -> list[dict]:
    """Базовые пары, контроль внимания и повторы; порядок пар — из seed."""
    heard = _attention(names, methods, sheets, settings.attention_pairs, rng)
    repeats = min(settings.repeat_pairs, max(0, settings.pairs_per_rater - len(heard) - 1))
    base = _base(names, methods, sheets, set(heard),
                 max(1, settings.pairs_per_rater - len(heard) - repeats), rng)
    base_pairs: list[dict] = [_show(house, pair, sheets, False, PairKind.BASE)
                              for house, pair in base]
    _orient(base_pairs, rng)
    controls: list[dict] = _make_attention(heard, sheets, rng)
    repeats = min(repeats, len(base_pairs))
    picks = [base_pairs[i] for i in rng.permutation(len(base_pairs))[:repeats]]
    repeated: list[dict] = [{"house": pair["house"], "left": pair["right"],
                             "right": pair["left"], "kind": PairKind.REPEAT,
                             "flipped": True, "source": pair} for pair in picks]
    result: list[dict] = [*base_pairs, *controls, *repeated]
    for number, pair in enumerate(result, 1):
        pair["id"] = f"p{number:03d}"
    for pair in repeated:
        pair["repeat_of"] = pair.pop("source")["id"]
    return [result[i] for i in rng.permutation(len(result))]


def build_study(realtest: Path | dict[str, Path], out: Path, cfg: Config,
                settings: StudyOptions) -> Path:
    """Слепой набор листов и пары 2AFC в out; манифест с тайной — только на сервере.

    realtest — папка `genfacade realtest` или готовый словарь «имя строки → папка листов».
    """
    if isinstance(realtest, dict):
        methods = {name: Path(folder) for name, folder in realtest.items()}
    else:
        methods = rows(realtest, settings.mode)
    if calibrate.REFERENCE not in methods:
        raise StudyError("в наборе нет строки reference с настоящими домами")
    names = houses(methods, settings.houses)
    rng = numpy.random.default_rng(settings.seed)
    sheets = _catalog(methods, names, out, cfg, settings.seed)
    pairs = _make_pairs(names, methods, sheets, settings, rng)
    manifest = {
        "mode": settings.mode, "seed": settings.seed, "houses": names,
        "methods": list(methods),
        "sheets": {name: {"house": house, "method": method}
                   for (house, method), name in sheets.items()},
        "pairs": pairs,
    }
    (out / VOTES).mkdir(parents=True, exist_ok=True)
    (out / MANIFEST).write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    return out


def load_manifest(study: Path) -> dict:
    """Манифест опыта; его нет — опыт не собран."""
    path = study / MANIFEST
    if not path.is_file():
        raise StudyError(f"опыт не собран: нет {path}")
    try:
        return json.loads(path.read_text())
    except ValueError as error:
        raise StudyError(f"манифест {path} не читается: {error}") from error


def rater_file(rater: str) -> str:
    """Имя файла голосов оценщика: без пути и служебных символов."""
    if not RATER_NAME.match(rater) or ".." in rater or not rater.strip():
        raise StudyError(f"имя оценщика не годится: {rater!r}")
    return rater.strip().replace(" ", "_")


def votes_path(study: Path, rater: str) -> Path:
    return study / VOTES / f"{rater_file(rater)}.jsonl"


def read_votes(study: Path, rater: str) -> list[Vote]:
    """Голоса одного оценщика; повреждённая строка — отказ, а не тихо потерянный голос."""
    path = votes_path(study, rater)
    if not path.is_file():
        return []
    found = []
    for number, line in enumerate(path.read_text().splitlines(), 1):
        if line.strip():
            try:
                found.append(Vote.model_validate(json.loads(line)))
            except ValueError as error:
                raise StudyError(f"{path}:{number}: голос не читается: {error}") from error
    return found


def sheet_path(study: Path, name: str) -> Path:
    """Файл листа по непрозрачному имени; чужое имя и выход из папки — отказ."""
    if not SHEET_NAME.match(name) or Path(name).name != name:
        raise StudyError(f"лист не найден: {name!r}")
    path = study / SHEETS / name
    if not path.is_file():
        raise StudyError(f"лист не найден: {name}")
    return path


def read_all_votes(study: Path) -> list[Vote]:
    """Все голоса папки: файл оценщика — <безопасное имя>.jsonl."""
    folder = study / VOTES
    if not folder.is_dir():
        return []
    found = []
    for path in sorted(folder.glob("*.jsonl")):
        found.extend(read_votes(study, path.stem))
    return found


def _answers(votes: list[Vote]) -> dict[str, dict[str, Vote]]:
    """Оценщик → (пара → последний голос); повторная запись пары ответом не считается."""
    result: dict[str, dict[str, Vote]] = {}
    for vote in votes:
        result.setdefault(vote.rater, {}).setdefault(vote.pair_id, vote)
    return result


def _consistent(original: Choice, repeated: Choice) -> bool:
    """Повтор показан в обратном порядке: левый в первом — правый во втором."""
    if original is Choice.TIE:
        return repeated is Choice.TIE
    return repeated is (Choice.RIGHT if original is Choice.LEFT else Choice.LEFT)


def _quality(manifest: dict, answers: dict[str, dict[str, Vote]], minimum: float
             ) -> dict[str, dict]:
    """Контроль внимания и самосогласованность каждого оценщика; ниже порога — не принят."""
    pairs = {pair["id"]: pair for pair in manifest["pairs"]}
    controls = [pair for pair in pairs.values() if pair["kind"] == PairKind.ATTENTION]
    repeats = [pair for pair in pairs.values() if pair["kind"] == PairKind.REPEAT]
    result = {}
    for rater, votes in answers.items():
        passed = [votes[p["id"]].choice is Choice(p["expect"])
                  for p in controls if p["id"] in votes]
        agreed = [_consistent(votes[p["repeat_of"]].choice, votes[p["id"]].choice)
                  for p in repeats if p["id"] in votes and p["repeat_of"] in votes]
        attention = sum(passed) / len(passed) if passed else None
        result[rater] = {
            "attention_pass_rate": attention,
            "repeat_agreement": sum(agreed) / len(agreed) if agreed else None,
            "votes": len(votes),
            "accepted": attention is None or attention >= minimum,
        }
    return result


def _base_records(manifest: dict, answers: dict[str, dict[str, Vote]], accepted: list[str]
                  ) -> list[tuple[int, int, Choice]]:
    """Голоса на обычных парах: (номер левой строки, правой, выбор) — для Bradley–Terry."""
    index = {method: number for number, method in enumerate(manifest["methods"])}
    sheets = manifest["sheets"]
    records = []
    for pair in manifest["pairs"]:
        if pair["kind"] != PairKind.BASE:
            continue
        left = index[sheets[pair["left"]]["method"]]
        right = index[sheets[pair["right"]]["method"]]
        for rater in accepted:
            vote = answers[rater].get(pair["id"])
            if vote is not None:
                records.append((left, right, vote.choice))
    return records


def _tally(records: list[tuple[int, int, Choice]], number: int
           ) -> tuple[numpy.ndarray, numpy.ndarray]:
    wins = numpy.zeros((number, number))
    ties = numpy.zeros((number, number))
    for left, right, choice in records:
        if choice is Choice.LEFT:
            wins[left, right] += 1
        elif choice is Choice.RIGHT:
            wins[right, left] += 1
        else:
            ties[min(left, right), max(left, right)] += 1
    return wins, ties


def _logd(first: float, second: float, tie: float | None) -> float:
    """log(π_i + π_j + ν√(π_iπ_j)) без переполнения."""
    plain = numpy.logaddexp(first, second)
    return float(plain if tie is None else numpy.logaddexp(plain, tie + 0.5 * (first + second)))


def _counted(wins: numpy.ndarray, ties: numpy.ndarray
             ) -> Iterator[tuple[int, int, float, float, float]]:
    """Пары с голосами: (i, j, побед i, побед j, ничьих); пустые пары пропускаются."""
    for i, j in itertools.combinations(range(wins.shape[0]), 2):
        if wins[i, j] + wins[j, i] + ties[i, j] > 0:
            yield i, j, wins[i, j], wins[j, i], ties[i, j]


def _nll(x: numpy.ndarray, tie: float | None, wins: numpy.ndarray,
         ties: numpy.ndarray) -> float:
    total = 0.0
    for i, j, wins_ij, wins_ji, drawn in _counted(wins, ties):
        count = wins_ij + wins_ji + drawn
        total += count * _logd(x[i], x[j], tie)
        total -= wins_ij * x[i] + wins_ji * x[j]
        if tie is not None:
            total -= drawn * (tie + 0.5 * (x[i] + x[j]))
    return total + 0.5 * RIDGE * float(numpy.dot(x, x))


def _derivatives(x: numpy.ndarray, tie: float | None, wins: numpy.ndarray,
                 ties: numpy.ndarray) -> tuple[numpy.ndarray, numpy.ndarray]:
    """Градиент и гессиан отрицательного лог-правдоподобия Davidson."""
    number = len(x)
    size = number + (tie is not None)
    gradient = numpy.zeros(size)
    hessian = numpy.zeros((size, size))
    for i, j, wins_ij, wins_ji, drawn in _counted(wins, ties):
        count = wins_ij + wins_ji + drawn
        u, v = math.exp(x[i]), math.exp(x[j])
        c = 0.0 if tie is None else math.exp(tie) * math.sqrt(u * v)
        denominator = u + v + c
        left, right = (u + 0.5 * c) / denominator, (v + 0.5 * c) / denominator
        for at, energy, side, own in ((i, u, left, wins_ij), (j, v, right, wins_ji)):
            gradient[at] += count * side - own - 0.5 * drawn
            hessian[at, at] += count * ((energy + 0.25 * c) / denominator - side * side)
        hessian[i, j] += count * (0.25 * c / denominator - left * right)
        hessian[j, i] = hessian[i, j]
        if tie is not None:
            share = c / denominator
            gradient[number] += count * share - drawn
            hessian[number, number] += count * (share - share * share)
            for at, side in ((i, left), (j, right)):
                hessian[at, number] += count * (0.5 * c / denominator - side * share)
                hessian[number, at] = hessian[at, number]
    gradient[:number] += RIDGE * x
    hessian[numpy.arange(number), numpy.arange(number)] += RIDGE
    return gradient, hessian


def _step(x: numpy.ndarray, tie: float | None, step: numpy.ndarray,
          wins: numpy.ndarray, ties: numpy.ndarray) -> tuple[numpy.ndarray, float | None]:
    """Шаг Ньютона с дроблением, пока не убывает NLL; силы нормируются позже."""
    current = _nll(x, tie, wins, ties)
    scale = 1.0
    while scale > 1e-4:
        moved = x + scale * step[:len(x)]
        shifted = None if tie is None else tie + scale * step[len(x)]
        if _nll(moved, shifted, wins, ties) <= current:
            break
        scale /= 2
    return (x + scale * step[:len(x)],
            None if tie is None else tie + scale * step[len(x)])


def _newton_step(x: numpy.ndarray, tie: float | None, wins: numpy.ndarray,
                 ties: numpy.ndarray) -> tuple[numpy.ndarray, float | None, bool]:
    """Один шаг Ньютона по свободным силам; True — шаг уже меньше допуска."""
    gradient, hessian = _derivatives(x, tie, wins, ties)
    number = len(x)
    drawn = tie is not None
    picked = [*range(number - 1), *([number] if drawn else [])]
    reduced = numpy.ix_(picked, picked)
    try:
        step = numpy.linalg.solve(hessian[reduced], -gradient[picked])
    except numpy.linalg.LinAlgError:
        step = numpy.linalg.lstsq(hessian[reduced], -gradient[picked], rcond=None)[0]
    if step.shape != (len(picked),) or not numpy.isfinite(step).all():
        return x, tie, True
    peak = numpy.max(numpy.abs(step))
    if peak > MAX_STEP:
        step *= MAX_STEP / peak
    full = numpy.zeros(number + drawn)
    full[picked] = step
    x, tie = _step(x, tie, full, wins, ties)
    x[-1] = 0.0
    return x, tie, bool(numpy.max(numpy.abs(step)) < FIT_TOLERANCE)


def _fit(records: list[tuple[int, int, Choice]], number: int
         ) -> tuple[numpy.ndarray, float | None]:
    """MLE Davidson: силы строк и параметр ничьих; последняя строка — точка отсчёта.

    Общая сила и её множитель неразличимы, поэтому сила последней строки закреплена на 1, а
    остальные ищутся от неё; слабая регуляризация не даёт уйти в бесконечность при полном
    разделении (одна строка выигрывает всё), и тогда MLE не существует.
    """
    wins, ties = _tally(records, number)
    drawn = bool(ties.sum() > 0)
    x = numpy.zeros(number)
    tie = math.log(TIE_START) if drawn else None
    for _ in range(FIT_ITERATIONS):
        x, tie, done = _newton_step(x, tie, wins, ties)
        if done:
            break
    return numpy.exp(x - x.mean()), None if tie is None else math.exp(tie)


def _bootstrap(records: list[tuple[int, int, Choice]], number: int, iterations: int,
               rng: numpy.random.Generator) -> tuple[numpy.ndarray, numpy.ndarray] | None:
    """95 % интервалы сил: голоса пересэмплируются, набор без строки пропускается."""
    if iterations <= 0 or not records:
        return None
    found = []
    for _ in range(iterations):
        picked = [records[i] for i in rng.integers(0, len(records), len(records))]
        if len({left for left, _, _ in picked} | {right for _, right, _ in picked}) < number:
            continue
        found.append(_fit(picked, number)[0])
    if len(found) < 2:
        return None
    values = numpy.array(found)
    return numpy.percentile(values, 2.5, axis=0), numpy.percentile(values, 97.5, axis=0)


def _ratings(methods: list[str], records: list[tuple[int, int, Choice]], iterations: int,
             rng: numpy.random.Generator) -> dict[str, dict]:
    """Рейтинг методов: сила Bradley–Terry, место и 95 % доверительный интервал."""
    if not records:
        return {}
    strengths, _ = _fit(records, len(methods))
    interval = _bootstrap(records, len(methods), iterations, rng)
    ranks = numpy.argsort(-strengths)
    result = {}
    for rank, number in enumerate(ranks, 1):
        method = methods[int(number)]
        result[method] = {
            "strength": float(strengths[number]),
            "rank": rank,
            "ci_low": None if interval is None else float(interval[0][number]),
            "ci_high": None if interval is None else float(interval[1][number]),
        }
    return result


def _ranks(values: numpy.ndarray) -> numpy.ndarray:
    """Средние ранги с учётом равных значений (нужны и Спирмену, и ROC-AUC)."""
    order = numpy.argsort(values, kind="stable")
    ranks = numpy.empty(len(values))
    at = 0
    while at < len(values):
        end = at + 1
        while end < len(values) and values[order[end]] == values[order[at]]:
            end += 1
        ranks[order[at:end]] = (at + end + 1) / 2
        at = end
    return ranks


def _pearson(first: numpy.ndarray, second: numpy.ndarray) -> float:
    if first.std() == 0 or second.std() == 0:
        return float("nan")
    return float(numpy.corrcoef(first, second)[0, 1])


def spearman(first, second) -> tuple[float | None, float | None]:
    """ρ Спирмена и p-value перестановочным тестом: точным (до 7 точек) или 5000 перемешиваний."""
    left = numpy.asarray(first, dtype=float)
    right = numpy.asarray(second, dtype=float)
    if len(left) < MIN_POINTS:
        return None, None
    ranks_left = _ranks(left)
    ranks_right = _ranks(right)
    observed = _pearson(ranks_left, ranks_right)
    if math.isnan(observed):
        return None, None
    tail = abs(observed) - 1e-12
    if len(left) <= EXACT_PERMUTATIONS:
        orders = list(itertools.permutations(range(len(left))))
        x, y = ranks_left - ranks_left.mean(), ranks_right - ranks_right.mean()
        null = y[orders] @ x / (numpy.linalg.norm(x)*numpy.linalg.norm(y))
        return observed, float((abs(null) >= tail).mean())
    rng = numpy.random.default_rng(EXACT_PERMUTATIONS)
    hits = sum(abs(_pearson(ranks_left, _ranks(right[rng.permutation(len(right))]))) >= tail
               for _ in range(SHUFFLES))
    return observed, (hits + 1) / (SHUFFLES + 1)


def roc_auc(scores, labels) -> float | None:
    """ROC-AUC по рангам Манна–Уитни: равные оценки получают средний ранг."""
    values = numpy.asarray(scores, dtype=float)
    mask = numpy.asarray(labels, dtype=bool)
    positive, negative = int(mask.sum()), int((~mask).sum())
    if positive == 0 or negative == 0:
        return None
    ranks = _ranks(values)
    return float((ranks[mask].sum() - positive * (positive + 1) / 2) / (positive * negative))


def krippendorff_alpha(units: dict, *, constant=1.) -> float | None:
    """α Криппендорфа для номинальных ответов: единицы × оценщики, пропуски допустимы."""
    coincidence: dict[tuple[object, object], float] = {}
    for ratings in units.values():
        values = list(ratings.values())
        if len(values) < 2:
            continue
        weight = 1 / (len(values) - 1)
        for i, first in enumerate(values):
            for j, second in enumerate(values):
                if i != j:
                    coincidence[first, second] = coincidence.get((first, second), 0) + weight
    total = sum(coincidence.values())
    if total == 0:
        return None
    observed = sum(count for (first, second), count in coincidence.items() if first != second)
    marginals: dict[object, float] = {}
    for (first, _), count in coincidence.items():
        marginals[first] = marginals.get(first, 0) + count
    expected = sum(marginals[first] * marginals[second]
                   for first in marginals for second in marginals if first != second)
    if expected == 0:
        return constant
    return 1 - observed / total / (expected / (total * (total - 1)))


def _base_answers(manifest: dict, answers: dict[str, dict[str, Vote]], accepted: list[str]
                  ) -> Iterator[tuple[dict, str, Vote]]:
    """Обычные пары и голоса принятых оценщиков: (пара, оценщик, голос)."""
    for pair in manifest["pairs"]:
        if pair["kind"] != PairKind.BASE:
            continue
        for rater in accepted:
            vote = answers[rater].get(pair["id"])
            if vote is not None:
                yield pair, rater, vote


def _choice_units(manifest: dict, answers: dict[str, dict[str, Vote]], accepted: list[str]
                  ) -> dict[str, dict[str, object]]:
    """Единица α — обычная пара, значения — left/right/tie принятых оценщиков."""
    found: dict[str, dict[str, object]] = {}
    for pair, rater, vote in _base_answers(manifest, answers, accepted):
        found.setdefault(pair["id"], {})[rater] = vote.choice.value
    return found


def _good_units(manifest: dict, answers: dict[str, dict[str, Vote]], accepted: list[str]
                ) -> dict[str, dict[str, object]]:
    """Единица α — сторона обычной пары; значение — good/bad, если оценщик её отметил."""
    marked: dict[str, dict[str, object]] = {}
    for pair, who, vote in _base_answers(manifest, answers, accepted):
        for side, mark in (("left", vote.left_good), ("right", vote.right_good)):
            if mark is not None:
                marked.setdefault(f"{pair['id']}:{side}", {})[who] = "good" if mark else "bad"
    return marked


def _good_rates(manifest: dict, answers: dict[str, dict[str, Vote]], accepted: list[str]
                ) -> dict[str, dict]:
    """Доля «годен» по отметкам у каждой строки; большинство — больше половины."""
    sheets = manifest["sheets"]
    tally: dict[str, list[int]] = {method: [0, 0] for method in manifest["methods"]}
    for pair in manifest["pairs"]:
        if pair["kind"] != PairKind.BASE:
            continue
        methods = (sheets[pair["left"]]["method"], sheets[pair["right"]]["method"])
        for rater in accepted:
            vote = answers[rater].get(pair["id"])
            if vote is None:
                continue
            for method, mark in zip(methods, (vote.left_good, vote.right_good), strict=True):
                if mark is not None:
                    tally[method][0] += int(mark)
                    tally[method][1] += 1
    result = {}
    for method, (yes, total) in tally.items():
        rate = yes / total if total else None
        result[method] = {"rate": rate, "votes": total,
                          "good": None if rate is None else rate > 0.5}
    return result


def _metric_rows(path: Path) -> dict[str, dict]:
    """Строки metrics.json: имя строки → её метрики (realtest пишет ключом путь папки)."""
    data = json.loads(path.read_text())
    if "rows" not in data:
        raise StudyError(f"{path}: нет раздела rows")
    return {Path(name).name: row for name, row in data["rows"].items()}


def _agreement(ratings: dict[str, dict], rows: dict[str, dict], good: dict[str, dict]
               ) -> dict[str, dict]:
    """Спирмен и ROC-AUC каждой метрики против человеческого рейтинга и решения «годен»."""
    result = {}
    for metric in METRICS:
        points = [(ratings[method]["strength"], row[metric], method)
                  for method, row in rows.items()
                  if method in ratings and row.get(metric) is not None]
        if len(points) < MIN_POINTS:
            continue
        sign = -1 if metric in LOWER_BETTER else 1
        values = [sign * float(value) for _, value, _ in points]
        rho, probability = spearman([strength for strength, _, _ in points], values)
        labelled = [(value, bool(good[method]["good"])) for value, (_, _, method) in
                    zip(values, points, strict=True) if good[method]["good"] is not None]
        auc = roc_auc([value for value, _ in labelled], [mark for _, mark in labelled]) \
            if labelled else None
        result[metric] = {"rho": rho, "p": probability, "n": len(points), "sign": sign,
                          "auc": auc}
    return result


def _num(value) -> str:
    return "—" if value is None else f"{value:.{DIGITS}f}"


def summary(report: dict) -> str:
    """Markdown-таблица опыта: рейтинг, согласие с метриками, качество оценщиков."""
    lines = ["# Опыт с оценками людей: 2AFC", "",
             f"Оценщиков: {report['raters_total']}, принято: {report['raters_accepted']}; "
             f"голосов: {report['votes']}; пар: {report['pairs_total']}; "
             f"бутстрэп: {report['bootstrap']} итераций.", "",
             "## Рейтинг Bradley–Terry (Davidson, ничьи)", "",
             "| место | строка | сила | 95 % ДИ |", "|---|---|---|---|"]
    for method, rating in sorted(report["ratings"].items(), key=lambda item: item[1]["rank"]):
        interval = f"{_num(rating['ci_low'])} … {_num(rating['ci_high'])}"
        lines.append(f"| {rating['rank']} | {method} | {_num(rating['strength'])} | {interval} |")
    lines += ["", "## Согласие с автоматическими метриками", "",
              "| метрика | ρ Спирмена | p | n | ROC-AUC «годен» |", "|---|---|---|---|---|"]
    for metric, found in report["agreement"].items():
        lines.append(f"| {metric} | {_num(found['rho'])} | {_num(found['p'])} | "
                     f"{found['n']} | {_num(found['auc'])} |")
    lines += ["", "## Контроль оценщиков", "",
              "| оценщик | контроль внимания | повтор согласован | голосов | принят |",
              "|---|---|---|---|---|"]
    for rater, quality in sorted(report["raters"].items()):
        accepted = "да" if quality["accepted"] else "нет"
        lines.append(f"| {rater} | {_num(quality['attention_pass_rate'])} | "
                     f"{_num(quality['repeat_agreement'])} | {quality['votes']} | {accepted} |")
    lines += ["", f"α Криппендорфа: ответ left/right/tie — {_num(report['alpha']['choice'])}; "
                  f"годен/брак — {_num(report['alpha']['good'])}.", ""]
    return "\n".join(lines)


def analyze_study(study: Path, cfg: Config, metrics: Path | None = None,
                  n_boot: int | None = None) -> dict:
    """Разобрать голоса: качество оценщиков, рейтинг, α и согласие с метриками; report.json."""
    manifest = load_manifest(study)
    settings = cfg.metrics.human_study
    votes = read_all_votes(study)
    answers = _answers(votes)
    quality = _quality(manifest, answers, settings.attention_min)
    accepted = [rater for rater, found in quality.items() if found["accepted"]]
    records = _base_records(manifest, answers, accepted)
    rounds = settings.bootstrap if n_boot is None else n_boot
    ratings = _ratings(manifest["methods"], records, rounds,
                       numpy.random.default_rng(manifest["seed"]))
    good = _good_rates(manifest, answers, accepted)
    rows = _metric_rows(metrics) if metrics is not None else {}
    report = {
        "raters_total": len(quality), "raters_accepted": len(accepted), "votes": len(votes),
        "pairs_total": len(manifest["pairs"]), "bootstrap": rounds,
        "raters": quality, "ratings": ratings, "good_rates": good,
        "agreement": _agreement(ratings, rows, good),
        "alpha": {"choice": krippendorff_alpha(_choice_units(manifest, answers, accepted)),
                  "good": krippendorff_alpha(_good_units(manifest, answers, accepted))},
    }
    (study / REPORT).write_text(json.dumps(report, ensure_ascii=False, indent=2))
    (study / SUMMARY).write_text(summary(report))
    return report


# Этап 4. Пилотные Vote без двух вердиктов сюда не попадают.
MODES = (Mode.BLIND, Mode.WITH_OPENINGS)
BLOCK = 27


@dataclass(frozen=True)
class PanelDesign:
    houses: int
    groups: int
    methods: tuple[str, ...]

    @property
    def rivals(self):
        return len(self.methods) - 1


FULL = PanelDesign(HOUSES, GROUPS, METHODS)
DESIGNS = {9: PanelDesign(24, 3, METHODS[:-1]), 12: PanelDesign(32, 4, METHODS[:-1]),
           16: FULL, 24: FULL}


class Role(StrEnum):
    ARCHITECT = "architect"
    STUDENT = "student"
    LAY = "lay"


class Skip(StrEnum):
    REFUSED = "refused"
    UNREADABLE = "unreadable"
    ABSENT = "absent"


class Response(BaseModel, extra="forbid"):
    choice: Choice
    left_good: StrictBool
    right_good: StrictBool


@dataclass(frozen=True)
class Show:
    """Закрытое расписание. На учебной паре якорь — целый лист."""

    kind: PairKind
    index: int
    house: str
    condition: int
    anchor_left: bool
    role: Role
    original: int | None = None
    design: PanelDesign = FULL

    @property
    def anchor(self):
        return Choice.LEFT if self.anchor_left else Choice.RIGHT

    @property
    def sheets(self):
        mode, rival = divmod(self.condition, self.design.rivals)
        return [(self.house, MODES[mode], self.design.methods[k]) for k in (0, rival + 1)]


def _schedule(names, group, slot, design):
    role = list(Role)[slot % len(Role)]
    rng = numpy.random.default_rng(SEED + slot)
    shows = []
    for j in range(len(MODES) * design.rivals):
        indices = range((group - j) % design.groups, design.houses, design.groups)
        for k, i in enumerate(rng.permutation(list(indices))):
            left = k < len(indices) // 2
            shows.append(Show(PairKind.BASE, int(i), names[i], j, left, role, design=design))
    rng.shuffle(shows)
    controls = [
        Show(PairKind.ATTENTION, i, f"training-{i}", -1, bool(rng.integers(2)), role, design=design)
        for i in range(4)
    ]
    first = shows[: BLOCK - 2] + controls[:2]
    rng.shuffle(first)
    second = shows[BLOCK - 2 :] + controls[2:]
    candidates = [i for i, x in enumerate(first) if x.kind is PairKind.BASE]
    for i in rng.choice(candidates, 2, replace=False):
        second.append(
            replace(
                first[i],
                kind=PairKind.REPEAT,
                anchor_left=not first[i].anchor_left,
                original=int(i),
            )
        )
    rng.shuffle(second)
    return first + second


def panel(houses, size=24):
    """Номер места от нуля. Замена участника сохраняет номер и расписание."""
    names = sorted(set(houses), key=lambda h: hashlib.sha256(f"{SEED}:{h}".encode()).digest())
    if size not in DESIGNS:
        raise StudyError("Нужны 9, 12, 16 или 24 места")
    design = DESIGNS[size]
    if len(names) < design.houses:
        raise StudyError(f"Нужно не менее {design.houses} разных домов")
    return {slot: _schedule(names, slot // (size // design.groups), slot, design)
            for slot in range(size)}


def _screen(shows, answers):
    controls = 0
    repeats = []
    skips = Counter()
    for show, answer in zip(shows, answers, strict=False):
        if isinstance(answer, Skip):
            skips[answer] += 1
        elif show.kind is PairKind.ATTENTION:
            controls += (answer.choice is show.anchor and answer.left_good == show.anchor_left
                         and answer.right_good != show.anchor_left)
        elif show.kind is PairKind.REPEAT:
            original = answers[show.original]
            if isinstance(original, Response):
                repeats.append(_consistent(original.choice, answer.choice))
    complete = len(answers) == 2 * BLOCK
    return dict(
        accepted=complete and controls == 4,
        role=shows[0].role,
        complete=complete,
        controls=controls,
        repeats=len(repeats),
        refused=skips[Skip.REFUSED],
        skips=dict(skips),
        repeat_agreement=sum(repeats) / len(repeats) if repeats else None,
    )


def _record(show, answer, slot, data):
    for sheet in show.sheets:
        data["coverage"][sheet[2]]["assigned"] += 1
    missing = [key for key in show.sheets if key in data["unavailable"]]
    i, j = show.index, show.condition % show.design.rivals
    if missing or isinstance(answer, Skip):
        if len(missing) == 1 and data["unavailable"][missing[0]] is Skip.REFUSED:
            # Отказ системы известен даже без голоса. Считаем только допущенные места.
            if slot in data["accepted"]:
                data["forfeits"][i, j, 2 * show.sheets.index(missing[0])] += 1
        for sheet in show.sheets:
            reason = data["unavailable"].get(sheet, "partner_missing") if missing else answer
            data["coverage"][sheet[2]][reason] += 1
        return
    pick = 1 if answer.choice is Choice.TIE else 2 if answer.choice is show.anchor else 0
    data["choices"][i, j][slot] = pick
    data["counts"][i, j, pick] += 1
    data["by_role"][data["roles"][slot]][i, j, pick] += 1
    verdicts = (answer.left_good, answer.right_good)
    for k, good in zip((0, j + 1), verdicts if show.anchor_left else verdicts[::-1], strict=True):
        data["good"][i, k][slot] = good
        data["coverage"][show.design.methods[k]]["answered"] += 1


def _units(schedule, votes, quality, unavailable):
    design = DESIGNS[len(schedule)]
    shape = (design.houses, design.rivals, 3)
    roles = {s: q["role"] for s, q in quality.items()}
    units = {
        mode: dict(
            design=design,
            counts=numpy.zeros(shape, int),
            forfeits=numpy.zeros(shape, int),
            accepted={s for s, q in quality.items() if q["accepted"]},
            choices=defaultdict(dict),
            good=defaultdict(dict),
            coverage=defaultdict(Counter),
            roles=roles,
            unavailable=unavailable,
            by_role={r: numpy.zeros(shape, int) for r in Role},
        )
        for mode in MODES
    }
    for slot, shows in schedule.items():
        answers = votes[slot] if quality[slot]["accepted"] else [Skip.ABSENT] * len(shows)
        for show, answer in zip(shows, answers, strict=True):
            if show.kind is PairKind.BASE:
                _record(show, answer, slot, units[MODES[show.condition // design.rivals]])
    return units


def _mode_table(data, reports, samples, offset):
    from genfacade.metrics import panel_agreement

    design = data["design"]
    rates = numpy.full((design.houses, len(design.methods)), numpy.nan)
    labels = numpy.full_like(rates, numpy.nan)
    for unit, answers in data["good"].items():
        rates[unit] = sum(answers.values()) / len(answers)
        if len(answers) >= 3 and rates[unit] != 0.5:
            labels[unit] = rates[unit] > 0.5
    methods = panel_stats.comparisons(data["counts"], samples, offset, design.groups)
    alpha = {key: krippendorff_alpha(data[key], constant=None) for key in ("good", "choices")}
    roles = {r: panel_stats.method_table(c, samples[:1]) for r, c in data["by_role"].items()}
    targets = (rates, labels, panel_stats.preference(data["counts"]))
    agreement = panel_agreement.tables(reports, targets, methods["strengths"], samples)
    conditional = {key: methods[key] for key in ("gpt", "effect", "strengths", "nu")}
    itt = panel_stats.method_table(data["counts"] + data["forfeits"], samples)
    return dict(**methods, **agreement, alpha=alpha, roles=roles, coverage=data["coverage"],
                conditional=conditional, itt=itt)


def analyze_panel(schedule, votes, reports, iterations=ITERATIONS, *, unavailable=None):
    """Ответы по месту и позиции. Отсутствие изображения задаётся сразу для всех мест.
    Профили Report.to_dict() и причины недоступности индексируются Show.sheets.
    """
    if len(schedule) not in DESIGNS:
        raise StudyError("Нужно расписание всей панели")
    if iterations < 1 or votes.keys() - schedule.keys():
        raise StudyError("Нужны положительное число выборок и ответы по назначенным местам")
    votes = TypeAdapter(dict[int, list[Response | Skip]]).validate_python(votes)
    quality = {s: _screen(shows, votes.get(s, [])) for s, shows in schedule.items()}
    units = _units(schedule, votes, quality, unavailable or {})
    design = DESIGNS[len(schedule)]
    base = (x for shows in schedule.values() for x in shows if x.kind is PairKind.BASE)
    names = {x.index: x.house for x in base}
    samples = panel_stats.weights(iterations, design.houses)
    modes = {}
    for i, mode in enumerate(MODES):
        grid = [[reports.get((names[k], mode, m)) for m in design.methods]
                for k in range(design.houses)]
        modes[mode] = _mode_table(units[mode], grid, samples, i * design.rivals)
    panel_stats.holm(row for table in modes.values() for row in table.pop("tests"))
    return dict(
        iterations=iterations,
        seed=SEED,
        quality=quality,
        modes=modes,
        accepted=sum(q["accepted"] for q in quality.values()),
    )
