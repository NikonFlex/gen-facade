"""411000 служит только внешней проверкой. Не выделяем из неё новую обучающую часть."""
from pathlib import Path

from genfacade.datasets import store
from genfacade.schema import Source, Split
from tools.hybrid.fresh.arch37 import split
from tools.hybrid.fresh.corpus33.release import read
from tools.hybrid.fresh.corpus36 import build


def encode(base):
    raw, site = base/"raw", base/"external"
    site.mkdir()
    rows, results, rejected = build.process(raw, site, read(raw/"rows.json"))
    if rejected or len(rows) != 48:
        raise ValueError(rejected)
    points = {k: [(round(x*1e6), round(y*1e6)) for x, y in r[0].plan.outline]
              for k, r in results.items()}
    for kind in sorted({r["outline"] for r in rows}):
        group = [r for r in rows if r["outline"] == kind]
        print(kind, [(r["id"], r["floors"]) for r in group], list(split._groups(group)))
        try:
            print("pair", split._pair(group, points))
        except ValueError as exc:
            print(kind, str(exc))
    for sample, *_ in results.values():
        sample.split = Split.VAL
        store.write(sample, site)
    store.write_manifest(site, Source.SYNTHETIC)
    if len(store.ids(site, Source.SYNTHETIC)) != 48:
        raise ValueError("неполная внешняя серия")


if __name__ == "__main__":
    encode(Path("outputs/fresh"))
