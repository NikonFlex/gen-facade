"""Детерминированные группы рецептов. Одна группа — один корпус."""

from enum import StrEnum
from pathlib import Path
from typing import Annotated, Self

from pydantic import BaseModel, Field, StrictBool, model_validator

from lume import contracts, data
from lume.contracts.base import FROZEN_CONFIG
from lume.data.rooms import ATTIC_WINDOW_ROOFS
from lume.data.train_profile import Measurement, measurements

Style = Annotated[int, Field(ge=1, le=24, strict=True)]


class Mode(StrEnum):
    REALISTIC = "realistic"
    BALANCED = "balanced"
    STRESS = "stress"
    EXPERIMENTAL = "experimental"


class SeriesConfig(BaseModel):
    model_config = FROZEN_CONFIG
    mode: Mode
    count: int = Field(strict=True, gt=0)
    attempts: int = Field(default=64, strict=True, gt=0)
    styles: tuple[Style, Style] | None = None
    exclude: tuple[Path, ...] = ()
    verify_training: StrictBool = False

    @model_validator(mode="after")
    def check_factor(self) -> Self:
        if self.mode is Mode.EXPERIMENTAL:
            if not self.styles or len(set(self.styles)) != 2 or self.count % 2:
                raise ValueError("Для пар нужны два разных стиля и чётное число планов")
        elif self.styles is not None:
            raise ValueError("Пара стилей доступна в experimental")
        return self


def _balanced(index: int, style: int) -> data.RichHouseOptions:
    templates = tuple(data.Template)
    roofs = tuple(contracts.RoofKind)
    block, offset = divmod(index, len(templates))
    template = templates[(offset + block // 4) % len(templates)]
    roof = roofs[(offset + block + block // 24) % len(roofs)]
    upstairs = template is data.Template.EXTENSION or (block // 2 + offset) % 2 == 1
    recipe = data.Recipe(
        template=template,
        roof=roof,
        full_storeys=1 + int(upstairs),
        has_attic=roof in ATTIC_WINDOW_ROOFS and block % 2 == 1,
        style_profile_id=style,
    )
    return data.RichHouseOptions(recipe=recipe)


def _stress(index: int, style: int, rng: contracts.Rng) -> data.RichHouseOptions:
    kind = index % 4
    if kind == 0:
        compact = data.CompactSize(
            width_m=round(5 + 11 * rng.random(), 1),
            depth_m=5 if index == 0 else round(5 + 2.5 * rng.random(), 1),
        )
        return data.RichHouseOptions(recipe=data.Recipe(style_profile_id=style), compact=compact)
    template, roof = (
        (data.Template.U, contracts.RoofKind.GABLE),
        (data.Template.EXTENSION, contracts.RoofKind.HALF_HIP),
        (data.Template.T, contracts.RoofKind.MANSARD),
    )[kind - 1]
    return data.RichHouseOptions(
        recipe=data.Recipe(
            template=template, roof=roof, full_storeys=2, has_attic=True, style_profile_id=style
        )
    )


def _realistic(
    ref: Measurement, style: int, retry: int, rng: contracts.Rng
) -> data.RichHouseOptions:
    # У сложного контура габарит включает выступы. Их глубину задаёт шаблон.
    template = {
        4: data.Template.RECTANGLE,
        6: data.Template.L,
        8: data.Template.BAY,
        10: data.Template.U,
    }[ref.vertices]
    compact = None
    if template is data.Template.RECTANGLE:
        # Избегаем повторов одинаковых обмеров на сетке в один дециметр.
        def shift(value, limit):
            delta = round((rng.random() - 0.5) * min(3, 0.2 * retry), 1)
            return min(limit, max(5, round(value + delta, 1)))

        compact = data.CompactSize(width_m=shift(ref.width, 16), depth_m=shift(ref.depth, 14))
    recipe = data.Recipe(
        template=template, style_profile_id=style, full_storeys=ref.floors, roof=ref.roof
    )
    return data.RichHouseOptions(recipe=recipe, compact=compact)


class Sampler:
    def __init__(self, config: SeriesConfig, seed: int):
        self.config = config
        self.rng = contracts.make_rng(seed)
        self.reference = measurements() if config.mode is Mode.REALISTIC else ()
        self.order: list[Measurement] = []

    def group(self, index: int, retry: int) -> tuple[data.RichHouseOptions, ...]:
        style = index % 24 + 1
        match self.config.mode:
            case Mode.REALISTIC:
                pos = index % len(self.reference)
                if pos == 0 and retry == 0:
                    self.order = sorted(self.reference, key=lambda _: self.rng.random())
                return (_realistic(self.order[pos], style, retry, self.rng),)
            case Mode.BALANCED:
                return (_balanced(index, style),)
            case Mode.STRESS:
                return (_stress(index, style, self.rng),)
            case Mode.EXPERIMENTAL:
                if not self.config.styles:
                    raise ValueError("Нет стилей для парного опыта")
                size = data.CompactSize(
                    width_m=round(6 + 10 * self.rng.random(), 1),
                    depth_m=round(5 + 9 * self.rng.random(), 1),
                )
                return tuple(
                    data.RichHouseOptions(recipe=data.Recipe(style_profile_id=s), compact=size)
                    for s in self.config.styles
                )
