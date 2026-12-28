"""Обмеры для realistic. Сначала проверяется доверенный список, затем только TRAIN."""

import csv
import json
from hashlib import sha256
from pathlib import Path
from typing import NamedTuple

from lume.contracts import RoofKind
from lume.data.records import Split

_IDS = "ec9b4e3807a9486defc578373891d68ac9828b7cec537839e655ffdc14dc65e1"
PROFILE = Path(__file__).with_name("train59.json")


class Measurement(NamedTuple):
    width: float
    depth: float
    floors: int
    roof: RoofKind
    vertices: int


def measure(audit: Path, manual: Path) -> bytes:
    with audit.open() as stream:
        ids = [
            r["id"]
            for r in csv.DictReader(stream)
            if r["split"] == Split.TRAIN and r["used"] == "1"
        ]
    if sha256("\n".join(ids).encode()).hexdigest() != _IDS:
        raise ValueError("Изменился реестр 59 TRAIN")
    rows = []
    for key in ids:
        path = manual / f"{key}.json"
        if path.is_symlink():
            raise ValueError(f"Ссылка вместо обмера {key}")
        raw = json.loads(path.read_bytes())
        if raw["split"] != Split.TRAIN or raw["id"] != key:
            raise ValueError(f"Противоречие заголовку TRAIN {key}")
        outline = raw["plan"]["outline"]
        width, depth = sorted(
            (round(max(d) - min(d), 1) for d in zip(*outline, strict=True)), reverse=True
        )
        spec = raw["sheet"]["spec"]
        rows.append(
            Measurement(width, depth, spec["floors"], RoofKind(spec["roof"]["kind"]), len(outline))
        )
    return ("[\n" + ",\n".join(json.dumps(row) for row in rows) + "\n]\n").encode()


DIGEST = "4baaf7672bad3fbd573fa49f269b8e827799adb827bba726af0cbe3d1be107a0"


def measurements() -> tuple[Measurement, ...]:
    raw = PROFILE.read_bytes()
    if sha256(raw).hexdigest() != DIGEST:
        raise ValueError("Повреждён профиль TRAIN")
    return tuple(Measurement(w, d, n, RoofKind(k), v) for w, d, n, k, v in json.loads(raw))
