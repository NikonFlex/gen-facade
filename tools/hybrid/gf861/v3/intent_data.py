"""RU+EN композиционные данные и кодирование текста для IntentEncoder (gf#861 v0.3)."""

import math
import random
import re
import zlib
from dataclasses import dataclass

import torch

LABEL_NAMES = [
    "light",
    "private",
    "modern",
    "classic",
    "banColumns",
    "modernMaterials",
    "classicMaterials",
]
DATA_SEED = 861031
VAL_SEED = 861037
NGRAM_BUCKETS = 4096
NGRAM_SIZES = (3, 4, 5)
MAX_CHAR_LEN = 160
CHAR_VOCAB = (
    "\0? абвгдеёжзийклмнопрстуфхцчшщъыьэюяabcdefghijklmnopqrstuvwxyz0123456789.,;:!?-—()/%'\""
)
CHAR_TO_ID = {ch: idx for idx, ch in enumerate(CHAR_VOCAB)}
VOCAB_SIZE = len(CHAR_VOCAB)
_WORD_RE = re.compile(r"[a-zа-яё0-9]+", re.IGNORECASE)
_SPACE_RE = re.compile(r"\s+")

# Каждый пул разбит на train (индексы 0..n-3) и val (последние 2), чтобы val мерил перенос.
_RU_CLAUSES: dict[str, tuple[str, ...]] = {
    "light": (
        "нужны большие окна в гостиной",
        "хотим максимум дневного света в зале",
        "побольше естественного освещения в общей комнате",
        "светлая солнечная гостиная с широкими проёмами",
        "освещённость гостиной от 250 люкс",
        "просторные окна в гостиной шириной от 1,80 метра",
        "добавьте остекления и солнечных лучей в дневную зону",
        "яркая гостиная с широким световым фронтом",
        "сделайте зал очень светлым с крупными окнами",
        "важна сильная инсоляция гостиной и широкие створки",
        "раскройте фасад гостиной к солнцу большими проёмами",
        "не меньше двухсот пятидесяти лк света в гостиной",
        "хочу залить общую комнату дневным светом через витринные окна",
        "приоритет светлого просторного зала с оконным проёмом шире 1,8 м",
    ),
    "private": (
        "спрячьте спальни от улицы и соседей",
        "максимальная приватность спальной зоны",
        "не больше 20 видимых точек с улицы в спальни",
        "без окон спален прямо на соседний дом",
        "закройте спальни от взглядов прохожих",
        "нужно уединение в спальнях без обзора с дороги",
        "приватные спальни",
        "уберите просматриваемость спальных комнат снаружи",
        "спальная зона должна быть тихой и скрытой от проезда",
        "ограничьте видимость спален с тротуара и соседнего участка",
        "бережём личное пространство в спальнях от чужих глаз",
        "скройте ночные комнаты от соседских стен и уличных лучей",
        "минимум прямого обзора в спальные окна с улицы",
        "никаких открытых окон спальни в сторону соседнего дома",
        "обеспечьте камерность и закрытость спален от прохожих",
    ),
    "modern": (
        "хочу минимализм и современный стиль",
        "плоская или односкатная крыша в строгом облике",
        "лаконичная современная архитектура с чистой геометрией",
        "минималистичный фасад с простым силуэтом",
        "сдержанный современный коттедж с плоской кровлей",
        "современный объём с односкатной крышей",
        "современная архитектура",
        "плоская кровля",
        "односкатная крыша",
        "строгий геометричный стиль без лишних украшений",
        "актуальный минималистичный образ дома",
        "выбираем спокойный современный минимализм",
        "простая форма фасада с плоским верхом",
        "чистый современный стиль и ровная кровля",
        "близок лаконичный минимализм с односкатным верхом",
    ),
    "classic": (
        "хочу классический стиль и традиции",
        "обязательны пилястры и выразительный карниз",
        "облик традиционного особняка с карнизом и пилястрами",
        "неоклассика с симметрией и строгими пилястрами",
        "дом в духе старой усадьбы с венчающим карнизом",
        "благородные классические пропорции фасада",
        "академичный классический фасад с карнизом и пилястрами",
        "солидный традиционный вид с обязательными пилястрами",
        "предпочитаем проверенную классическую архитектуру",
        "парадный классический дом с карнизом сверху",
        "классическое направление с декоративными пилястрами",
        "хотим строгую неоклассику и заметный карниз",
    ),
    "banColumns": (
        "без пилястр и классических колонн",
        "никаких колонн и пилястр на фасаде",
        "убрать пилястры, колонны и капители",
        "отказ от классических опор и колоннады",
        "не используйте колонны, ордера и пилястры",
        "без декоративных пилястр и колонн",
        "исключите классический декор с колоннами",
        "без пилястр",
        "без колонн",
        "отказ от пилястр",
        "убрать пилястры",
        "никакой колоннады и пилястр не нужно",
        "не ставьте пилястры или античные колонны",
        "запрещены колонны и пилястры по фасаду",
    ),
    "modernMaterials": (
        "стены из бетона и металлических панелей",
        "отделка ламелями, рейками и бетоном",
        "современная штукатурка, бетон и металлокассеты",
        "фасадные панели, бетон и деревянные ламели",
        "бетонная отделка и листы металла на фасаде",
        "бетон",
        "ламели",
        "металлокассеты",
        "фасадные панели",
        "рейки и бетон",
        "металл и панели",
        "штукатурка в сочетании с бетоном и ламелями",
        "используйте металлокассеты и гладкий бетон",
        "современные материалы: бетон, ламели, панели",
        "минималистичная штукатурка и металлические кассеты",
        "отделка под бетон с вставками из ламелей и металла",
        "стены из бетона, панельной сетки и металла",
        "лаконичный фасад в бетоне и алюминиевых панелях",
    ),
    "classicMaterials": (
        "стены из штукатурки или камня",
        "облицовка натуральным или тёсаным камнем",
        "классическая штукатурка и известняк",
        "каменная отделка фасада и светлая штукатурка",
        "камень",
        "тёсаный камень",
        "известняк",
        "каменные стены",
        "тёсаный камень для стен особняка",
        "природный камень и традиционная штукатурка",
        "фасад из известняка или каменной кладки",
        "благородная штукатурка с вставками камня",
        "используйте камень и тёсаную облицовку",
        "стены в светлой классической штукатурке и камне",
        "отделка под камень или известняковую штукатурку",
        "солидный фасад из натурального камня",
    ),
    "neutral": (
        "обычный одноэтажный дом с крыльцом и садом",
        "нужен удобный вход и дорожка от калитки",
        "просто аккуратный проект для нашей семьи",
        "подберите сбалансированный вариант на этот участок",
        "учтите ориентацию участка и расположение террасы",
        "сделайте комфортную планировку с аккуратным двором",
        "ничего экстремального, просто добротный дом",
        "важен практичный фасад без лишней суеты",
    ),
}

