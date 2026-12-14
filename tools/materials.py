"""Сборка PBR-таблицы для автономной смотрелки и старых записей house3d."""

import argparse
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))

from genfacade.config import load  # noqa: E402

TARGET = ROOT / "genfacade/viewer/static/gen/materials.js"


def generate(path: Path, *, write: bool = False) -> bool:
    data = json.dumps(load().library.pbr(), indent=2, sort_keys=True)
    source = f"// python3 tools/materials.py --write\nexport const materials = {data};\n"
    if write:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source)
    return path.is_file() and path.read_text() == source


def selftest() -> int:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "materials.js"
        generate(path, write=True)
        if not generate(path):
            return 1
        path.write_text(path.read_text() + "// stale")
        return int(generate(path))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        sys.exit(selftest())
    if not generate(TARGET, write=args.write):
        sys.exit("Обновите материалы командой python3 tools/materials.py --write")
