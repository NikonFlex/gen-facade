from pathlib import Path
from typing import Self

from pydantic import Field, model_validator

from genfacade.config.base import Section
from genfacade.config.derive_cfg import RoofShape
from genfacade.config.train_cfg import RealismReference, Sampling
from genfacade.schema import (
    Device,
    DormerRoof,
    Facing,
    HouseTrim,
    PaletteRole,
    RoofKind,
    Trim,
)


class LayoutModel(Sampling):
    checkpoint: Path
    attempts: int
    best_of: int = Field(ge=1)
    wall_retry: bool
    window_repair: bool = False
    window_repair_max_candidates: int = Field(default=8, ge=1)
    accent_repair: bool = False
    accent_repair_max_candidates: int = Field(default=8, ge=1, le=8)
    accent_repair_max_shift_m: float = Field(default=0.30, gt=0, le=0.30)
    run_opening_repair: bool = False
    measure_layout: bool = False
    seed: int
    device: Device
    bf16: bool
    constrain: bool
    reference: RealismReference
    # Плотность окон в «лучшем из N» глухого режима (gf#270): 0 — выбор как до неё
    blind_density_weight: float = Field(default=1.0, ge=0)
    blind_target_windows_per_wall: float = Field(default=2.0, gt=0)


class FinishColor(Section):
    """Цвет из ряда цветов отделки; words — слова текста, которыми его просят. Нет hex —
    у материала нет своего цвета, он берёт цвет вида из библиотеки (`facade: Цвет вида по
    умолчанию`)."""

    hex: str | None = Field(default=None, pattern=r"^#[0-9a-f]{6}$")
    words: list[str] = []


class FinishRole(Section):
    """Материал роли палитры в отделке: вид из library.toml и ряд цветов (первый — по умолчанию).
    extra — цвета, которые только просят словом: от текста без слов они не выпадают."""

    kind: str
    colors: list[str] = Field(min_length=1)
    extra: list[str] = []


class Scheme(Section):
    """Сочетание цветов из источника (gf#317): цвета ролей палитры по именам из ряда colors;
    source — откуда взято. Роли, которых нет, берут ряд отделки."""

    source: str
    colors: dict[PaletteRole, str]

    @model_validator(mode="after")
    def _has_main(self) -> Self:
        if PaletteRole.MAIN not in self.colors:
            raise ValueError("сочетание без цвета стен (main)")
        return self


class Finish(Section):
    """Отделка дома: материалы палитры по ролям и виды выводимых элементов (gf#303);
    styles — стили раскладки, с которыми она сочетается."""

    styles: list[str] = Field(min_length=1)
    trim: HouseTrim
    roof: RoofKind  # вид крыши отделки, если в тексте его нет (gf#320)
    materials: dict[PaletteRole, FinishRole]
    schemes: list[str] = []  # сочетания цветов, которые отделка берёт от текста (gf#317)


class SkylightWords(Section):
    words: list[str]                       # слова текста: мансардные окна
    default: int = Field(ge=1)             # окон на скат, если текст их называет


class DormerStub(Section):
    """Дормеры стаба шага 1 (gf#457, `generation: Слуховые окна по словам текста`): слова текста,
    лицо и вид крыши по умолчанию, скаты, когда плана ещё нет (карнизы вдоль x: двускатный дом по
    умолчанию — карнизные стены смотрят на ±y). С планом — `dormers.on_eaves`."""

    words: list[str]
    width_m: float = Field(gt=0)
    roof: DormerRoof
    facings: list[Facing]