_EN_CLAUSES: dict[str, tuple[str, ...]] = {
    "light": (
        "want bright daylight and large living room windows",
        "maximize natural sunlight in the living area",
        "at least 250 lux in the living room with wide glazing",
        "big panoramic windows over 1.8m wide for the lounge",
        "open sunny facade with generous living room glass",
        "flood the living space with daylight",
        "need ample solar light and wide openings in the hall",
        "airy bright living room with tall wide windows",
    ),
    "private": (
        "keep bedrooms hidden from the street and neighbors",
        "high privacy for the sleeping rooms",
        "no more than 20 visible street rays into bedrooms",
        "avoid bedroom windows facing the neighbor house",
        "shield sleeping areas from passersby and road views",
        "secluded quiet bedrooms with minimal outside visibility",
        "protect bedroom privacy from adjacent plots",
        "do not expose sleeping rooms to the sidewalk",
    ),
    "modern": (
        "prefer minimalist modern architecture",
        "flat or shed roof with clean geometric lines",
        "contemporary laconic facade with simple massing",
        "strict modern style with a mono-pitch or flat roof",
        "minimalist house with a sharp contemporary silhouette",
        "clean modern volume without ornament",
        "modern design with a flat roofline",
        "minimalism and contemporary geometry",
    ),
    "classic": (
        "want a classic traditional mansion look",
        "pilasters and a pronounced cornice are required",
        "neoclassical symmetry with formal pilasters",
        "heritage manor facade with cornice and pilasters",
        "classic architectural proportions and cornice trim",
        "traditional estate style with vertical pilasters",
        "academic classic facade with decorative cornice",
        "timeless classical look with required pilasters",
    ),
    "banColumns": (
        "no pilasters and no classical columns",
        "avoid columns, pilasters, and capitals",
        "remove any classical columns or colonnade",
        "forbid pilasters and ornate columns on the facade",
        "do not add columns or pilasters",
        "strictly without pilasters or classical orders",
    ),
    "modernMaterials": (
        "concrete, slats, and metal panels on the walls",
        "plaster, architectural concrete, or metal cassettes",
        "facade in concrete and timber louvers",
        "modern cladding with aluminum sheets and slats",
        "smooth concrete finish with metal panel grid",
        "minimalist stucco combined with concrete and metal",
    ),
    "classicMaterials": (
        "walls in plaster or natural stone",
        "dressed ashlar stone and classic lime plaster",
        "limestone cladding and traditional stucco",
        "natural stone walls for a classic exterior",
        "carved stone finish with light plaster",
        "stone masonry paired with classic plaster",
    ),
    "neutral": (
        "standard family home with a neat porch and garden",
        "keep the plot layout and terrace comfortable",
        "just a balanced practical facade option",
        "account for the walkway and yard orientation",
    ),
}

