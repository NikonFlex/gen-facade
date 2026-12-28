"""У наклонного и горизонтального стекла контролируем вырез по проекции сверху."""

import csv
import sys
from pathlib import Path

import numpy as np
from coverage import meshes, projected


def areas(path):
    parts = [(c, p) for layer, c, p in meshes(path) if layer == "roof"]

    def horizontal(vertices):
        return projected(vertices[:, [0, 2]].reshape(-1, 3, 2))

    sheets = horizontal(np.vstack([p for c, p in parts if c == "roof"]))
    lining = [p for c, p in parts if c == "detail"]
    for c, p in parts:
        if c != "glass" or np.ptp(p[:, [0, 2]], axis=0).min() < 0.10:
            continue
        glass = horizontal(p).buffer(-0.03)
        if glass.is_empty:
            raise ValueError(path)
        behind = horizontal(np.vstack(lining)).intersection(glass).area if lining else 0
        yield [round(v, 5) for v in (glass.area, glass.intersection(sheets).area, behind)]


if __name__ == "__main__":
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(["slot", "glass_m2", "roof_m2", "lining_m2"])
    for k in [*range(1, 101), 501, 502, 503]:
        path = Path(sys.argv[1]) / f"{k}-mesh.glb"
        for row in areas(path):
            out.writerow([k, *row])
