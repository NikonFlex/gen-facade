"""«Переодеть дом»: стиль, палитра OKLCH, отделка и крыша без смещения геометрии (gf#527).

Рестайлинг меняет только параметры дома (`HouseSpec`) и выведенные элементы: координаты проёмов
`(x_m, y_m, w_m, h_m)` берутся из листа как есть, поэтому окна и двери не «плывут» — в отличие от
растровых рендеров, где при смене стиля геометрия перерисовывается (docs/decisions.md, gf#527).
Стиль берётся из `config/styles.toml`, палитра — тема-якорь стиля с вариацией в OKLCH
(`metrics.color_harmony.py`), по баллу не ниже `color_harmony.MIN_SCORE`. Виды материалов палитры
(`Material.kind`) тоже берутся из стиля (gf#541): по ним 3D выбирает глубину откоса и фактуру.
"""

import random

from genfacade import derive, part_roofs
from genfacade.config import Config, StyleRule, TrimWeights
from genfacade.derive import Wall
from genfacade.metrics import color_harmony
from genfacade.schema import (
    Element,
    ElementClass,
    FacadeSheet,
    HouseSpec,
    HouseTrim,
    Material,
    OpeningVariant,
    PaletteRole,
    Roof,
    RoofKind,
    SideFacade,
    VariantKind,
    WindowGrid,
)

# Виды окна, заданные планом или формой: рестайлинг их не меняет, только переплёт (gf#527).
FIXED_WINDOW_KINDS = frozenset({VariantKind.PANORAMIC, VariantKind.CORNER, VariantKind.STRIP,
                                VariantKind.SLOPE, VariantKind.OVAL})
# Скатные крыши со фронтоном торца: им стиль задаёт фронтонный свес (gf#451). У вальмовой и
# полувальмовой торца без ската нет — вальма (gf#543).
GABLE_ROOFS = frozenset({RoofKind.GABLE, RoofKind.SHED, RoofKind.MANSARD})


def restyle_sheet(sheet: FacadeSheet, cfg: Config, *, style: str | None = None,
                  palette_seed: int | None = None, window_grid: WindowGrid | None = None,
                  door: str | None = None, shutters: str | None = None,
                  casing: str | None = None, pitch_deg: float | None = None,
                  overhang_m: float | None = None, roof_kind: RoofKind | None = None
                  ) -> tuple[FacadeSheet, float]:
    """Лист в новом стиле: палитра, отделка, переплёты и крыша — при неизменной геометрии проёмов.

    `palette_seed` делает палитру повторяемой (None — зерно 0, тот же лист при том же наборе
    параметров); `window_grid`, `door`, `shutters`, `casing` — явный выбор поверх весов стиля;
    `pitch_deg` и `overhang_m` — явные уклон и свес скатной крыши; `roof_kind` — новый вид
    крыши (gf#543: мансардная и полувальмовая тоже), без него вид прежний. Возвращает лист и балл.
    """
    name = style or sheet.spec.style
    styled = _style(cfg, name)
    # Зерно палитры повторяет результат, а не шифрует: криптостойкость здесь не нужна (S311).
    rng = random.Random(0 if palette_seed is None else palette_seed)  # noqa: S311
    materials, accent_trim, harmony = _palette(rng, styled, sheet.spec)
    roof = _roof(sheet.spec.roof, styled, cfg, roof_kind, pitch_deg, overhang_m)
    trim = _trim(rng, styled.trim, sheet.spec.trim, (door, shutters, casing), roof.kind)
    bad = cfg.derive.unknown(trim)
    if bad:
        raise ValueError(f"видов нет в derive.toml — {bad}")
    spec = HouseSpec.model_validate(sheet.spec.model_copy(update={
        "style": name, "materials": materials, "accent_trim": accent_trim,
        "trim": trim, "roof": roof,
    }).model_dump())
    grid = _grid(rng, styled, window_grid)
    facades = [_facade(f, spec, grid, cfg) for f in sheet.facades]
    restyled = sheet.model_copy(update={"spec": spec, "facades": facades})
    restyled = refresh_roofs(restyled, cfg)
    return FacadeSheet.model_validate(restyled.model_dump()), harmony