_RU_CONNECTORS = (", ", " и ", "; при этом ", ". Также ", " — ", "; ")
_EN_CONNECTORS = (", ", " and ", "; also ", ". Plus ", "; while ", ", with ")
_RU_FILLERS = ("", "пожалуйста, ", "для нашего дома: ", "на участке ", "хочется чтобы ")
_EN_FILLERS = ("", "please ", "for our home: ", "ideally ", "we would like ")

# Композиционные профили: (активные головы, вес).
_RECIPES: tuple[tuple[tuple[str, ...], int], ...] = (
    (("light",), 5),
    (("private",), 5),
    (("modern", "banColumns", "modernMaterials"), 5),
    (("classic", "classicMaterials"), 5),
    (("light", "private"), 3),
    (("light", "modern", "banColumns", "modernMaterials"), 3),
    (("private", "modern", "banColumns", "modernMaterials"), 3),
    (("light", "classic", "classicMaterials"), 3),
    (("private", "classic", "classicMaterials"), 3),
    (("light", "banColumns"), 2),
    (("private", "banColumns"), 2),
    (("banColumns", "modernMaterials"), 2),
    (("light", "modernMaterials"), 2),
    (("private", "modernMaterials"), 2),
    (("light", "classicMaterials"), 2),
    (("private", "classicMaterials"), 2),
    (("banColumns",), 2),
    (("modernMaterials",), 2),
    (("classicMaterials",), 2),
    (("modern",), 2),
    (("classic",), 2),
    (("light", "private", "banColumns"), 1),
    (("light", "private", "modern", "banColumns", "modernMaterials"), 2),
    (("light", "private", "classic", "classicMaterials"), 2),
    (("light", "classic"), 1),
    (("private", "classic"), 1),
    (("modern", "modernMaterials"), 2),
    (("modern", "banColumns"), 2),
    ((), 2),
)


@dataclass(frozen=True)
class Example:
    text: str
    target: tuple[float, ...]


def normalize_text(text: str) -> str:
    lowered = text.lower().replace("ё", "е")
    return _SPACE_RE.sub(" ", lowered).strip()


def _bucket_index(gram: str) -> int:
    return zlib.crc32(gram.encode("utf-8")) % NGRAM_BUCKETS


def encode_ngrams(text: str) -> torch.Tensor:
    counts: dict[int, float] = {}
    words = _WORD_RE.findall(normalize_text(text))
    for word in words:
        padded = f"<{word}>"
        end = len(padded)
        for size in NGRAM_SIZES:
            if end < size:
                continue
            for pos in range(end - size + 1):
                bucket = _bucket_index(padded[pos : pos + size])
                counts[bucket] = counts.get(bucket, 0.0) + 1.0
    vec = [0.0] * NGRAM_BUCKETS
    sq_sum = 0.0
    for bucket, raw_count in counts.items():
        val = math.log1p(raw_count)
        vec[bucket] = val
        sq_sum += val * val
    if sq_sum > 0.0:
        inv = 1.0 / math.sqrt(sq_sum)
        for bucket in counts:
            vec[bucket] *= inv
    return torch.tensor(vec, dtype=torch.float32)


