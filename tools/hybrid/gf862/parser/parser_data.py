"""Раздельный синтетический RU-корпус и кодирование признаков для Блока 4 (gf#862)."""

import math
import random
import re
import zlib
from dataclasses import dataclass

import torch

from .schema import RoomNode, RoomType, WallSide

DATA_SEED = 862411
VAL_SEED = 862412
NGRAM_BUCKETS = 2048
NGRAM_SIZES = (3, 4, 5)
MAX_CHAR_LEN = 128
CHAR_VOCAB = "\0? абвгдеёжзийклмнопрстуфхцчшщъыьэюя0123456789.,;:!?-—()/"
CHAR_TO_ID = {ch: idx for idx, ch in enumerate(CHAR_VOCAB)}
VOCAB_SIZE = len(CHAR_VOCAB)
NODE_FEAT_DIM = len(RoomType) + len(WallSide) + 1
_WORD_RE = re.compile(r"[а-яё0-9]+", re.IGNORECASE)
_SPACE_RE = re.compile(r"\s+")

_ROOM_PHRASES: dict[RoomType, tuple[str, ...]] = {
    RoomType.LIVING: ("в общей комнате", "для зала", "по гостиной зоне"),
    RoomType.BEDROOM: ("в ночной комнате", "для спальной зоны", "по спальному блоку"),
    RoomType.KITCHEN: ("в кухонной зоне", "для кухни-столовой", "по кухне"),
    RoomType.BATH: ("в санузле", "для душевой", "по ванной комнате"),
    RoomType.ENTRY: ("в тамбуре", "у входной зоны", "для входного блока"),
    RoomType.STAIR: ("в лестничной клетке", "у марша лестницы", "для лестничного проёма"),
    RoomType.ANY: ("по всему дому", "на выбранной стене", "для всего фасада"),
}

_WALL_PHRASES: dict[WallSide, tuple[str, ...]] = {
    WallSide.FRONT: ("на лицевом фасаде", "со стороны дороги", "по передней стене"),
    WallSide.BACK: ("со стороны сада", "по тыльному фасаду", "на задней части"),
    WallSide.LEFT: ("по левому торцу", "на западной стене", "с левого бока"),
    WallSide.RIGHT: ("по правому торцу", "на восточной стене", "с правого бока"),
    WallSide.ANY: ("по периметру", "на фасадах", "для всех стен"),
}

_FEATURES_TRAIN = ("барельефы", "молдинги", "кронштейны", "обрамления", "пилоны", "фризы")
_VALID_WIDTHS = (0.8, 1.0, 1.3, 1.6, 1.9, 2.2)
_BAD_WIDTHS = (0.12, 9.8, 11.5, -0.9)
_VALID_SPACINGS = (30, 55, 75, 110, 140)
_BAD_SPACINGS = (3, 5, 850)


@dataclass(frozen=True)
class ParserExample:
    text: str
    flags: tuple[float, ...]
    link_targets: tuple[float, ...]
    primary_number: float
    node_ids: tuple[str, ...]


def normalize_text(text: str) -> str:
    return _SPACE_RE.sub(" ", text.lower().replace("ё", "е")).strip()


def _bucket(gram: str) -> int:
    return zlib.crc32(gram.encode("utf-8")) % NGRAM_BUCKETS


def encode_ngrams(text: str) -> torch.Tensor:
    counts: dict[int, float] = {}
    for word in _WORD_RE.findall(normalize_text(text)):
        padded = f"<{word}>"
        for size in NGRAM_SIZES:
            if len(padded) < size:
                continue
            for pos in range(len(padded) - size + 1):
                key = _bucket(padded[pos : pos + size])
                counts[key] = counts.get(key, 0.0) + 1.0
    vec = [0.0] * NGRAM_BUCKETS
    sq_sum = 0.0
    for key, raw in counts.items():
        val = math.log1p(raw)
        vec[key] = val
        sq_sum += val * val
    if sq_sum > 0.0:
        inv = 1.0 / math.sqrt(sq_sum)
        for key in counts:
            vec[key] *= inv
    return torch.tensor(vec, dtype=torch.float32)


def encode_chars(text: str) -> torch.Tensor:
    norm = normalize_text(text)[:MAX_CHAR_LEN]
    ids = [CHAR_TO_ID.get(ch, 1) for ch in norm]
    if len(ids) < MAX_CHAR_LEN:
        ids.extend([0] * (MAX_CHAR_LEN - len(ids)))
    return torch.tensor(ids, dtype=torch.long)


