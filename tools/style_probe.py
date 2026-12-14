#!/usr/bin/env python3
"""Датчик стилей и видов кровли (gf#399, gf#452).

Считает на синтетике, размеченных домах (`markup/`) и карточках строим.дом.рф:
1) долю синтетических домов, чьё сочетание `(стиль, стена, крыша)` и `(стиль, стена, крыша, кровля)`
   встречается у реальных проектов строим.дом.рф того же стиля (не меньше `MIN_COUNT` раз);
2) распределение видов кровли: синтетика / настоящие дома (`markup/`) / каталог строим.дом.рф.

    python3 tools/style_probe.py [--n 500] [--cards data/stroim/cards]
"""

import argparse
import json
import random
import sys
import tomllib
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from genfacade.config import load  # noqa: E402
from genfacade.datasets.synthetic import house, sizes  # noqa: E402
from genfacade.schema import PaletteRole, RoofKind  # noqa: E402

MIN_COUNT = 3
# Справочники строим.дом.рф `/api/v1/catalogs` (проверено 08.12.2026)
STYLE_MAP = {
    1: "classic", 3: "classic", 4: "classic",
    10: "modern", 8: "modern", 9: "scandinavian",
    7: "barnhouse", 5: "chalet", 2: "russian",
}
ROOF_TYPE_MAP = {1: "flat", 2: "shed", 3: "gable", 4: "hip"}
FACADE_MAP = {
    1: "wood", 7: "wood", 3: "siding", 4: "stone", 5: "stone",
    6: "plaster", 11: "plaster", 8: "brick", 9: "brick", 10: "metal", 12: "metal",
}
ROOF_MAT_MAP = {
    1: "metal_tile", 3: "profiled_sheet", 11: "profiled_sheet", 5: "shingle_roof",
    2: "metal_roof", 18: "metal_roof", 28: "metal_roof", 29: "metal_roof",
    30: "metal_roof", 31: "metal_roof", 32: "metal_roof", 33: "metal_roof",
    66: "ondulin", 4: "tile_roof", 17: "tile_roof", 25: "tile_roof", 26: "tile_roof",
}
KIND_FAMILY = {
    "brick": "brick", "brick_1_5": "brick", "brick_long": "brick", "clinker": "brick",
    "plaster": "plaster", "wood": "wood", "log": "wood", "blockhouse": "wood",
    "imitation_timber": "wood", "board_batten": "wood", "board_batten_narrow": "wood",
    "siding": "siding", "siding_narrow": "siding",
    "siding_wide": "siding", "siding_dutch": "siding",
    "stone": "stone", "ashlar": "stone",
    "metal": "metal", "profiled_sheet": "metal", "metal_roof": "metal",
}


def load_catalog(cards_dir: Path) -> tuple[dict[str, Counter], Counter]:
    """Счёт реальных сочетаний `(стена, крыша, кровля)` по стилю и видов кровли по карточкам."""
    combos: dict[str, Counter] = defaultdict(Counter)
    roofs: Counter = Counter()
    for path in sorted(cards_dir.glob("*.json")):
        real = json.loads(path.read_text()).get("payload", {}).get("realization", {})
        style = STYLE_MAP.get(real.get("architecturalStyle"))
        rkind = ROOF_TYPE_MAP.get(real.get("roofType"))
        wall = FACADE_MAP.get(real.get("facadeMaterial"))
        rmat = ROOF_MAT_MAP.get(real.get("roofMaterial"),
                                "flat_membrane" if rkind == RoofKind.FLAT else "other")
        if style and rkind and wall:
            combos[style][(wall, rkind, rmat)] += 1
            roofs[rmat] += 1
    return combos, roofs


def load_markup_roofs(markup_dir: Path) -> Counter:
    """Виды кровли размеченных реальных домов (`markup/*/*.toml`)."""
    counts: Counter = Counter()
    for path in sorted(markup_dir.rglob("*.toml")):
        data = tomllib.loads(path.read_text())
        if data.get("roof_kind") != RoofKind.FLAT:
            counts[data.get("roof_material") or "unset"] += 1
    return counts


def fmt_shares(counts: Counter, top: int = 7) -> str:
    total = sum(counts.values()) or 1
    return ", ".join(f"{k} {v / total:.1%}" for k, v in counts.most_common(top))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--n", type=int, default=500)
    parser.add_argument("--cards", type=Path, default=Path("data/stroim/cards"))
    parser.add_argument("--markup", type=Path, default=Path("markup"))
    args = parser.parse_args()

    cfg = load()
    combos, cat_roofs = load_catalog(args.cards)
    valid_full = {st: {k for k, v in c.items() if v >= MIN_COUNT} for st, c in combos.items()}
    valid_mr = {st: {(k[0], k[1]) for k, v in c.items() if v >= MIN_COUNT}
                for st, c in combos.items()}

    hit_mr = hit_full = 0
    syn_roofs: Counter = Counter()
    by_style: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
    for seed in range(args.n):
        rng = random.Random(f"house/{seed}")  # noqa: S311 — не криптография
        spec, _ = house.house(rng, cfg, sizes.pick(seed, cfg.synthetic))
        mats = {m.id: m.kind for m in spec.materials}
        wall = KIND_FAMILY.get(mats[PaletteRole.MAIN], mats[PaletteRole.MAIN])
        rkind = spec.roof.kind.value
        rmat = "flat_membrane" if rkind == RoofKind.FLAT else mats[PaletteRole.ROOF]
        syn_roofs[mats[PaletteRole.ROOF]] += 1
        row = by_style[spec.style]
        row[0] += 1
        if (wall, rkind) in valid_mr.get(spec.style, set()):
            hit_mr += 1
            row[1] += 1
        if (wall, rkind, rmat) in valid_full.get(spec.style, set()):
            hit_full += 1
            row[2] += 1

    print(f"Синтетика (n={args.n}):")
    print(f"  (стиль, стена, крыша) в строим.дом.рф (>={MIN_COUNT}):         "
          f"{hit_mr}/{args.n} = {hit_mr / args.n:.1%}")
    print(f"  (стиль, стена, крыша, кровля) в строим.дом.рф (>={MIN_COUNT}): "
          f"{hit_full}/{args.n} = {hit_full / args.n:.1%}")
    for st, (n, h1, h2) in sorted(by_style.items()):
        print(f"    {st:14s}: n={n:3d}  стена+крыша={h1 / n:5.1%}  +кровля={h2 / n:5.1%}")
    print("\nВиды кровли:")
    print(f"  синтетика:       {fmt_shares(syn_roofs)}")
    print(f"  разметка (скат): {fmt_shares(load_markup_roofs(args.markup))}")
    print(f"  каталог строим:  {fmt_shares(cat_roofs)}")


if __name__ == "__main__":
    main()