def refresh_roofs(sheet: FacadeSheet, cfg: Config) -> FacadeSheet:
    """Старые крыши частей теряют силу при смене крыши дома или высот крыльев."""
    return part_roofs.chosen(sheet.model_copy(update={"roofs": []}), cfg.plan.parts)


def _style(cfg: Config, name: str) -> StyleRule:
    """Правило стиля; неизвестный стиль — понятная ошибка, а не KeyError."""
    if name not in cfg.styles.styles:
        raise ValueError(f"стиль «{name}» не из styles.toml: {sorted(cfg.styles.styles)}")
    return cfg.styles.styles[name]


def _palette(rng: random.Random, styled: StyleRule,
             spec: HouseSpec) -> tuple[list[Material], str | None, float]:
    """Материалы стиля: цвет — тема-якорь, вид (`kind`) — веса палитры ролей (gf#541).

    Вид материала меняется вместе со стилем всегда, даже если темы нет: по нему 3D выбирает
    глубину откоса и фактуру (gf#534), а лист — название в ведомости отделки.
    """
    colors, harmony, accent_trim = _theme(rng, styled, spec)
    kinds = _kinds(rng, styled)
    by_role = {role.value: color for role, color in colors.items()}
    materials = [m.model_copy(update={"color": by_role.get(m.id, m.color),
                                      "kind": kinds.get(m.id, m.kind)})
                 for m in spec.materials]
    return materials, accent_trim, harmony


def _theme(rng: random.Random, styled: StyleRule,
           spec: HouseSpec) -> tuple[dict[PaletteRole, str], float, str | None]:
    """Цвета ролей темы-якоря с баллом гармонии; темы нет — прежние цвета листа как есть."""
    if not styled.theme:
        palette = {PaletteRole(m.id): m.color for m in spec.materials if m.color}
        return palette, color_harmony.score(palette), spec.accent_trim
    theme, colors, harmony = _best_theme(rng, styled, spec.style)
    return colors, harmony, theme.accent_trim


def _kinds(rng: random.Random, styled: StyleRule) -> dict[str, str]:
    """Вид материала каждой роли — по весам палитры стиля (`styles.toml`).

    Цоколь, акцент и карниз берутся не того же вида, что уже выбранные выше, пока виды не
    кончились: иначе строки ведомости «цоколь» и «акцент» выходили бы одним материалом.
    """
    kinds: dict[str, str] = {}
    for role, weights in styled.palette.items():
        pool = weights if role is PaletteRole.ROOF else _free(weights, kinds.values())
        kinds[role.value] = _pick(rng, pool)
    return kinds


def _free(weights: dict[str, float], taken) -> dict[str, float]:
    """Веса без уже выбранных видов; все виды заняты — исходные веса, а не пустой выбор."""
    return {kind: w for kind, w in weights.items() if kind not in taken} or weights


def _best_theme(rng: random.Random, styled: StyleRule, style: str):
    """Тема стиля с вариацией не ниже порога; ни одна не прошла — лучшая из перебранных."""
    themes = list(styled.theme)
    rng.shuffle(themes)
    best = None
    for theme in themes:
        colors, got = color_harmony.varied_palette(rng, theme.colors, style)
        if got >= color_harmony.MIN_SCORE:
            return theme, colors, got
        if best is None or got > best[2]:
            best = (theme, colors, got)
    return best


def _trim(rng: random.Random, weights: TrimWeights, current: HouseTrim,
          changes: tuple[str | None, str | None, str | None], roof_kind: RoofKind) -> HouseTrim:
    """Виды двери, ставен и наличников: явный выбор, иначе — по весам стиля (gf#527);
    козырёк согласован с видом крыши (gf#562)."""
    door, shutters, casing = changes
    return HouseTrim(
        sill=current.sill, canopy=derive.canopy_for_roof(current.canopy, roof_kind),
        door=door if door is not None else _pick(rng, weights.door),
        shutters=shutters if shutters is not None else _pick(rng, weights.shutters),
        casing=casing if casing is not None else _pick(rng, weights.casing),
    )


