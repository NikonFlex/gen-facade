#!/usr/bin/env python3
"""Датчик gf#270: плотность окон на стену — сравнение папок листов «модель против эталона».

Запуск (ничего не пишет на диск):
    python3 tools/blind_density_probe.py ПАПКА_МОДЕЛИ ПАПКА_ЭТАЛОНА [--format json|markdown]
Самопроверка на двух временных папках валидных листов:
    python3 tools/blind_density_probe.py --selftest

Среднее число окон на стену датчик считает по длине стены (короткая/средняя/длинная), этажу
(первый/верхние) и роли стороны (входная/прочие, среди прочих задняя и торец). Стена с нулём
окон входит в знаменатель; пустая группа — None. Реализация — genfacade/metrics/blind_density.py.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

from genfacade import config
from genfacade.config import Config
from genfacade.metrics import blind_density
from genfacade.models import stub
from genfacade.schema import (
    Element,
    ElementClass,
    FacadeSheet,
    Side,
    SideFacade,
)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("model", nargs="?", type=Path, help="папка листов метода")
    ap.add_argument("reference", nargs="?", type=Path, help="папка листов эталона")
    ap.add_argument("--format", choices=("json", "markdown"), default="markdown")
    ap.add_argument("--config", action="append", type=Path, default=[], help="своя папка настроек")
    ap.add_argument("--selftest", action="store_true", help="самопроверка на временных папках")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()
    if args.model is None or args.reference is None:
        ap.error("нужны две папки листов: модель и эталон")
    cfg = config.load(*args.config)
    report = blind_density.compare_folders(args.model, args.reference, cfg)
    print(blind_density.report_json(report) if args.format == "json"
          else blind_density.report_markdown(report))
    return 0


def _sheet(cfg: Config, per_wall: int) -> FacadeSheet:
    """Одноэтажный дом из двух стен по 10 м, на каждой ровно per_wall окон."""
    spec = stub.spec_model("", cfg.models.spec)
    y = spec.floor_levels()[0]
    facades = []
    for i, (normal, entrance) in enumerate((((0.0, -1.0), True), ((0.0, 1.0), False))):
        side = Side(index=i, length_m=10.0, orientation=normal, has_entrance=entrance)
        windows = [Element(id=f"w{i}_{k}", cls=ElementClass.WINDOW, x_m=0.5 + 1.5 * k,
                           y_m=y, w_m=1.0, h_m=1.2) for k in range(per_wall)]
        facades.append(SideFacade(side=side, elements=windows))
    return FacadeSheet(spec=spec, facades=facades)


def _write(folder: Path, sheet: FacadeSheet) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "0.json").write_text(sheet.model_dump_json())


def selftest() -> int:
    """Две временные папки валидных листов: модель — по два окна на стену, эталон — по одному."""
    cfg = config.load()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _write(root / "model", _sheet(cfg, 2))
        _write(root / "reference", _sheet(cfg, 1))
        report = blind_density.compare_folders(root / "model", root / "reference", cfg)
    found = (report["model"]["total"], report["reference"]["total"], report["delta"]["total"])
    if found != (2.0, 1.0, 1.0):
        print(f"selftest: ожидали (2.0, 1.0, 1.0), получили {found}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
