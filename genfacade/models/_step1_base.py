"""Поведение моделей шага 1, которое не выражается в JSON Schema."""

from genfacade.schema import LayoutHints, Model


class FrozenModel(Model, frozen=True):
    """Все ответы валидируются при создании, правки используют model_copy."""


class PatchBase(LayoutHints, frozen=True):
    def is_empty(self) -> bool:
        return not self.model_dump(exclude_none=True, exclude_defaults=True)


class ResponseBase(FrozenModel):
    # Служебный признак вызова не входит в JSON обучающих ответов.
    _fallback: bool = False
    _windows: set[tuple[int, str]] = set()

    @property
    def fallback(self) -> bool:
        return self._fallback
