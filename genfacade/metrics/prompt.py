"""Метрика соответствия фасада текстовому описанию (gf#400, `evaluation: Соответствие описанию`).

Разбирает текстовое описание на проверяемые утверждения (этажи, крыша, материал, цвет, стиль,
выводимые элементы, число окон на этаже, окна по бокам от двери) и отдельно выделяет утверждения,
которые нельзя проверить по листу (`ClaimKind.UNVERIFIABLE`). Каждое проверяемое утверждение
проверяется по векторному чертежу листа (`sheet_svg` → `parse_sheet_svg`) и контексту `HouseSpec`
без растрового детектора.

Знаменатели:
- `score = passed / verifiable` (`None`, если проверяемых утверждений нет);
- датчик `coverage = verifiable / total` (`0.0` для пустого текста).

Протокол согласия с оценками людей (`human_agreement`, gf#389): корреляция Спирмена, ROC-AUC
против большинства, точность и каппа Флейса (только `numpy` и стандартная библиотека).
"""

from __future__ import annotations

import math
import re
import tomllib
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

import numpy

from genfacade.config import Config, SpecStub
from genfacade.models import finish, words
from genfacade.render.parse import parse_sheet_svg
from genfacade.render.svg import sheet_svg
from genfacade.schema import (
    Element,
    ElementClass,
    FacadeSheet,
    PaletteRole,
    RoofKind,
    Trim,
)

PROMPTS_FILE = "prompts.toml"
CLAUSE_SPLIT = re.compile(r"[,;.\n]+|\s+(?:и|а также|and|with)\s+", re.I)

NUMERALS = {
    "1": 1, "одно": 1, "один": 1, "one": 1,
    "2": 2, "два": 2, "две": 2, "two": 2,
    "3": 3, "три": 3, "three": 3,
    "4": 4, "четыре": 4, "four": 4,
    "5": 5, "пять": 5, "five": 5,
    "6": 6, "шесть": 6, "six": 6,
}
FLOOR_ORDINALS = {
    1: ("перв", "1-м", "1-го", "first", "ground"),
    2: ("втор", "2-м", "2-го", "second", "upper"),
    3: ("трет", "3-м", "3-го", "third"),
}
WINDOW_STEMS = ("окн", "окон", "window")
DOOR_SIDE_PHRASES = (
    "по бокам от двер", "по обе стороны от двер", "слева и справа от двер",
    "on both sides of the door", "flanking the door", "beside the door",
)
TRIM_ELEMENT = {
    Trim.SILL: ElementClass.SILL,
    Trim.SHUTTERS: ElementClass.BLIND,
    Trim.CANOPY: ElementClass.CANOPY,
}
ROOF_RU = {
    RoofKind.FLAT: "плоская крыша",
    RoofKind.GABLE: "двускатная крыша",
    RoofKind.HIP: "вальмовая крыша",
    RoofKind.SHED: "односкатная крыша",
    RoofKind.MANSARD: "мансардная крыша",
    RoofKind.HALF_HIP: "полувальмовая крыша",
}
FLOOR_RU = {1: "одноэтажный", 2: "двухэтажный", 3: "трёхэтажный"}


class ClaimKind(StrEnum):
    """Вид утверждения, извлечённого из текстового описания дома."""

    FLOORS = "floors"
    ROOF = "roof"
    MATERIAL = "material"
    COLOR = "color"
    STYLE = "style"
    TRIM = "trim"
    WINDOW_COUNT = "window_count"
    TOTAL_WINDOWS = "total_windows"
    WINDOWS_BY_DOOR = "windows_by_door"
    UNVERIFIABLE = "unverifiable"


@dataclass(frozen=True)
class Claim:
    """Одно утверждение из текста: вид, исходный фрагмент и ожидаемое значение."""

    kind: ClaimKind
    clause: str
    expected: Any = None


@dataclass(frozen=True)
class ClaimResult:
    """Результат проверки одного утверждения на листе."""

    claim: Claim
    passed: bool | None  # None для UNVERIFIABLE


@dataclass(frozen=True)
class PromptEval:
    """Итог проверки текста на одном листе."""

    score: float | None
    coverage: float
    results: tuple[ClaimResult, ...]

    @property
    def unverifiable(self) -> list[str]:
        return [r.claim.clause for r in self.results if r.claim.kind is ClaimKind.UNVERIFIABLE]


def parse_claims(text: str, cfg: SpecStub) -> list[Claim]:
    """Разбирает текст на проверяемые и непроверяемые утверждения по клаузам."""
    clauses = [c.strip() for c in CLAUSE_SPLIT.split(text.strip()) if c.strip()]
    out: list[Claim] = []
    for clause in clauses:
        found = _clause_claims(clause, cfg)
        out.extend(found or [Claim(ClaimKind.UNVERIFIABLE, clause)])
    return out