class SpecStub(Section):
    default_finish: str                    # отделка дома без описания
    stem_tail: int                         # букв после основы, при которых слово совпало
    reach: int                             # слов от цвета до слова, чью роль он красит
    negations: list[str]                   # слово перед названием элемента — элемента нет
    floors_words: dict[int, list[str]]     # этажей → слова в тексте
    wing_words: dict[int, list[str]]       # этажей у нижних частей дома → слова в тексте (gf#322)
    style_words: dict[str, list[str]]      # стиль → слова в тексте
    material_words: dict[str, list[str]]   # вид стен из библиотеки → слова в тексте
    material_like: dict[str, str] = {}     # вид → общий вид: слова общего называют и этот вид
    trim_words: dict[Trim, list[str]]      # выводимый элемент → слова в тексте
    dormer: DormerStub                     # слуховые окна: слова, лицо, вид крыши (gf#457)
    kind_words: dict[str, dict[str, list[str]]]  # элемент → вид (derive.toml) → слова в тексте
    roof_words: dict[RoofKind, list[str]]  # вид крыши → слова в тексте (gf#320)
    roof_material_words: dict[str, list[str]] = {}  # вид материала кровли → слова в тексте (gf#452)
    entrance_gable_words: list[str]        # слова «щипец над входом» (gf#455)
    skylights: SkylightWords               # мансардные окна по словам текста (gf#456)
    roof_shape: RoofShape                  # уклон и свес по виду крыши — и синтетике
    chimney_words: list[str]               # слова трубы, печи, камина (gf#454); «без» — трубы нет
    chimney_at: float = Field(ge=0, le=1)  # место трубы по умолчанию — доля длины конька
    gutter_words: list[str]                # слова водостока; «без» (negations) — водостока нет
    gutters_default: bool                  # слов нет — водосток есть или нет
    role_words: dict[PaletteRole, list[str]]  # роль палитры → слова, перед которыми цвет её красит
    trim_default: HouseTrim                # вид названного в тексте элемента, если его нет
    colors: dict[str, FinishColor]         # ряд цветов отделки по имени
    schemes: dict[str, Scheme] = {}        # сочетания цветов из источников (gf#317)
    finish: dict[str, Finish]              # библиотека отделок

    @model_validator(mode="after")
    def _check(self) -> "SpecStub":
        """Опечатка в имени отделки или цвета — ошибка загрузки, а не молчаливый отказ."""
        if self.default_finish not in self.finish:
            raise ValueError(f"default_finish: нет отделки {self.default_finish}")
        for name, finish in self.finish.items():
            if set(finish.materials) != set(PaletteRole):
                raise ValueError(f"отделка {name}: роли {sorted(finish.materials)}, "
                                 f"а нужны {sorted(PaletteRole)}")
            used = {c for m in finish.materials.values() for c in [*m.colors, *m.extra]}
            unknown = used - set(self.colors)
            if unknown:
                raise ValueError(f"отделка {name}: нет цветов в ряду colors — {sorted(unknown)}")
            self._check_schemes(name, finish)
            if styles := set(finish.styles) - set(self.style_words):
                raise ValueError(f"отделка {name}: нет стилей в style_words — {sorted(styles)}")
        return self

    def _check_schemes(self, name: str, finish: Finish) -> None:
        """Сочетание отделки — из ряда colors, а цвет стен — из тех, что у отделки на стенах."""
        main = finish.materials[PaletteRole.MAIN]
        for scheme in finish.schemes:
            if scheme not in self.schemes:
                raise ValueError(f"отделка {name}: нет сочетания {scheme}")
            colors = self.schemes[scheme].colors
            if unknown := set(colors.values()) - set(self.colors):
                raise ValueError(f"сочетание {scheme}: нет цветов в colors — {sorted(unknown)}")
            if colors[PaletteRole.MAIN] not in [*main.colors, *main.extra]:
                raise ValueError(f"{name}: цвет стен сочетания {scheme} не из рядов")

    def kinds(self) -> set[str]:
        """Виды материалов, которые называет стаб: в отделках и в словах вида стен и кровли."""
        return {m.kind for f in self.finish.values() for m in f.materials.values()} \
            | set(self.material_words) | set(self.roof_material_words) \
            | self.material_like.keys() | set(self.material_like.values())


class Models(Section):
    """Модели шагов конвейера (config/models.toml, gf#107)."""

    spec: SpecStub
    layout: LayoutModel
