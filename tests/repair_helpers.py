"""Общие помощники тестов локальной коррекции окна и отделки (gf#683, gf#688)."""

from pathlib import Path

from genfacade.render.svg import sheet_svg
from genfacade.validate import errors, validate, validate_svg


def with_layout(cfg, **layout):
    """Настройки с другими полями [layout] (config/models.toml)."""
    models = cfg.models.model_copy(
        update={"layout": cfg.models.layout.model_copy(update=layout)})
    return cfg.model_copy(update={"models": models})


class QueueModel:
    """Подмена обученной модели: очередь ответов и счётчик вызовов."""

    path = Path("fake-model")

    def __init__(self, *answers):
        self.queue = list(answers)
        self.calls = 0

    def prompt(self, bare, mode, cfg):
        return f"{mode}"

    def answers(self, prompt, bare, seed, cfg, n):
        self.calls += 1
        return [self._next() for _ in range(n)]

    def redo(self, prompt, bare, old, wall, seed, cfg):
        self.calls += 1
        return self._next()

    def _next(self):
        return self.queue.pop(0)


def hard_errors(sheet, cfg):
    return errors(validate(sheet, cfg.checks))


def assert_clean(sheet, cfg):
    assert hard_errors(sheet, cfg) == []
    svg = sheet_svg(sheet, cfg, annotations=False)
    assert errors(validate_svg(svg, sheet, cfg.checks)) == []
