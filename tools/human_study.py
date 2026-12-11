#!/usr/bin/env python3
"""Опыт с оценками людей (gf#389): собрать слепой набор 2AFC и разобрать голоса.

    python3 tools/human_study.py build --realtest outputs/real --out outputs/study
    python3 tools/human_study.py analyze --study outputs/study --metrics <metrics.json>

build рисует листы realtest под непрозрачными именами, строит пары одного дома, контроль
внимания (reference против random) и повторы; тайна «какой лист чей» остаётся в manifest.json.
analyze считает качество оценщиков, рейтинг Bradley–Terry с ничьими, α Криппендорфа, Спирмена
и ROC-AUC против автоматических метрик; пишет report.json и summary.md в папку опыта.

Параметры набора — config/metrics.toml, раздел [human_study]; флаги их перекрывают.
"""

import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from genfacade import config  # noqa: E402
from genfacade.metrics import human_study  # noqa: E402
from genfacade.schema import Mode  # noqa: E402


def _settings(args: argparse.Namespace, cfg: config.Config):
    """Параметры набора: из конфига, флаги перекрывают (None — взять из конфига)."""
    found = human_study.options(cfg)
    return found.model_copy(update={
        "houses": found.houses if args.houses is None else args.houses,
        "pairs_per_rater": (found.pairs_per_rater if args.pairs is None else args.pairs),
        "seed": found.seed if args.seed is None else args.seed,
        "mode": args.mode,
    })


def build(args: argparse.Namespace) -> int:
    cfg = config.load()
    settings = _settings(args, cfg)
    human_study.build_study(args.realtest, args.out, cfg, settings)
    names = human_study.houses(human_study.rows(args.realtest, settings.mode), settings.houses)
    print(f"набор: {args.out} — домов {len(names)}, пар на оценщика {settings.pairs_per_rater}")
    return 0


def analyze(args: argparse.Namespace) -> int:
    cfg = config.load()
    report = human_study.analyze_study(args.study, cfg, args.metrics, args.bootstrap)
    print(human_study.summary(report))
    print(f"отчёт: {args.study / human_study.REPORT}")
    print(f"сводка: {args.study / human_study.SUMMARY}")
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="human_study", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    make = sub.add_parser("build", help="слепой набор листов и пары 2AFC")
    make.add_argument("--realtest", type=Path, required=True,
                      help="папка `genfacade realtest` со строками и reference")
    make.add_argument("--out", type=Path, required=True, help="папка опыта")
    make.add_argument("--houses", type=int, help="домов в наборе (по умолчанию из конфига)")
    make.add_argument("--pairs", type=int, help="пар на оценщика (по умолчанию из конфига)")
    make.add_argument("--seed", type=int, help="seed перемешивания (по умолчанию из конфига)")
    make.add_argument("--mode", type=Mode, choices=list(Mode), default=Mode.WITH_OPENINGS)
    make.set_defaults(run=build)
    take = sub.add_parser("analyze", help="качество оценщиков, рейтинг и согласие с метриками")
    take.add_argument("--study", type=Path, required=True, help="папка опыта с голосами")
    take.add_argument("--metrics", type=Path, help="metrics.json прогона realtest")
    take.add_argument("--bootstrap", type=int, help="итераций бутстрэпа (по умолчанию из конфига)")
    take.set_defaults(run=analyze)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        return args.run(args)
    except human_study.StudyError as error:
        print(f"опыт: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