def _clause_claims(clause: str, cfg: SpecStub) -> list[Claim]:
    claims: list[Claim] = []
    toks = words.tokens(clause)
    if not toks:
        return claims
    low = clause.lower()
    if any(p in low for p in DOOR_SIDE_PHRASES):
        claims.append(Claim(ClaimKind.WINDOWS_BY_DOOR, clause, True))
    if count_claim := _window_count_claim(clause, toks):
        claims.append(count_claim)
    if (floors := words.first(clause, cfg.floors_words, cfg.stem_tail)) is not None:
        claims.append(Claim(ClaimKind.FLOORS, clause, floors))
    if (roof := words.first(clause, cfg.roof_words, cfg.stem_tail)) is not None:
        claims.append(Claim(ClaimKind.ROOF, clause, roof))
    if (style := words.first(clause, cfg.style_words, cfg.stem_tail)) is not None:
        claims.append(Claim(ClaimKind.STYLE, clause, style))
    claims.extend(_mention_claims(clause, toks, cfg))
    return claims


def _window_count_claim(clause: str, toks: list[str]) -> Claim | None:
    """«два окна на втором этаже» / «two windows on the second floor» → `(count, floor)`."""
    if match := re.fullmatch(r"всего окон (\d+)", clause.lower()):
        return Claim(ClaimKind.TOTAL_WINDOWS, clause, int(match[1]))
    if not any(t.startswith(s) for t in toks for s in WINDOW_STEMS):
        return None
    count = next((NUMERALS[t] for t in toks if t in NUMERALS), None)
    if count is None:
        return None
    floor = next((n for n, stems in FLOOR_ORDINALS.items()
                  if any(t.startswith(s) for t in toks for s in stems)), None)
    return Claim(ClaimKind.WINDOW_COUNT, clause, (count, floor))


def _mention_claims(clause: str, toks: list[str], cfg: SpecStub) -> list[Claim]:
    """Материалы, цвета и элементы trim через те же словари, что у стаба шага 1."""
    mentioned = finish._mentions(toks, cfg)
    out: list[Claim] = []
    if mentioned.kinds:
        out.append(Claim(ClaimKind.MATERIAL, clause, frozenset(mentioned.kinds)))
    for role, sets in mentioned.colors.items():
        hexes = frozenset(cfg.colors[n].hex for names in sets for n in names if cfg.colors[n].hex)
        if hexes:
            out.append(Claim(ClaimKind.COLOR, clause, (role, hexes)))
    for trim, on in mentioned.trims.items():
        out.append(Claim(ClaimKind.TRIM, clause, (trim, on)))
    return out


def evaluate(text: str, sheet: FacadeSheet, cfg: Config) -> PromptEval:
    """Проверяет утверждения текста по SVG-листу (`parse_sheet_svg`) и контексту `HouseSpec`."""
    claims = parse_claims(text, cfg.models.spec)
    if not claims:
        return PromptEval(None, 0.0, ())
    parsed = parse_sheet_svg(sheet_svg(sheet, cfg, annotations=False))
    sides = [els for els, _ in parsed.values()]
    results = tuple(ClaimResult(c, _check(c, sides, sheet)) for c in claims)
    verifiable = [r for r in results if r.passed is not None]
    score = (sum(1 for r in verifiable if r.passed) / len(verifiable)) if verifiable else None
    coverage = len(verifiable) / len(results)
    return PromptEval(score, coverage, results)


def _check(claim: Claim, sides: list[list[Element]], sheet: FacadeSheet) -> bool | None:
    if claim.kind is ClaimKind.UNVERIFIABLE:
        return None
    spec = sheet.spec
    if claim.kind is ClaimKind.FLOORS:
        return spec.floors == claim.expected
    if claim.kind is ClaimKind.ROOF:
        return spec.roof.kind is claim.expected
    if claim.kind is ClaimKind.STYLE:
        return spec.style == claim.expected
    if claim.kind is ClaimKind.MATERIAL:
        main = next((m.kind for m in spec.materials if m.id == PaletteRole.MAIN), None)
        return main in claim.expected
    if claim.kind is ClaimKind.COLOR:
        role, hexes = claim.expected
        color = next((m.color for m in spec.materials if m.id == role), None)
        return color in hexes
    if claim.kind is ClaimKind.TRIM:
        return _check_trim(claim.expected[0], claim.expected[1], sides, sheet)
    return _check_layout(claim, sides, sheet)


def _check_layout(claim: Claim, sides: list[list[Element]], sheet: FacadeSheet) -> bool | None:
    if claim.kind is ClaimKind.TOTAL_WINDOWS:
        return sum(e.cls is ElementClass.WINDOW for els in sides for e in els) == claim.expected
    if claim.kind is ClaimKind.WINDOW_COUNT:
        return _check_window_count(claim.expected[0], claim.expected[1], sides, sheet)
    if claim.kind is ClaimKind.WINDOWS_BY_DOOR:
        return _check_windows_by_door(sides)
    return None


def _check_trim(trim: Trim, wanted: bool, sides: list[list[Element]], sheet: FacadeSheet) -> bool:
    cls = TRIM_ELEMENT.get(trim)
    if cls is None:
        return sheet.spec.trim.has(trim) is wanted
    present = any(e.cls is cls for els in sides for e in els)
    return present is wanted