def encode_chars(text: str) -> torch.Tensor:
    norm = normalize_text(text)[:MAX_CHAR_LEN]
    ids = [CHAR_TO_ID.get(ch, 1) for ch in norm]
    if len(ids) < MAX_CHAR_LEN:
        ids.extend([0] * (MAX_CHAR_LEN - len(ids)))
    return torch.tensor(ids, dtype=torch.long)


def encode_batch(texts: list[str]) -> dict[str, torch.Tensor]:
    if not texts:
        return {
            "ngrams": torch.zeros((0, NGRAM_BUCKETS), dtype=torch.float32),
            "chars": torch.zeros((0, MAX_CHAR_LEN), dtype=torch.long),
        }
    return {
        "ngrams": torch.stack([encode_ngrams(t) for t in texts]),
        "chars": torch.stack([encode_chars(t) for t in texts]),
    }


def _split_pool(pool: dict[str, tuple[str, ...]], is_val: bool) -> dict[str, tuple[str, ...]]:
    out: dict[str, tuple[str, ...]] = {}
    for key, items in pool.items():
        cut = max(1, len(items) - 2)
        out[key] = items[cut:] if is_val else items[:cut]
    return out


def _compose_text(
    rng: random.Random,
    active: tuple[str, ...],
    pools: dict[str, tuple[str, ...]],
    is_ru: bool,
) -> str:
    keys = list(active) if active else ["neutral"]
    rng.shuffle(keys)
    parts = [rng.choice(pools[key]) for key in keys]
    if active and rng.random() < 0.2:
        parts.append(rng.choice(pools["neutral"]))
        rng.shuffle(parts)
    connectors = _RU_CONNECTORS if is_ru else _EN_CONNECTORS
    fillers = _RU_FILLERS if is_ru else _EN_FILLERS
    text = rng.choice(fillers) + rng.choice(connectors).join(parts)
    if rng.random() < 0.35:
        text = text.capitalize()
    if rng.random() < 0.5:
        text += "."
    return text


def _target_vector(active: tuple[str, ...]) -> tuple[float, ...]:
    active_set = set(active)
    return tuple(1.0 if name in active_set else 0.0 for name in LABEL_NAMES)


def _generate_split(seed: int, per_weight: int, is_val: bool) -> list[Example]:
    rng = random.Random(seed)  # noqa: S311 — детерминированный генератор датасета
    ru_pool = _split_pool(_RU_CLAUSES, is_val=is_val)
    en_pool = _split_pool(_EN_CLAUSES, is_val=is_val)
    rows: list[Example] = []
    seen: set[str] = set()
    for active, weight in _RECIPES:
        target_count = weight * per_weight
        target_vec = _target_vector(active)
        added = 0
        for _ in range(target_count * 4):
            if added >= target_count:
                break
            is_ru = rng.random() < 0.68
            text = _compose_text(rng, active, ru_pool if is_ru else en_pool, is_ru)
            norm = normalize_text(text)
            if norm in seen:
                continue
            seen.add(norm)
            rows.append(Example(text=text, target=target_vec))
            added += 1
    rng.shuffle(rows)
    return rows


def build_splits(
    train_per_weight: int = 18,
    val_per_weight: int = 5,
) -> tuple[list[Example], list[Example]]:
    """Строит независимые train и val наборы RU+EN композиционных запросов."""
    train_rows = _generate_split(DATA_SEED, train_per_weight, is_val=False)
    val_rows = _generate_split(VAL_SEED, val_per_weight, is_val=True)
    # Исключаем случайное пересечение нормализованных строк между split'ами.
    train_norm = {normalize_text(r.text) for r in train_rows}
    val_rows = [r for r in val_rows if normalize_text(r.text) not in train_norm]
    if not math.isfinite(len(train_rows)) or not val_rows:
        raise ValueError("Generated empty train or validation split")
    return train_rows, val_rows
