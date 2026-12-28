"""Отдельный прогон без изменения весов. Исходные результаты не перезаписываются."""

import sys
from pathlib import Path
from shutil import copyfile

from guard import adjust
from rerun import main

if __name__ == "__main__":
    seed = int(sys.argv[1])
    target = Path(f"outputs/gf934/v2-{seed}")
    target.mkdir(parents=True)
    for name in ("fit.json", "axes.pt", "balanced.lume", "real.lume"):
        copyfile(Path(sys.argv[2]) / target / name, target / name)
    main(seed, adjust)
