"""Split-безопасная загрузка manual/train (50 train / 17 eval) и искажения (gf#862 Блок 5)."""

import copy
import hashlib
import json
import random
import re
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

_SPLIT_RE = re.compile(r'"split"\s*:\s*"([^"]+)"')
TRAIN_SLICE_SIZE = 50


class OpeningKind(StrEnum):
    WINDOW = "window"
    DOOR = "door"


class SplitKind(StrEnum):
    TRAIN = "train"


class DistortionFamily(StrEnum):
    PIER_COLLISION = "pier_collision"
    HORIZONTAL_CLUMP = "horizontal_clump"
    WIDTH_MISMATCH = "width_mismatch"
    SILL_DRIFT = "sill_drift"
    HEAD_DRIFT = "head_drift"


TRAIN_FAMILIES = (
    DistortionFamily.PIER_COLLISION,
    DistortionFamily.HORIZONTAL_CLUMP,
    DistortionFamily.WIDTH_MISMATCH,
    DistortionFamily.SILL_DRIFT,
)
HELDOUT_FAMILY = DistortionFamily.HEAD_DRIFT


@dataclass(frozen=True)
class OpeningGeom:
    opening_id: str
    cls: str
    x_m: float
    y_m: float
    w_m: float
    h_m: float
    floor: int


@dataclass(frozen=True)
class WallGeom:
    index: int
    length_m: float
    height_m: float
    openings: list[OpeningGeom]


@dataclass(frozen=True)
class FacadeGeom:
    house_id: str
    floors: int
    eaves_m: float
    plinth_m: float
    walls: list[WallGeom]


def _check_split_before_parse(raw_text: str, path: Path) -> str:
    match = _SPLIT_RE.search(raw_text)
    label = match.group(1) if match else "unknown"
    if label != SplitKind.TRAIN:
        raise ValueError(f"Refusing non-train split={label!r} for {path.name}")
    return label


def load_train_sample(path: Path) -> FacadeGeom:
    """Читает ТОЛЬКО manual/train: метка split проверяется строго до json.loads."""
    raw = path.read_text(encoding="utf-8")
    _check_split_before_parse(raw, path)
    doc = json.loads(raw)
    if doc.get("split") != SplitKind.TRAIN:
        raise ValueError(f"Unexpected parsed split for {path.name}")
    sheet = doc["sheet"]
    spec = sheet["spec"]
    eaves = float(spec.get("eaves_m") or 3.2)
    plinth = float(spec.get("plinth_m") or 0.4)
    floors = int(spec.get("floors") or 1)
    walls: list[WallGeom] = []
    for fac in sheet["facades"]:
        side = fac["side"]
        length = float(side["length_m"])
        openings = [
            OpeningGeom(
                opening_id=str(el["id"]),
                cls=str(el["cls"]),
                x_m=float(el["x_m"]),
                y_m=float(el["y_m"]),
                w_m=float(el["w_m"]),
                h_m=float(el["h_m"]),
                floor=int(el.get("floor") or 1),
            )
            for el in fac["elements"]
            if el.get("cls") in (OpeningKind.WINDOW, OpeningKind.DOOR)
        ]
        walls.append(WallGeom(int(side["index"]), length, eaves, openings))
    return FacadeGeom(str(doc["id"]), floors, eaves, plinth, walls)


def list_manual_train_split(manual_dir: Path) -> tuple[list[Path], list[Path]]:
    """Делит 67 manual/train sorted по имени: первые 50 train, последние 17 eval."""
    train_paths: list[Path] = []
    for path in sorted(manual_dir.glob("*.json")):
        raw = path.read_text(encoding="utf-8")
        match = _SPLIT_RE.search(raw)
        if match is not None and match.group(1) == SplitKind.TRAIN:
            train_paths.append(path)
    if len(train_paths) <= TRAIN_SLICE_SIZE:
        raise ValueError(
            f"Expected > {TRAIN_SLICE_SIZE} manual/train files, got {len(train_paths)}"
        )
    return train_paths[:TRAIN_SLICE_SIZE], train_paths[TRAIN_SLICE_SIZE:]


def write_split_manifest(
    train_paths: list[Path],
    eval_paths: list[Path],
    out_dir: Path,
) -> tuple[Path, str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "rule": (
            "manual/train sorted by filename: first 50 train, remaining 17 eval; test never loaded"
        ),
        "train_count": len(train_paths),
        "eval_count": len(eval_paths),
        "train_files": [p.name for p in train_paths],
        "eval_files": [p.name for p in eval_paths],
    }
    path = out_dir / "split_manifest.json"
    text = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    path.write_text(text, encoding="utf-8")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    (out_dir / "split_manifest.sha256").write_text(f"{digest}  {path.name}\n", encoding="utf-8")
    return path, digest


