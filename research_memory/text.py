"""Офлайн-нормализация текста, лемматизация, точные понятия, фрагменты и ссылки."""

from __future__ import annotations

import json
import math
import posixpath
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

try:
    from pymorphy3 import MorphAnalyzer
except ImportError:
    MorphAnalyzer = None  # type: ignore[assignment,misc]

CONCEPTS_PATH = Path(__file__).resolve().parent / "concepts.json"
TOKEN_RE = re.compile(r"[a-zA-Zа-яА-ЯёЁ0-9][a-zA-Zа-яА-ЯёЁ0-9\-_]*")
MD_LINK_RE = re.compile(r"\[([^\]]{2,200})\]\(([^)#\s]+)(?:#[^)]+)?\)")
STOPWORDS = frozenset({
    "как", "что", "где", "какой", "какая", "какие", "каком", "каких",
    "для", "при", "или", "это", "все", "его", "она", "они", "так",
    "там", "тут", "был", "была", "были", "быть", "есть", "нет", "под",
    "над", "без", "про", "после", "перед", "между", "через", "только",
    "уже", "еще", "ещё", "чем", "тот", "эта", "эти", "этих", "наш",
    "наши", "свой", "сам", "очень", "вообще", "зачем", "почему", "куда",
    "откуда", "если", "тогда", "когда", "даже", "здесь", "ниже", "выше",
    "до", "из", "на", "по", "от", "за", "об", "не", "но", "да", "их",
    "ее", "её", "мы", "вы", "он", "то", "же", "ли", "бы", "со", "ко",
    "во", "весь", "вся", "всё", "всех", "один", "одна", "одно",
})
_TENS_WORDS: dict[str, int] = {
    "двадцать": 20, "двадцати": 20, "тридцать": 30, "тридцати": 30,
    "сорок": 40, "сорока": 40, "пятьдесят": 50, "пятидесяти": 50,
    "шестьдесят": 60, "шестидесяти": 60, "семьдесят": 70, "семидесяти": 70,
    "восемьдесят": 80, "восьмидесяти": 80, "девяносто": 90, "девяноста": 90,
}
_UNITS_WORDS: dict[str, int] = {
    "один": 1, "одного": 1, "два": 2, "двух": 2, "три": 3, "трех": 3,
    "четыре": 4, "четырех": 4, "пять": 5, "пяти": 5, "шесть": 6, "шести": 6,
    "семь": 7, "семи": 7, "восемь": 8, "восьми": 8, "девять": 9, "девяти": 9,
}
NUMBER_WORDS = {
    "два": "2", "двух": "2", "три": "3", "трех": "3",
    "четыре": "4", "четырех": "4", "пять": "5", "пяти": "5",
    "шесть": "6", "шести": "6", "семь": "7", "семи": "7",
    "восемь": "8", "восьми": "8", "девять": "9", "девяти": "9",
    "десять": "10", "десяти": "10", "двенадцать": "12", "двенадцати": "12",
    "семнадцать": "17", "семнадцати": "17",
    "двадцать": "20", "тридцать": "30", "сорок": "40", "сорока": "40",
    "шестьдесят": "60", "восемьдесят": "80", "сто": "100", "ста": "100",
    "двумерный": "2d", "трехмерный": "3d",
}
_RU_SUFFIXES = (
    "иями", "ями", "ами", "иям", "ого", "ему", "ыми", "ими", "ость", "ение",
    "ание", "ации", "ация", "ений", "аний", "овой", "евой", "ных", "ные", "ный",
    "ная", "ное", "ном", "ную", "ых", "их", "ой", "ей", "ий", "ый", "ая", "яя",
    "ое", "ее", "ом", "ем", "им", "ым", "ах", "ях", "ов", "ев", "ие", "ые",
    "ия", "ью", "ию", "у", "ю", "а", "я", "ы", "и", "е", "о",
)


@lru_cache(maxsize=1)
def _morph():
    if MorphAnalyzer is None:
        return None
    return MorphAnalyzer()


@lru_cache(maxsize=1)
def load_concepts() -> dict[str, tuple[str, ...]]:
    data = json.loads(CONCEPTS_PATH.read_text(encoding="utf-8"))
    return {key: tuple(term.lower() for term in terms) for key, terms in data["concepts"].items()}


def normalize_text(text: str) -> str:
    return text.lower().replace("ё", "е")


def tokenize(text: str) -> list[str]:
    norm = normalize_text(text)
    return [tok for tok in TOKEN_RE.findall(norm) if len(tok) >= 2 and tok not in STOPWORDS]