def encode_nodes(nodes: list[RoomNode]) -> torch.Tensor:
    room_list = list(RoomType)
    wall_list = list(WallSide)
    rows: list[list[float]] = []
    for node in nodes:
        row = [0.0] * NODE_FEAT_DIM
        row[room_list.index(node.room_type)] = 1.0
        row[len(room_list) + wall_list.index(node.wall_side)] = 1.0
        row[-1] = min(node.length_m / 15.0, 1.5)
        rows.append(row)
    return torch.tensor(rows, dtype=torch.float32)


def encode_example(text: str, nodes: list[RoomNode]) -> dict[str, torch.Tensor]:
    ngrams = encode_ngrams(text)
    return {
        "ngrams": ngrams,
        "clause_ngrams": ngrams,
        "chars": encode_chars(text),
        "node_feats": encode_nodes(nodes),
    }


def _pick_target(rng: random.Random, nodes: list[RoomNode]) -> tuple[int, RoomNode]:
    idx = rng.randrange(len(nodes))
    return idx, nodes[idx]


def _make_sample(rng: random.Random, nodes: list[RoomNode], kind: int) -> ParserExample:
    idx, node = _pick_target(rng, nodes)
    room_txt = rng.choice(_ROOM_PHRASES[node.room_type])
    wall_txt = rng.choice(_WALL_PHRASES[node.wall_side])
    feat = rng.choice(_FEATURES_TRAIN)
    flags = [0.0] * 8
    primary = 0.0
    if kind == 0:
        w = rng.choice(_VALID_WIDTHS)
        text = f"Требуется проём {room_txt} {wall_txt} шириной около {w:.2f} м."
        primary = w
    elif kind == 1:
        sp = rng.choice(_VALID_SPACINGS)
        text = f"Облицовка планками {wall_txt} {room_txt}, шаг планок {sp} мм."
        flags[4] = 1.0
        primary = sp / 100.0
    elif kind == 2:
        text = f"Исключить {feat} по фасаду, кроме участка {room_txt} {wall_txt}."
        flags[0] = flags[1] = 1.0
    elif kind == 3:
        text = f"Предусмотрите овально-круглое окно {room_txt} {wall_txt}."
        flags[2] = 1.0
    elif kind == 4:
        text = f"Сплошное панорамное остекление {room_txt} {wall_txt}."
        flags[3] = 1.0
    elif kind == 5:
        bad_w = rng.choice(_BAD_WIDTHS)
        text = f"Нужен гигантский или нулевой проём {room_txt} {wall_txt} {bad_w} м."
        flags[6] = flags[7] = 1.0
        primary = bad_w
    elif kind == 6:
        bad_sp = rng.choice(_BAD_SPACINGS)
        text = f"Установить рейки {wall_txt} с нереальным шагом {bad_sp} мм."
        flags[4] = flags[6] = flags[7] = 1.0
        primary = bad_sp / 100.0
    else:
        text = f"Запретить {feat} {wall_txt}, но одновременно {feat} обязательно нужны."
        flags[0] = flags[5] = flags[7] = 1.0
    link_targets = tuple(1.0 if i == idx else 0.0 for i in range(len(nodes)))
    return ParserExample(
        text=text,
        flags=tuple(flags),
        link_targets=link_targets,
        primary_number=primary,
        node_ids=tuple(n.node_id for n in nodes),
    )


def _generate(seed: int, nodes: list[RoomNode], count: int) -> list[ParserExample]:
    rng = random.Random(seed)  # noqa: S311 — детерминированный генератор корпуса
    rows = [_make_sample(rng, nodes, idx % 8) for idx in range(count)]
    rng.shuffle(rows)
    return rows


def build_splits(
    nodes: list[RoomNode],
    train_n: int = 1200,
    val_n: int = 240,
) -> tuple[list[ParserExample], list[ParserExample]]:
    """Строит раздельные train/val выборки без пересечения нормализованных текстов."""
    train_rows = _generate(DATA_SEED, nodes, train_n)
    val_rows = _generate(VAL_SEED, nodes, val_n)
    train_texts = {normalize_text(r.text) for r in train_rows}
    val_rows = [r for r in val_rows if normalize_text(r.text) not in train_texts]
    return train_rows, val_rows