def _clone(geom: FacadeGeom) -> FacadeGeom:
    return copy.deepcopy(geom)


def _window_wall(geom: FacadeGeom, rng: random.Random, min_wins: int) -> WallGeom | None:
    eligible = [
        w
        for w in geom.walls
        if sum(1 for o in w.openings if o.cls == OpeningKind.WINDOW) >= min_wins
    ]
    if not eligible:
        return None
    return rng.choice(eligible)


def _distort_collision(wall: WallGeom, rng: random.Random) -> None:
    wins = [i for i, o in enumerate(wall.openings) if o.cls == OpeningKind.WINDOW]
    if len(wins) >= 2:
        a, b = wall.openings[wins[0]], wall.openings[wins[1]]
        new_x = a.x_m + a.w_m + rng.uniform(-0.15, 0.08)
        wall.openings[wins[1]] = OpeningGeom(
            b.opening_id, b.cls, new_x, b.y_m, b.w_m, b.h_m, b.floor
        )


def _distort_clump(wall: WallGeom) -> None:
    cursor = 0.25
    for idx, o in enumerate(wall.openings):
        if o.cls != OpeningKind.WINDOW:
            continue
        wall.openings[idx] = OpeningGeom(o.opening_id, o.cls, cursor, o.y_m, o.w_m, o.h_m, o.floor)
        cursor += o.w_m + 0.12


def _distort_width(wall: WallGeom, rng: random.Random) -> None:
    wins = [i for i, o in enumerate(wall.openings) if o.cls == OpeningKind.WINDOW]
    if wins:
        i = rng.choice(wins)
        o = wall.openings[i]
        scale = rng.choice((0.42, 1.72))
        wall.openings[i] = OpeningGeom(
            o.opening_id, o.cls, o.x_m, o.y_m, round(o.w_m * scale, 3), o.h_m, o.floor
        )


def _distort_sill(wall: WallGeom, rng: random.Random) -> None:
    wins = [i for i, o in enumerate(wall.openings) if o.cls == OpeningKind.WINDOW]
    if wins:
        i = rng.choice(wins)
        o = wall.openings[i]
        head = o.y_m + o.h_m
        delta = rng.choice((-1.0, 1.0)) * rng.uniform(0.28, 0.52)
        new_y = max(0.05, min(head - 0.45, o.y_m + delta))
        wall.openings[i] = OpeningGeom(
            o.opening_id, o.cls, o.x_m, round(new_y, 3), o.w_m, round(head - new_y, 3), o.floor
        )


def _distort_head(wall: WallGeom, rng: random.Random) -> None:
    # Удержанное семейство HEAD_DRIFT: меняет верхнюю линию окна (y_m + h_m).
    wins = [i for i, o in enumerate(wall.openings) if o.cls == OpeningKind.WINDOW]
    if wins:
        i = rng.choice(wins)
        o = wall.openings[i]
        delta = rng.choice((-1.0, 1.0)) * rng.uniform(0.24, 0.48)
        new_h = max(0.45, min(wall.height_m - o.y_m - 0.05, o.h_m + delta))
        if abs(new_h - o.h_m) < 0.16:
            new_h = max(0.45, o.h_m - 0.28)
        wall.openings[i] = OpeningGeom(
            o.opening_id, o.cls, o.x_m, o.y_m, o.w_m, round(new_h, 3), o.floor
        )


def apply_distortion(geom: FacadeGeom, family: DistortionFamily, seed: int) -> FacadeGeom:
    """Применяет одно семейство синтетического искажения, не мутируя исходный фасад."""
    rng = random.Random(f"gf862-dist/{geom.house_id}/{family.value}/{seed}")  # noqa: S311
    out = _clone(geom)
    min_wins = (
        2 if family in (DistortionFamily.PIER_COLLISION, DistortionFamily.HORIZONTAL_CLUMP) else 1
    )
    wall = _window_wall(out, rng, min_wins) or out.walls[0]
    if family is DistortionFamily.PIER_COLLISION:
        _distort_collision(wall, rng)
    elif family is DistortionFamily.HORIZONTAL_CLUMP:
        _distort_clump(wall)
    elif family is DistortionFamily.WIDTH_MISMATCH:
        _distort_width(wall, rng)
    elif family is DistortionFamily.SILL_DRIFT:
        _distort_sill(wall, rng)
    else:
        _distort_head(wall, rng)
    return out
