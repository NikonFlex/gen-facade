from typing import NamedTuple, Self

from pydantic import Field, model_validator

from genfacade.config.base import HEX_COLOR, Section
from genfacade.config.synthetic_cfg import TrimWeights
from genfacade.schema import (
    ColumnStyle,
    DeckMaterial,
    PaletteRole,
    PorchKind,
    RailingStyle,
    RoofKind,
    WallDecorKind,
    WindowGrid,
)

# Деревянные и сайдинговые виды отделки: не ставятся нижней юбкой у земли (`wainscot`).
LIGHT_FINISH_KINDS: frozenset[str] = frozenset({
    "wood", "siding", "siding_narrow", "siding_wide", "siding_dutch",
    "board_batten", "board_batten_narrow", "imitation_timber", "log", "blockhouse",
})


class PaletteTheme(Section):
    """Тема-якорь палитры стиля 60-30-10 (config/styles.toml, gf#510): цвета пяти ролей палитры и
    акцент обрамления. 60 % — main, 30 % — roof/plinth/accent/trim, 10 % — accent_trim (ставни и
    входная дверь). Поле `kinds` (опционально) сужает допустимые виды материалов роли под тему,
    чтобы цветовая схема и фактура не противоречили друг другу."""

    name: str
    colors: dict[PaletteRole, str]
    accent_trim: str
    kinds: dict[PaletteRole, list[str]] = Field(default_factory=dict)

    def pool(self, role: PaletteRole, weights: dict[str, float]) -> dict[str, float]:
        """Веса видов роли, суженные до совместимых с темой (если у темы задано `kinds`)."""
        allowed = self.kinds.get(role)
        if not allowed:
            return weights
        return {k: weights[k] for k in allowed if k in weights} or weights

    @model_validator(mode="after")
    def _complete(self) -> Self:
        if set(self.colors) != set(PaletteRole):
            raise ValueError(f"тема {self.name}: роли {sorted(self.colors)}, "
                             f"нужны {sorted(PaletteRole)}")
        bad = [c for c in [*self.colors.values(), self.accent_trim]
               if not HEX_COLOR.fullmatch(c)]
        if bad:
            raise ValueError(f"тема {self.name}: цвета не #rrggbb — {bad}")
        return self


def pick_role_kinds(rng, palette: dict[PaletteRole, dict[str, float]],
                    theme: PaletteTheme | None = None) -> dict[PaletteRole, str]:
    """Выбрать совместимый вид материала для каждой роли палитры с учётом темы (`theme.kinds`)."""
    kinds: dict[PaletteRole, str] = {}
    for role, weights in palette.items():
        base = theme.pool(role, weights) if theme is not None else weights
        if role is PaletteRole.ROOF:
            pool = base
        else:
            pool = (
                {k: w for k, w in base.items() if k not in kinds.values()}
                or {k: w for k, w in weights.items() if k not in kinds.values()}
                or base
            )
        names, values = list(pool), list(pool.values())
        kinds[role] = rng.choices(names, weights=values, k=1)[0]
    return kinds


class PorchStyle(NamedTuple):
    """Вид террасы дома (gf#539): колонны, перила, настил и кровля навеса — из стиля."""

    column: ColumnStyle
    railing: RailingStyle
    deck: DeckMaterial
    roof: PorchKind


# Умолчание для дома без стиля (лист размеченного дома, `style = ""`) и для пользовательской
# таблицы без полей террасы: прежний вид столба — деревянный брус, балясины и доска.
DEFAULT_PORCH = PorchStyle(ColumnStyle.TIMBER, RailingStyle.BALUSTERS, DeckMaterial.WOOD,
                           PorchKind.MAIN)


class WallDecor(Section):
    """Геометрия стилевого декора стены (gf#542, config/styles.toml, [decor]): балки, руст и
    пилястры — одни размеры на 2D и 3D, выступ — только у 3D. Цвет — отделка дома, без неё —
    `color` (тёмное дерево)."""

    color: str = "#4a3524"     # цвет балок, если в палитре нет отделки
    seam: str = "#2b2b2b"      # шов между камнями руста и деталями пилястры на листе
    seam_w_m: float = Field(default=0.01, gt=0)
    beam_w_m: float = Field(default=0.16, gt=0)      # ширина балки фахверка
    bay_m: float = Field(default=1.4, gt=0)          # крайний пролёт без проёма — до этой ширины
    clear_m: float = Field(default=0.02, ge=0)       # зазор балки от проёма
    quoin_h_m: float = Field(default=0.3, gt=0)      # высота камня руста
    quoin_long_m: float = Field(default=0.6, gt=0)   # длинный камень
    quoin_short_m: float = Field(default=0.4, gt=0)  # короткий камень
    pilaster_w_m: float = Field(default=0.35, gt=0)
    pilaster_pad_m: float = Field(default=0.05, ge=0)  # база и капитель шире ствола на столько
    pilaster_base_m: float = Field(default=0.25, gt=0)
    pilaster_capital_m: float = Field(default=0.25, gt=0)
    # Выступ из стены в 3D, м (gf#542): балка, руст, пилястра.
    half_timber_out_m: float = Field(default=0.025, gt=0)
    quoins_out_m: float = Field(default=0.03, gt=0)
    pilasters_out_m: float = Field(default=0.04, gt=0)

    def out_m(self, kind: WallDecorKind) -> float:
        """Выступ декора данного вида из стены в 3D; без декора — 0."""
        return {
            WallDecorKind.HALF_TIMBER: self.half_timber_out_m,
            WallDecorKind.QUOINS: self.quoins_out_m,
            WallDecorKind.PILASTERS: self.pilasters_out_m,
        }.get(kind, 0.0)