def _window_floor(y_m: float, h_m: float, sheet: FacadeSheet) -> int:
    """Этаж окна на SVG по его середине и высотам этажей дома."""
    cy = y_m + h_m / 2 - sheet.spec.plinth_m
    acc = 0.0
    for idx, fh in enumerate(sheet.spec.floor_heights_m, start=1):
        acc += fh
        if cy <= acc:
            return idx
    return len(sheet.spec.floor_heights_m) + 1


def _check_window_count(count: int, floor: int | None, sides: list[list[Element]],
                        sheet: FacadeSheet) -> bool:
    """Есть сторона (или сумма по этажу), где число окон на нужном этаже совпадает с count."""
    per_side = [sum(1 for e in els if e.cls is ElementClass.WINDOW
                    and (floor is None or _window_floor(e.y_m, e.h_m, sheet) == floor))
                for els in sides]
    return count in per_side or sum(per_side) == count


def _check_windows_by_door(sides: list[list[Element]]) -> bool:
    """На стороне с дверью есть окно слева и окно справа от входной двери."""
    return any(_side_has_windows_by_door(els) for els in sides)


def _side_has_windows_by_door(els: list[Element]) -> bool:
    doors = [e for e in els if e.cls is ElementClass.DOOR]
    wins = [e for e in els if e.cls is ElementClass.WINDOW]
    for d in doors:
        left = any(w.x_m + w.w_m <= d.x_m + 0.05 and w.y_m < d.y_m + d.h_m for w in wins)
        right = any(w.x_m >= d.x_m + d.w_m - 0.05 and w.y_m < d.y_m + d.h_m for w in wins)
        if left and right:
            return True
    return False


def describe_sheet(sheet: FacadeSheet) -> str:
    """Шаблонное описание листа для домов без ручного текста."""
    spec = sheet.spec
    parts = [f"{FLOOR_RU.get(spec.floors, f'{spec.floors}-этажный')} дом",
             ROOF_RU[spec.roof.kind]]
    main = next((m.kind for m in spec.materials if m.id == PaletteRole.MAIN), None)
    if main:
        parts.append(main)
    if spec.style:
        parts.append(spec.style)
    return ", ".join(parts)


def load_prompts(cfg: Config) -> dict[str, dict[str, str]]:
    """Загружает `prompts.toml` из каталога разметки; файла нет — пустой словарь."""
    path = cfg.data.manual.paths.markup_dir / PROMPTS_FILE
    if not path.is_file():
        return {}
    raw = tomllib.loads(path.read_text())
    return {k: dict(v) for k, v in raw.get("prompts", {}).items()}


def human_agreement(scores: list[float], votes: list[list[int]]) -> dict[str, float]:
    """Согласие метрики с оценками людей «сделано по описанию» (gf#389):
    `votes[i]` — список бинарных оценок оценщиков (0/1) для дома i."""
    majority = [1 if sum(v) * 2 >= len(v) else 0 for v in votes]
    mean_v = [sum(v) / len(v) for v in votes]
    return {
        "spearman": _spearman(scores, mean_v),
        "roc_auc": _roc_auc(scores, majority),
        "accuracy": sum((s >= 0.5) == bool(m) for s, m in zip(scores, majority, strict=True))
        / len(scores) if scores else float("nan"),
        "fleiss_kappa": _fleiss_kappa(votes),
    }


def _ranks(xs: list[float]) -> numpy.ndarray:
    arr = numpy.asarray(xs, dtype=float)
    order = numpy.argsort(arr)
    ranks = numpy.empty(len(arr), dtype=float)
    i = 0
    while i < len(arr):
        j = i + 1
        while j < len(arr) and arr[order[j]] == arr[order[i]]:
            j += 1
        ranks[order[i:j]] = (i + j - 1) / 2.0 + 1.0
        i = j
    return ranks


def _spearman(xs: list[float], ys: list[float]) -> float:
    if len(xs) < 2:
        return float("nan")
    rx, ry = _ranks(xs), _ranks(ys)
    dx, dy = rx - rx.mean(), ry - ry.mean()
    denom = math.sqrt(float((dx * dx).sum() * (dy * dy).sum()))
    return float((dx * dy).sum() / denom) if denom > 0 else float("nan")


def _roc_auc(scores: list[float], labels: list[int]) -> float:
    pos = [s for s, y in zip(scores, labels, strict=True) if y == 1]
    neg = [s for s, y in zip(scores, labels, strict=True) if y == 0]
    if not pos or not neg:
        return float("nan")
    wins = sum((1.0 if p > n else 0.5 if p == n else 0.0) for p in pos for n in neg)
    return wins / (len(pos) * len(neg))


def _fleiss_kappa(votes: list[list[int]]) -> float:
    if not votes or len(votes[0]) < 2:
        return float("nan")
    n, k = len(votes), len(votes[0])
    p_i = [(sum(v) * (sum(v) - 1) + (k - sum(v)) * (k - sum(v) - 1)) / (k * (k - 1))
           for v in votes]
    p_bar = sum(p_i) / n
    p1 = sum(sum(v) for v in votes) / (n * k)
    p_e = p1 * p1 + (1 - p1) * (1 - p1)
    return (p_bar - p_e) / (1 - p_e) if p_e < 1.0 else 1.0
