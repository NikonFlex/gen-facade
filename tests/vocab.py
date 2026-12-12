"""Отпечаток словаря модели шага 4 — для тестов «поле в условие модели не входит» (gf#454, gf#456,
gf#457): труба, водосток, мансардные окна и дормеры строит код, словарь не меняется."""

import hashlib

from genfacade.train import tokens

FROZEN = (494, "04df99c5643f7651c1265a7cc5db8b87322646057a50f7f3ddf8cfcc5a37ee14")


def fingerprint(cfg) -> tuple[int, str]:
    """Число токенов словаря и sha256 их списка."""
    vocab = tokens.vocabulary(cfg)
    return len(vocab), hashlib.sha256("\n".join(vocab).encode()).hexdigest()
