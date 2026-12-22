"""Промпты, выбор действия по логитам 1/2/3 и русский базовый классификатор GF7."""

import math
import re
from collections.abc import Sequence

GOAL_NAMES = (
    "максимальный свет гостиной",
    "приватность спальни от улицы",
    "панорамное остекление гостиной в сад",
)
TOOL_NAMES = (
    "расширять окна гостиной",
    "сдвигать окно спальни",
    "панорамное остекление гостиной в сад",
)
NUM_CLASSES = 3
DIGIT_LOGIT_INDICES = (1, 2, 3)

_CLAUSE_SPLIT = re.compile(
    r"[.!?;,]+|\b(?:но|однако|хотя|а вот|зато|при этом)\b",
    re.IGNORECASE,
)
_PRIORITY_RE = re.compile(
    r"\b(?:главн\w*|прежде всего|важнее|в первую очередь|приоритет\w*"
    r"|критичн\w*|обязательн\w*|максимальн\w*|очень важн\w*)\b",
    re.IGNORECASE,
)
# Положительные обороты про защиту спальни от взглядов содержат «не» / «без».
_PRIVACY_POSITIVE_RE = re.compile(
    r"\b(?:приватн\w*|уединен\w*|конфиденциал\w*|скрыт\w*|спрятат\w*"
    r"|защит\w*\s+от\s+взгляд\w*|закрыт\w*\s+от\s+(?:улиц\w*|прохож\w*|взгляд\w*)"
    r"|без\s+(?:обзор\w*|просмотр\w*|взгляд\w*)"
    r"|не\s+(?:просматрива\w*|видн\w*|заглядыв\w*|подгляд\w*)"
    r"|от\s+взгляд\w*|прохож\w*|с\s+улиц\w*|с\s+дорог\w*)\b",
    re.IGNORECASE,
)
_PRIVACY_NEGATED_RE = re.compile(
    r"\b(?:не\s+нужн\w*\s+(?:закрыва\w*|скрыват\w*|приватн\w*)"
    r"|не\s+надо\s+(?:закрыва\w*|скрыват\w*|приватн\w*)"
    r"|вместо\s+приватн\w*|приватн\w*\s+не\s+(?:важ\w*|критич\w*|нуж\w*))\b",
    re.IGNORECASE,
)
_LIGHT_RE = re.compile(
    r"\b(?:свет\w*|освещ\w*|солнц\w*|солнеч\w*|дневн\w*|ярче|люкс\w*|темн\w*|мрач\w*)\b",
    re.IGNORECASE,
)
_PANORAMA_RE = re.compile(
    r"\b(?:панорам\w*|витраж\w*|в\s+пол|от\s+пола|низк\w*\s+подокон\w*"
    r"|террас\w*|вид\w*\s+(?:на|в)\s+сад\w*|выход\w*\s+(?:на|в)\s+сад\w*"
    r"|в\s+сад\w*|остеклен\w*|стеклян\w*\s+стен\w*)\b",
    re.IGNORECASE,
)
_NEG_WINDOW_RE = re.compile(
    r"\b(?:не\s+нужн\w*|не\s+надо|не\s+критичн\w*|не\s+важн\w*|не\s+главн\w*"
    r"|не\s+в\s+приоритете|без|вместо|кроме|игнорир\w*|отказ\w*\s+от|а\s+не)\b",
    re.IGNORECASE,
)
_DEESCALATE_LIGHT_RE = re.compile(
    r"\b(?:свет\w*|освещ\w*)\s+не\s+(?:критич\w*|важ\w*|нуж\w*)",
    re.IGNORECASE,
)
_DEESCALATE_GARDEN_RE = re.compile(
    r"\b(?:панорам\w*|сад\w*)\s+не\s+(?:критич\w*|важ\w*|нуж\w*)",
    re.IGNORECASE,
)


