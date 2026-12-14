#!/usr/bin/env python3
"""Круг ReST-EM (gf#269): отбор лучших ответов модели шага 4 для дообучения.

    genfacade rest-em --source synthetic --out data/rest-em \\
        --keep-share 0.5 --samples-per-house 8 [--ref-source buildingnet] [--checkpoint модель.pt]

Модель отвечает на дома `Split.TRAIN` в обоих режимах, валидатор отсеивает брак, из годных
остаются самые правдоподобные по `metrics.realism.house_score` против эталона `Split.TRAIN`,
и пишутся отдельной папкой источника — её читает `genfacade/train/corpus.py`.

Сэмплер можно подменить (`main(..., sampler=...)`): тесты идут без GPU и чекпойнта. Без
подмены нужен чекпойнт модели шага 4; его нет — отказ до чтения домов.
"""

import argparse
from collections.abc import Sequence
from pathlib import Path

from genfacade import config
from genfacade.config import Config, LayoutModel
from genfacade.schema import Source
from genfacade.train import rest_em
from genfacade.train.rest_em import Sampler


def main(argv: Sequence[str] | None = None, *, cfg: Config | None = None,
         sampler: Sampler | None = None) -> int:
    """Один круг отбора; 0 — записал, иначе — отказ с причиной."""
    parser = argparse.ArgumentParser(description=__doc__)
    arguments(parser)
    args = parser.parse_args(argv)
    print(select(args, cfg or config.load(), sampler))
    return 0


def select(args: argparse.Namespace, cfg: Config, sampler: Sampler | None = None) -> str:
    chosen = sampler or _sampler(cfg.models.layout, args.checkpoint, cfg)
    found = rest_em.run(args.source, cfg, args.out, sampler=chosen, keep_share=args.keep_share,
                        samples_per_house=args.samples_per_house, ref_source=args.ref_source)
    return (f"кандидатов {found.total_candidates}, годных {found.valid} "
            f"({found.good_share:.0%}), отобрано {found.selected} → {args.out / args.source}")


def _sampler(settings: LayoutModel, checkpoint: str | None,
             cfg: Config) -> Sampler:
    """Сэмплер на обученной модели шага 4; чекпойнта нет — отказ до чтения домов и GPU."""
    if checkpoint is not None:
        settings = settings.model_copy(update={"checkpoint": Path(checkpoint)})
    if not settings.checkpoint.is_file():
        raise SystemExit(f"нет чекпойнта модели шага 4: {settings.checkpoint} — "
                         "круг без модели не на чем считать; задайте --checkpoint")
    # torch — в группе [train]: без чекпойнта его не тянем (как pipeline.trained_model).
    from genfacade.models import layout

    model = layout.load(settings)

    def sample(sheet, mode, n: int):
        return model.answers(model.prompt(sheet, mode, cfg), sheet, settings.seed, cfg, n)

    return sample


def arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--source", type=Source, required=True,
                        help="источник домов, на которых отвечает модель")
    parser.add_argument("--ref-source", type=Source, default=None,
                        help="источник эталона правдоподобия; по умолчанию — из настроек модели")
    parser.add_argument("--out", type=Path, required=True,
                        help="папка корпуса: отобранное пишется в <out>/<source>")
    parser.add_argument("--keep-share", type=float, default=0.5,
                        help="доля образцов на дом, которая остаётся после отбора (0, 1]")
    parser.add_argument("--samples-per-house", type=int, default=8,
                        help="кандидатов на дом в каждом режиме")
    parser.add_argument("--checkpoint", default=None,
                        help="чекпойнт модели шага 4; по умолчанию — из настроек модели")