def roof_for_kind(current: Roof, roof_kind: RoofKind | None, cfg: Config) -> Roof:
    """Базовая крыша выбранного вида с нулевыми свесами для плоской кровли."""
    kind = current.kind if roof_kind is None else roof_kind
    base = current if kind is current.kind else cfg.models.spec.roof_shape.roof(
        kind, current.material)
    if kind is RoofKind.FLAT:
        return base.model_copy(update={"pitch_deg": 0.0, "overhang_m": 0.0,
                                       "gable_overhang_m": 0.0, "down_to": None})
    return base


def _roof(current: Roof, styled: StyleRule, cfg: Config, roof_kind: RoofKind | None,
          pitch_deg: float | None, overhang_m: float | None) -> Roof:
    """Уклон и свесы крыши: у плоской — ноль, у скатной — явные, стиля или прежние (gf#527).
    Новый вид крыши (`roof_kind`) берёт уклон, свесы и пропорции вида из настроек (gf#543)."""
    base = roof_for_kind(current, roof_kind, cfg)
    kind = base.kind
    if kind is RoofKind.FLAT:
        return base
    pitch = pitch_deg if pitch_deg is not None else styled.pitch_deg.get(kind, base.pitch_deg)
    if pitch <= 0:
        raise ValueError(f"уклон скатной крыши {kind}: {pitch}°, нужен больше нуля")
    overhang = _overhang(overhang_m, styled.overhang_m, base.overhang_m)
    gable = base.gable_overhang_m
    if kind in GABLE_ROOFS and styled.gable_overhang_m is not None:
        gable = styled.gable_overhang_m
    return base.model_copy(update={"pitch_deg": pitch, "overhang_m": overhang,
                                   "gable_overhang_m": gable})


def _overhang(explicit: float | None, styled: float | None, current: float) -> float:
    """Свес: явный, иначе стиля, иначе прежний."""
    if explicit is not None:
        return explicit
    return current if styled is None else styled


def _grid(rng: random.Random, styled: StyleRule,
          wanted: WindowGrid | None) -> WindowGrid | None:
    """Схема переплёта: явная, иначе по весам стиля, иначе None — прежняя сетка cols × rows."""
    if wanted is not None:
        return wanted
    return WindowGrid(_pick(rng, styled.window_grid)) if styled.window_grid else None


def _facade(facade, spec: HouseSpec, grid: WindowGrid | None, cfg: Config):
    """Сторона с новым переплётом и пересчитанными выводимыми элементами; проёмы — как были."""
    base = [with_grid(e, grid) for e in derive.base(facade.elements)]
    return place(facade, base, derive.flags(facade.elements), (spec, cfg))


def place(facade: SideFacade, base: list[Element], marks: derive.Flags,
          context: tuple[HouseSpec, Config]) -> SideFacade:
    """Общая привязка декора после правок. Навес относится только к своей стороне."""
    spec, cfg = context
    wall = Wall(spec, facade.side.length_m, cfg.derive, side=facade.side.index)
    placed = derive.place(base, marks, wall)
    return facade.model_copy(update={"elements": placed})


def with_grid(element: Element, grid: WindowGrid | None) -> Element:
    """Окно с новым переплётом: ARCH_FAN делает окно арочным, остальные схемы — прямоугольным.

    Окна, чья форма задана планом (панорамное, угловое, ленточное, по скату, круглое), её
    сохраняют: рестайлинг меняет только переплёт, а не проём (gf#527).
    """
    if element.cls is not ElementClass.WINDOW or grid is None:
        return element
    variant = element.variant or OpeningVariant()
    if variant.kind in FIXED_WINDOW_KINDS:
        kind = variant.kind
    else:
        kind = VariantKind.ARCH if grid is WindowGrid.ARCH_FAN else VariantKind.REGULAR
    return element.model_copy(update={"variant": variant.model_copy(
        update={"kind": kind, "muntin": grid})})


def _pick(rng: random.Random, weights: dict) -> str:
    """Ключ по весам стиля: `rng.choices` берёт один с вероятностью его веса."""
    keys = list(weights)
    return rng.choices(keys, [weights[key] for key in keys])[0]