def normalize_query_numbers(lemmas: list[str]) -> list[str]:
    """Преобразует русские числительные (включая составные) в цифры только при запросе."""
    extras: list[str] = []
    idx = 0
    count = len(lemmas)
    while idx < count:
        cur = lemmas[idx]
        tens = _TENS_WORDS.get(cur)
        if tens is not None and idx + 1 < count:
            unit = _UNITS_WORDS.get(lemmas[idx + 1])
            if unit is not None:
                extras.append(str(tens + unit))
                idx += 2
                continue
        single = NUMBER_WORDS.get(cur)
        if single is not None:
            extras.append(single)
        idx += 1
    return list(dict.fromkeys(extras))


@lru_cache(maxsize=40_000)
def _lemma_word(word: str) -> str:
    if any("а" <= ch <= "я" for ch in word):
        analyzer = _morph()
        if analyzer is not None:
            return analyzer.parse(word)[0].normal_form.replace("ё", "е")
        for suffix in _RU_SUFFIXES:
            if len(word) - len(suffix) >= 3 and word.endswith(suffix):
                return word[: -len(suffix)]
    return word


def lemmatize(text: str) -> list[str]:
    tokens = tokenize(text)
    return [_lemma_word(tok) for tok in tokens if tok not in STOPWORDS]


def _term_lemma_seq(term: str) -> tuple[str, ...]:
    return tuple(lemmatize(term))


@lru_cache(maxsize=1)
def _compiled_concepts() -> dict[str, tuple[tuple[str, ...], ...]]:
    compiled: dict[str, tuple[tuple[str, ...], ...]] = {}
    for concept, terms in load_concepts().items():
        seqs = tuple(seq for term in terms if (seq := _term_lemma_seq(term)))
        if seqs:
            compiled[concept] = seqs
    return compiled


def _contains_lemma_seq(doc_seq: list[str], doc_set: set[str], target: tuple[str, ...]) -> bool:
    if len(target) == 1:
        return target[0] in doc_set
    if not all(tok in doc_set for tok in target):
        return False
    width = len(target)
    for idx in range(len(doc_seq) - width + 1):
        if tuple(doc_seq[idx : idx + width]) == target:
            return True
    return False


def match_concepts(text: str) -> tuple[list[str], list[str]]:
    """Сопоставляет понятия ТОЛЬКО по целым леммам и точным фразам (без подстрок)."""
    seq = lemmatize(text)
    lemma_set = set(seq)
    matched_ids: list[str] = []
    expanded_terms: list[str] = []
    for concept, term_seqs in _compiled_concepts().items():
        if any(_contains_lemma_seq(seq, lemma_set, tseq) for tseq in term_seqs):
            matched_ids.append(concept)
            for tseq in term_seqs:
                expanded_terms.extend(tseq)
    return matched_ids, list(dict.fromkeys(expanded_terms))


def expand_concepts(text: str) -> list[str]:
    concept_ids, terms = match_concepts(text)
    return list(dict.fromkeys(concept_ids + terms))


def _window_section(heading: str, sec_text: str, max_chars: int) -> list[tuple[str, str]]:
    if len(sec_text) <= max_chars:
        return [(heading, sec_text)]
    chunks: list[tuple[str, str]] = []
    start = 0
    step = max(400, max_chars - 240)
    while start < len(sec_text):
        piece = sec_text[start : start + max_chars].strip()
        if piece:
            chunks.append((heading, piece))
        if start + max_chars >= len(sec_text):
            break
        start += step
    return chunks


def split_into_chunks(body: str, max_chars: int = 1800) -> list[tuple[str, str]]:
    """Разбивает весь документ на секции по ATX-заголовкам и подфрагменты без усечения."""
    sections: list[tuple[str, str]] = []
    headings: list[str] = []
    buf: list[str] = []

    def _flush() -> None:
        text = "\n".join(buf).strip()
        if text:
            sections.append((" > ".join(headings[-2:]), text))
        buf.clear()

    for line in body.splitlines():
        stripped = line.lstrip()
        hashes = len(stripped) - len(stripped.lstrip("#"))
        if 1 <= hashes <= 4 and stripped[hashes : hashes + 1] == " ":
            _flush()
            heading_text = stripped[hashes:].strip()
            headings = headings[: hashes - 1]
            headings.append(heading_text)
            buf.append(heading_text)
            continue
        if stripped.startswith("<a "):
            continue
        buf.append(line)
    _flush()

    chunks: list[tuple[str, str]] = []
    for heading, sec_text in sections:
        chunks.extend(_window_section(heading, sec_text, max_chars))
    return chunks or [("", body[:max_chars])]


def _iter_clean_lines(body: str) -> list[str]:
    return [
        clean
        for line in body.splitlines()
        if (clean := line.strip()) and not clean.startswith("<a ")
    ]