class StyleRule(Section):
    """Параметры одного архитектурного стиля дома (config/styles.toml, gf#399)."""

    source: str
    weight: float = Field(gt=0)
    floors_weights: list[float]
    roof_weights: dict[RoofKind, float]
    pitch_deg: dict[RoofKind, float] = {}
    # Свесы крыши стиля (gf#514), м: карнизный и фронтонный. Нет — свес по виду крыши
    # (`[spec.roof_shape]`); плоская крыша свесов не имеет, у неё всегда 0.
    overhang_m: float | None = Field(default=None, ge=0.0)
    gable_overhang_m: float | None = Field(default=None, ge=0.0)
    wide_floor_p: float = Field(ge=0.0, le=1.0)
    front_symmetry: bool | None = None
    finish_weights: dict[str, float]
    palette: dict[PaletteRole, dict[str, float]]
    trim: TrimWeights
    # Веса схем переплёта окон стиля (gf#511, `WindowGrid`): схема → доля выбора; нет — прежняя
    # сетка `cols × rows` у окна.
    window_grid: dict[WindowGrid, float] = {}
    # Темы-якоря палитры (gf#510); нет — синтетика берёт цвета видов из библиотеки, как раньше.
    theme: list[PaletteTheme] = []
    # Вид террасы стиля (gf#539): колонны, перила, настил и кровля навеса. Нет — умолчание
    # `DEFAULT_PORCH` (старые пользовательские styles.toml читаются без правки).
    column_style: ColumnStyle = ColumnStyle.TIMBER
    railing_style: RailingStyle = RailingStyle.BALUSTERS
    deck_material: DeckMaterial = DeckMaterial.WOOD
    porch_roof_kind: PorchKind = PorchKind.MAIN
    # Стилевой декор стены (gf#542): сетка балок, угловой руст или пилястры; none — без декора.
    wall_decor: WallDecorKind = WallDecorKind.NONE
    # Окружение 3D-презентации (gf#560): id записи [house3d.environments] drawing.toml; пусто у
    # старого пользовательского styles.toml — берётся окружение по умолчанию.
    environment: str = ""

    @model_validator(mode="after")
    def _has_all_roles(self) -> Self:
        if set(self.palette) != set(PaletteRole):
            raise ValueError(f"стиль: роли палитры {sorted(self.palette)}, "
                             f"нужны {sorted(PaletteRole)}")
        if bad := [g.value for g, w in self.window_grid.items() if w <= 0]:
            raise ValueError(f"стиль: вес схемы переплёта не больше нуля — {bad}")
        for theme in self.theme:
            for role, allowed in theme.kinds.items():
                unknown = [k for k in allowed if k not in self.palette[role]]
                if unknown:
                    raise ValueError(
                        f"тема {theme.name}: виды {unknown} роли {role.value} нет в палитре стиля"
                    )
        return self


class StyleTable(Section):
    """Таблица архитектурных стилей и отображение в словарь модели шага 4 (config/styles.toml)."""

    model_styles: dict[str, str] = {}
    styles: dict[str, StyleRule]
    # Размеры и выступ стилевого декора (config/styles.toml, [decor]); нет таблицы — умолчания:
    # старые пользовательские styles.toml читаются без правки (gf#542).
    decor: WallDecor = Field(default_factory=WallDecor)

    @model_validator(mode="after")
    def _styles_are_consistent(self) -> Self:
        bad = {k: v for k, v in self.model_styles.items()
               if k not in self.styles or v not in self.styles or v in self.model_styles}
        if bad:
            raise ValueError(f"model_styles: стиль и его образ должны быть в [styles], "
                             f"а образ — не сам заменяемый: {sorted(bad.items())}")
        return self

    def model_style(self, style: str) -> str:
        """Стиль дома в условии модели шага 4."""
        return self.model_styles.get(style, style)

    def porch(self, style: str) -> PorchStyle:
        """Вид террасы стиля дома; стиля нет в таблице (лист размеченного дома) — умолчание."""
        rule = self.styles.get(style)
        if rule is None:
            return DEFAULT_PORCH
        return PorchStyle(rule.column_style, rule.railing_style, rule.deck_material,
                          rule.porch_roof_kind)

    def decor_for(self, style: str) -> WallDecorKind:
        """Стилевой декор стены (gf#542); стиля нет в таблице — без декора."""
        rule = self.styles.get(style)
        return WallDecorKind.NONE if rule is None else rule.wall_decor

    def environment(self, style: str, default: str) -> str:
        """Окружение 3D-презентации стиля (gf#560); стиля нет или поле пустое — по умолчанию."""
        rule = self.styles.get(style)
        return rule.environment if rule is not None and rule.environment else default
