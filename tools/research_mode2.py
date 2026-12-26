"""Извлечение и проверка координат/ширин наружных проёмов Режима 2 (gf#865).

    python3 tools/research_mode2.py --from-markup --write [--root PATH]
    python3 tools/research_mode2.py --from-markup --check [--root PATH]
    python3 tools/research_mode2.py --check [--root PATH]
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import os
import sys
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation
from pathlib import Path

from pydantic import BaseModel, ConfigDict, ValidationError

_REPO = Path(__file__).resolve().parents[1]
if str(_REPO) not in sys.path:  # pragma: no cover
    sys.path.insert(0, str(_REPO))

from genfacade.schema import OpeningKind, Split  # noqa: E402

MANIFEST_REL = Path("splits/manual_manifest.json")
TSV_REL = Path("docs/research/mode2-openings.tsv")
TSV_HEADER = ("id", "house", "side", "ordinal", "kind", "x_m", "width_m")
GRID_SCALE = Decimal(20)
MM_TOL = Decimal("0.001")
UM_TOL = Decimal("0.000001")


@dataclass(frozen=True)
class GroupTargets:
    total: int
    w_mm: int
    w_um: int
    x_mm: int
    x_um: int


TARGET_STATS: dict[str, GroupTargets] = {
    OpeningKind.WINDOW.value: GroupTargets(462, 440, 455, 444, 458),
    OpeningKind.DOOR.value: GroupTargets(50, 45, 49, 48, 50),
    OpeningKind.ENTRANCE.value: GroupTargets(65, 61, 62, 62, 65),
    "all": GroupTargets(577, 546, 566, 554, 573),
}


class ManualHouseEntry(BaseModel):
    model_config = ConfigDict(extra="ignore")
    split: Split
    sha256: str


class ManualManifest(BaseModel):
    model_config = ConfigDict(extra="ignore")
    houses: dict[str, ManualHouseEntry]


def read_tsv_rows(path: Path) -> tuple[list[str], list[list[str]]]:
    """Читает TSV буквально (без экранирования кавычек) и возвращает шапку и строки."""
    buf = io.StringIO(path.read_text(encoding="utf-8"))
    parsed = list(csv.reader(buf, delimiter="\t", quoting=csv.QUOTE_NONE))
    if not parsed or not parsed[0]:
        raise ValueError(f"{path.name}: пустая шапка TSV")
    return parsed[0], parsed[1:]


def write_bytes_atomic(path: Path, data: bytes) -> None:
    """Атомарная запись через временный файл в том же каталоге."""
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(tmp_name, path)
    except OSError:  # pragma: no cover
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def parse_cli(
    parser: argparse.ArgumentParser,
    argv: list[str] | None,
) -> tuple[argparse.Namespace | None, int]:
    """Разбирает аргументы CLI и переводит SystemExit в код возврата."""
    try:
        return parser.parse_args(argv), 0
    except SystemExit as exc:
        return None, int(exc.code) if isinstance(exc.code, int) else 2


def _parse_decimal(raw: str, field: str, positive: bool = False) -> Decimal:
    try:
        value = Decimal(raw)
    except InvalidOperation as exc:
        raise ValueError(f"некорректное число {field}={raw!r}") from exc
    if not value.is_finite():
        raise ValueError(f"неконечное число {field}={raw!r}")
    if positive and value <= 0:
        raise ValueError(f"неположительная величина {field}={raw!r}")
    return value


def _is_off_grid(value: Decimal, scaled_eps: Decimal) -> bool:
    scaled = value * GRID_SCALE
    nearest = scaled.to_integral_value(rounding=ROUND_HALF_EVEN)
    return abs(scaled - nearest) > scaled_eps


def measure_openings(
    rows: Sequence[Mapping[str, str]],
    epsilon_m: Decimal,
) -> dict[str, dict[str, int]]:
    """Считает total, width_off, x_off для window, door, entrance и all."""
    if not epsilon_m.is_finite() or epsilon_m < 0:
        raise ValueError(f"некорректный допуск epsilon_m={epsilon_m!r}")
    scaled_eps = epsilon_m * GRID_SCALE
    groups = [k.value for k in OpeningKind] + ["all"]
    result = {name: {"total": 0, "width_off": 0, "x_off": 0} for name in groups}
    for row in rows:
        kind = OpeningKind(row["kind"])
        x_off = int(_is_off_grid(_parse_decimal(row["x_m"], "x_m"), scaled_eps))
        w_off = int(_is_off_grid(_parse_decimal(row["width_m"], "width_m", True), scaled_eps))
        for bucket in (result[kind.value], result["all"]):
            bucket["total"] += 1
            bucket["x_off"] += x_off
            bucket["width_off"] += w_off
    if any(stats["total"] == 0 for stats in result.values()):
        raise ValueError("пустая группа проёмов при расчёте Режима 2")
    return result


def _extract_house_rows(house_id: str, entry: ManualHouseEntry, ctx: tuple) -> list[list[str]]:
    root, rules, manual = ctx
    matches = sorted((root / "markup").glob(f"*/{house_id}.toml"))
    if len(matches) != 1:
        raise ValueError(f"ожидался один TOML для {house_id}, найдено {len(matches)}")
    path = matches[0]
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != entry.sha256:
        raise ValueError(f"SHA-256 не совпал для {path.name}: {digest} != {entry.sha256}")
    sample, _ = manual.house(manual.read(path), rules)
    out: list[list[str]] = []
    for side in sample.plan.sides:
        for ordinal, opening in enumerate(side.openings, 1):
            if opening.external:
                row_id = f"{house_id}-{side.index}-{ordinal}"
                out.append([
                    row_id, house_id, str(side.index), str(ordinal),
                    opening.kind.value, repr(opening.x_m), repr(opening.width_m),
                ])
    return out


def build_tsv_bytes(root: Path) -> bytes:
    """Пересобирает байты docs/research/mode2-openings.tsv из типизированного манифеста."""
    from genfacade import config
    from genfacade.datasets import manual

    raw = (root / MANIFEST_REL).read_text(encoding="utf-8")
    manifest = ManualManifest.model_validate_json(raw)
    rules = config.load().data.manual
    ctx = (root, rules, manual)
    lines = ["\t".join(TSV_HEADER)]
    for house_id in sorted(manifest.houses):
        entry = manifest.houses[house_id]
        if entry.split is Split.TRAIN:
            lines.extend("\t".join(r) for r in _extract_house_rows(house_id, entry, ctx))
    return ("\n".join(lines) + "\n").encode("utf-8")


def _rows_from_text(text: str, label: str) -> list[dict[str, str]]:
    parsed = list(csv.reader(io.StringIO(text), delimiter="\t", quoting=csv.QUOTE_NONE))
    if not parsed or tuple(parsed[0]) != TSV_HEADER:
        raise ValueError(f"неверная шапка {label}")
    header = parsed[0]
    return [dict(zip(header, raw, strict=True)) for raw in parsed[1:]]


def check_counts(rows: Sequence[Mapping[str, str]]) -> None:
    """Сверяет контрольные счётчики Режима 2 при допусках 1 мм и 1 мкм."""
    mm = measure_openings(rows, MM_TOL)
    um = measure_openings(rows, UM_TOL)
    for group, target in TARGET_STATS.items():
        actual = GroupTargets(
            mm[group]["total"], mm[group]["width_off"], um[group]["width_off"],
            mm[group]["x_off"], um[group]["x_off"],
        )
        if actual != target:
            raise ValueError(f"счётчики {group}: получено {actual}, ожидалось {target}")


def verify_tsv_file(path: Path) -> int:
    """Проверяет содержимое mode2-openings.tsv и возвращает число строк."""
    rows = _rows_from_text(path.read_text(encoding="utf-8"), path.name)
    check_counts(rows)
    return len(rows)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Проёмы Режима 2 (gf#865)")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write", action="store_true")
    parser.add_argument("--from-markup", action="store_true")
    parser.add_argument("--root", type=Path, default=_REPO)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Точка входа CLI: 0 — успех, 1 — ошибка данных, 2 — неверные аргументы."""
    parser = _build_parser()
    args, code = parse_cli(parser, argv)
    if args is None:
        return code
    if args.write and not args.from_markup:
        print("gf865 mode2: --write требует --from-markup", file=sys.stderr)
        return 2
    target = args.root / TSV_REL
    try:
        rebuilt = build_tsv_bytes(args.root) if args.from_markup else None
        if args.write:
            candidate = _rows_from_text((rebuilt or b"").decode("utf-8"), TSV_REL.as_posix())
            check_counts(candidate)
            write_bytes_atomic(target, rebuilt or b"")
        elif rebuilt is not None and target.read_bytes() != rebuilt:
            raise ValueError(f"TSV расходится с разметкой: {TSV_REL.as_posix()}")
        verify_tsv_file(target)
    except (OSError, ValueError, KeyError, ValidationError) as exc:
        print(f"gf865 mode2: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