def extract_incoming_links(src_rel: str, body: str) -> list[tuple[str, str]]:
    """Извлекает (target_rel_path, anchor_and_context) из относительных Markdown-ссылок."""
    src_dir = posixpath.dirname(src_rel)
    found: list[tuple[str, str]] = []
    for clean in _iter_clean_lines(body):
        for anchor, target in MD_LINK_RE.findall(clean):
            if target.startswith(("http://", "https://", "mailto:", "file://", "#")):
                continue
            resolved = posixpath.normpath(posixpath.join(src_dir, target))
            if resolved.startswith("..") or not resolved.endswith(".md"):
                continue
            desc = f"{anchor.strip()} | {clean[:220]}"
            found.append((resolved, desc))
    return found


def compute_proximity_bonus(query_lemmas: set[str], chunk_lemmas: list[str]) -> float:
    """Оценивает локальную близость уникальных терминов запроса внутри фрагмента."""
    if len(query_lemmas) < 2 or not chunk_lemmas:
        return 0.0
    hits = [(idx, tok) for idx, tok in enumerate(chunk_lemmas) if tok in query_lemmas]
    if len({tok for _idx, tok in hits}) < 2:
        return 0.0
    best_span = 9999
    window: dict[str, int] = {}
    left = 0
    for right, (r_pos, r_tok) in enumerate(hits):
        window[r_tok] = window.get(r_tok, 0) + 1
        while len(window) >= 2 and left <= right:
            l_pos, l_tok = hits[left]
            best_span = min(best_span, r_pos - l_pos)
            window[l_tok] -= 1
            if window[l_tok] == 0:
                del window[l_tok]
            left += 1
    if best_span <= 4:
        return 2.0
    if best_span <= 10:
        return 1.2
    if best_span <= 24:
        return 0.5
    return 0.0


def char_ngrams(text: str, n: int = 4) -> Counter[str]:
    cleaned = re.sub(r"\s+", " ", normalize_text(text)).strip()
    if len(cleaned) < n:
        return Counter([cleaned]) if cleaned else Counter()
    return Counter(cleaned[idx : idx + n] for idx in range(len(cleaned) - n + 1))


def cosine_counter(left: Counter[str], right: Counter[str]) -> float:
    if not left or not right:
        return 0.0
    common = set(left) & set(right)
    if not common:
        return 0.0
    dot = sum(left[k] * right[k] for k in common)
    ln = math.sqrt(sum(v * v for v in left.values()))
    rn = math.sqrt(sum(v * v for v in right.values()))
    return dot / (ln * rn) if ln and rn else 0.0


def classify_topic(path: str, text: str) -> str:
    sample = normalize_text(f"{path} {text[:800]}")
    rules = (
        ("palette", ("oklch", "палитр", "color", "цвет", "акцент")),
        ("models", ("lora", "qlora", "gpt", "qwen", "модел", "диффуз", "нейросет")),
        ("algorithms", ("dpp", "cegar", "dp-smc", "smc", "дп", "решётк", "решетк", "луч")),
        ("evaluation", ("метрик", "fgw", "svd", "recall", "bench", "оценк", "калибров")),
        ("data", ("dataset", "датасет", "resplan", "buildingnet", "3dbag", "выборк", "сплит")),
        ("novelty", ("новизн", "литератур", "paper", "статья", "публикац")),
    )
    for topic, markers in rules:
        if any(marker in sample for marker in markers):
            return topic
    return "architecture"


def extract_title(path: str, body: str) -> str:
    for line in body.splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            return stripped[2:].strip()
    return Path(path).stem


def extract_metadata(path: str, body: str) -> tuple[str, str, str]:
    """Универсально извлекает (conditions, outcome, limitations) без хардкода источников."""
    _ = path
    conditions_lines: list[str] = []
    outcome_lines: list[str] = []
    limitation_lines: list[str] = []
    for clean in _iter_clean_lines(body):
        low = clean.lower()
        if any(k in low for k in ("услови", "сплит", "split", "бюджет", "выборк")):
            if len(conditions_lines) < 3:
                conditions_lines.append(clean[:220])
        if any(k in low for k in ("итог", "результат", "решение", "вывод", "выигрыш")):
            if len(outcome_lines) < 3:
                outcome_lines.append(clean[:220])
        if any(k in low for k in ("ограничен", "не проверен", "не доказан", "не прошёл", "опас")):
            if len(limitation_lines) < 3:
                limitation_lines.append(clean[:220])
    return (
        " | ".join(conditions_lines[:3])[:400],
        " | ".join(outcome_lines[:3])[:480],
        " | ".join(limitation_lines[:3])[:400],
    )
