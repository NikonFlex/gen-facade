"""Извлечение и проверка координат/ширин наружных проёмов Режима 2 (gf#865).

    python3 tools/research_mode2.py --from-markup --write [--root PATH]
    python3 tools/research_mode2.py --from-markup --check [--root PATH]
    python3 tools/research_mode2.py --check [--root PATH]
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from collections.abc import Mapping, Sequence
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # pragma: no cover
    sys.path.insert(0, str(ROOT))

from genfacade.schema import OpeningKind, Split  # noqa: E402

MANIFEST_REL = Path("splits/manual_manifest.json")
TSV_REL = Path("docs/research/mode2-openings.tsv")
HEADER = ["id", "house", "side", "ordinal", "kind", "x_m", "width_m"]
GRID_DIV = Decimal(20)
EPS_MM = Decimal("0.001")
EPS_UM = Decimal("0.000001")
EXPECTED_COUNTS = {
    OpeningKind.WINDOW.value: (462, 440, 455, 444, 458),
    OpeningKind.DOOR.value: (50, 45, 49, 48, 50),
    OpeningKind.ENTRANCE.value: (65, 61, 62, 62, 65),
    "all": (577, 546, 566, 554, 573),
}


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
    scaled = value * GRID_DIV
    nearest = scaled.to_integral_value(rounding=ROUND_HALF_EVEN)
    return abs(scaled - nearest) > scaled_eps


def measure_openings(
    rows: Sequence[Mapping[str, str]],
    epsilon_m: Decimal,
) -> dict[str, dict[str, int]]:
    """Считает total, width_off, x_off для window, door, entrance и all."""
    if not epsilon_m.is_finite() or epsilon_m < 0:
        raise ValueError(f"некорректный допуск epsilon_m={epsilon_m!r}")
    scaled_eps = epsilon_m * GRID_DIV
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


def _extract_house_rows(house_id: str, entry: Mapping[str, str], ctx: tuple) -> list[list[str]]:
    root, rules, manual = ctx
    matches = sorted((root / "markup").glob(f"*/{house_id}.toml"))
    if len(matches) != 1:
        raise ValueError(f"ожидался один TOML для {house_id}, найдено {len(matches)}")
    path = matches[0]
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != entry["sha256"]:
        raise ValueError(f"SHA-256 не совпал для {path.name}: {digest} != {entry['sha256']}")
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
    """Пересобирает байты docs/research/mode2-openings.tsv из manual_manifest.json и TOML."""
    from genfacade import config
    from genfacade.datasets import manual

    manifest = json.loads((root / MANIFEST_REL).read_text(encoding="utf-8"))
    rules = config.load().data.manual
    ctx = (root, rules, manual)
    lines = ["\t".join(HEADER)]
    for house_id in sorted(manifest["houses"]):
        entry = manifest["houses"][house_id]
        if Split(entry["split"]) is Split.TRAIN:
            lines.extend("\t".join(r) for r in _extract_house_rows(house_id, entry, ctx))
    return ("\n".join(lines) + "\n").encode("utf-8")


def _load_tsv_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle, delimiter="\t", quoting=csv.QUOTE_NONE)
        header = next(reader, None)
        if header != HEADER:
            raise ValueError(f"неверная шапка {path}: {header!r}")
        rows = [dict(zip(header, raw, strict=True)) for raw in reader]
    return rows


def _check_counts(rows: Sequence[Mapping[str, str]]) -> None:
    mm = measure_openings(rows, EPS_MM)
    um = measure_openings(rows, EPS_UM)
    for group, expected in EXPECTED_COUNTS.items():
        actual = (
            mm[group]["total"], mm[group]["width_off"], um[group]["width_off"],
            mm[group]["x_off"], um[group]["x_off"],
        )
        if actual != expected:
            raise ValueError(f"счётчики {group}: получено {actual}, ожидалось {expected}")


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Проёмы Режима 2 (gf#865)")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write", action="store_true")
    parser.add_argument("--from-markup", action="store_true")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    if args.write and not args.from_markup:
        parser.error("--write требует --from-markup")
    return args


def main(argv: list[str] | None = None) -> int:
    """Точка входа CLI: 0 — успех, 1 — ошибка данных, 2 — неверные аргументы."""
    try:
        args = _parse_args(argv)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 2
    target = args.root / TSV_REL
    try:
        rebuilt = build_tsv_bytes(args.root) if args.from_markup else None
        if args.write:
            target.write_bytes(rebuilt or b"")
        elif rebuilt is not None and target.read_bytes() != rebuilt:
            raise ValueError(f"TSV расходится с разметкой: {TSV_REL.as_posix()}")
        _check_counts(_load_tsv_rows(target))
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        print(f"gf865 mode2: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
