"""Общие помощники тестов локальной коррекции окна (gf#683)."""

from pathlib import Path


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

    def redo(self, prompt, bare, old, wall, seed, cfg):
        self.calls += 1
        return self._next()

    def _next(self):
        return self.queue.pop(0)
