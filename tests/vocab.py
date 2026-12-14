"""Отпечаток словаря модели шага 4 — для тестов «поле в условие модели не входит» (gf#454, gf#456,
gf#457): труба, водосток, мансардные окна и дормеры строит код, словарь не меняется."""

import hashlib

from genfacade.train import tokens

# gf#617: сетка расширена с 20 до 30 м, к прежним 484 токенам добавлены числа 401–600.
FROZEN = (684, "44291b89da026052e39f573a07f69262bf708d43c14411ce3dadb4d18022e98f")


def fingerprint(cfg) -> tuple[int, str]:
    """Число токенов словаря и sha256 их списка."""
    vocab = tokens.vocabulary(cfg)
    return len(vocab), hashlib.sha256("\n".join(vocab).encode()).hexdigest()