def _check_class(value: int, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value < NUM_CLASSES:
        raise ValueError(f"{name} must be int in 0..2, got {value!r}")
    return value


def ids(goal: int, second: int) -> list[int]:
    """Возвращает 3 номера попыток от базы по первой цели и второму инструменту."""
    g = _check_class(goal, "goal")
    s = _check_class(second, "second")
    if s == g:
        return [g * 3, g * 3 + 1, g * 3 + 2]
    return [g * 3, s * 3, s * 3 + 1]


def choose(logits: Sequence[float]) -> int:
    """Выбирает класс 0..2 по максимуму логитов цифр 1, 2, 3."""
    if len(logits) != 10:
        raise ValueError(f"Expected 10 digit logits, got {len(logits)}")
    values = [float(v) for v in logits]
    if not all(math.isfinite(v) for v in values):
        raise ValueError("Non-finite value in digit logits")
    return max(range(NUM_CLASSES), key=lambda cls: values[DIGIT_LOGIT_INDICES[cls]])


def _check_metric(mapping: dict, key: str, label: str) -> float:
    if key not in mapping:
        raise ValueError(f"Missing metric {key!r} in {label}")
    val = float(mapping[key])
    if not math.isfinite(val):
        raise ValueError(f"Non-finite metric {key!r} in {label}: {val}")
    return val


def _format_metrics(result: dict, label: str) -> str:
    lux = _check_metric(result, "living", label)
    rays = _check_metric(result, "privateRays", label)
    garden = _check_metric(result, "garden", label)
    return (
        f"свет гостиной {lux:.1f} лк, лучи к спальням {rays:.0f}, "
        f"остекление в сад {garden:.2f} м²"
    )


def first_prompt(text: str) -> str:
    """Короткий русский запрос для выбора главной цели только по тексту пожелания."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Request text must be a non-empty string")
    return (
        "Определи главный приоритет пожелания с учётом отрицаний.\n"
        f"Пожелание: {text.strip()}\n"
        "Варианты:\n"
        f"1 — {GOAL_NAMES[0]}\n"
        f"2 — {GOAL_NAMES[1]}\n"
        f"3 — {GOAL_NAMES[2]}\n"
        "Ответь одной цифрой (1, 2 или 3):"
    )


def second_prompt(text: str, goal: int, base_result: dict, trial: dict) -> str:
    """Запрос для выбора инструмента на оставшиеся две попытки по итогам первой."""
    g = _check_class(goal, "goal")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Request text must be a non-empty string")
    ok = trial.get("ok")
    if not isinstance(ok, bool):
        raise ValueError(f"trial['ok'] must be bool, got {ok!r}")
    base_txt = _format_metrics(base_result, "base.result")
    if ok:
        probe_txt = f"проверки пройдены ({_format_metrics(trial['result'], 'trial.result')})"
    else:
        reason = str(trial.get("reason", "отказ")).strip() or "отказ"
        probe_txt = f"отказ ({reason})"
    return (
        "Выбери инструмент для оставшихся двух попыток (каждая считается от исходника).\n"
        "Механика: при повторе используются следующие две альтернативы, "
        "при смене — первые две.\n"
        f"Пожелание: {text.strip()}\n"
        f"Первая цель: {GOAL_NAMES[g]}\n"
        f"Исходник: {base_txt}\n"
        f"Итог первой попытки: {probe_txt}\n"
        "Варианты:\n"
        f"1 — {TOOL_NAMES[0]} (+30/20/10 см)\n"
        f"2 — {TOOL_NAMES[1]} (+40/−40/+20 см)\n"
        f"3 — {TOOL_NAMES[2]} (+30 и ниже, все гостиные +20 и ниже, только ниже)\n"
        "Ответь одной цифрой (1, 2 или 3):"
    )


def _score_clause_part(clause: str, scores: list[float]) -> None:
    weight = 2.0 if _PRIORITY_RE.search(clause) else 1.0
    if _PRIVACY_NEGATED_RE.search(clause):
        scores[1] -= 2.0 * weight
    elif _PRIVACY_POSITIVE_RE.search(clause):
        scores[1] += weight
    if _DEESCALATE_LIGHT_RE.search(clause):
        scores[0] -= 2.0 * weight
    elif _LIGHT_RE.search(clause):
        neg = _NEG_WINDOW_RE.search(clause) is not None and not _PRIORITY_RE.search(clause)
        scores[0] += -1.5 * weight if neg else weight
    if _DEESCALATE_GARDEN_RE.search(clause):
        scores[2] -= 2.0 * weight
    elif _PANORAMA_RE.search(clause):
        neg = _NEG_WINDOW_RE.search(clause) is not None and not _PRIORITY_RE.search(clause)
        scores[2] += -1.5 * weight if neg else weight


def keyword(text: str) -> int:
    """Фиксированный базовый классификатор по русским правилам (синонимы, отрицания, приоритет)."""
    if not isinstance(text, str):
        raise ValueError("text must be str")
    scores = [0.0, 0.0, 0.0]
    for raw_clause in _CLAUSE_SPLIT.split(text):
        clause = raw_clause.strip()
        if not clause:
            continue
        _score_clause_part(clause, scores)
    return max(range(NUM_CLASSES), key=lambda cls: scores[cls])
