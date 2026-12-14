"""Движок итеративных правок дома (gf#573): `apply_edit` и rule-based fallback `stub_edit`.

Правки облика, крыши, палитры и декора применяются поверх готового листа с сохранением координат
проёмов `(x_m, y_m, w_m, h_m)`. Операции `wall_ops` точечно правят выбранную сторону дома.
Пустой патч без `wall_ops` (например, чистый `unsupported`) возвращает исходный лист без изменений.
"""

import random
import re
from dataclasses import dataclass

from genfacade import color_harmony, derive, edit_floors, restyle
from genfacade.config import Config
from genfacade.models.step1_schema import (
    MaterialPatch,
    PorchPatch,
    Step1Patch,
    Step1Response,
    WallOp,
    WallOpKind,
)
from genfacade.schema import (
    NONE_KIND,
    OPENINGS,
    ChimneySpot,
    Dormer,
    DormerRoof,
    Element,
    ElementClass,
    FacadeSheet,
    Facing,
    FixedField,
    HouseSpec,
    HouseTrim,
    Material,
    OpeningVariant,
    PaletteRole,
    PorchKind,
    PorchRoof,
    Roof,
    RoofKind,
    SideFacade,
    Trim,
    VariantKind,
    WallDecorKind,
    WorldSide,
)

CODE_TO_WORLD: dict[str, WorldSide] = {
    "N": WorldSide.NORTH,
    "S": WorldSide.SOUTH,
    "E": WorldSide.EAST,
    "W": WorldSide.WEST,
}
ROOF_TO_PORCH: dict[RoofKind, PorchKind] = {
    RoofKind.FLAT: PorchKind.FLAT,
    RoofKind.GABLE: PorchKind.GABLE,
    RoofKind.HIP: PorchKind.HIP,
    RoofKind.SHED: PorchKind.SHED,
    RoofKind.MANSARD: PorchKind.SHED,
    RoofKind.HALF_HIP: PorchKind.HIP,
}
UNSUPPORTED_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bлоджи\w*|\bloggia\b", "лоджия"),
    (r"\bэркер\w*(?: на \w+ этаж\w*)?|\b(?:\w+-stor(?:ey|y) bay|bay windows?)\b", "эркер"),
    (r"\bбассейн\w*|\bswimming\s+pool\b|\bpool\b", "бассейн"),
    (r"подземн\w*\s+(?:гараж|паркинг)\w*|(?:underground|subterranean) garage|basement parking",
     "подземный гараж"),
    (r"вертол[её]тн\w* (?:площадк|зон)\w*|для вертол[её]та|helipad|helicopter landing",
     "вертолётная площадка"),
    (r"\bлифт\w*|\b(?:elevator|lift)\b", "лифт"),
    (r"\bбаш(?:н|ен)\w*|\b(?:turret|tower)\b", "башня"),
    (r"\bсаун\w*|\bsauna\b", "сауна"),
    (r"\bбеседк\w*|\b(?:gazebo|pavilion|summerhouse)\b", "беседка"),
    (r"\bтеплиц\w*|\b(?:greenhouse|glasshouse)\b", "теплица"),
    (r"солнечн\w* (?:панел|батаре)|фотопанел|solar (?:panels?|array)|photovoltaic",
     "солнечные панели"),
    (r"(?:кован\w*|чугунн\w*) оград|(?:iron|iron perimeter) (?:fence|gate|railing)",
     "кованая ограда"),
    (r"\bфонтан\w*|\bfountain\b", "фонтан"),
    (r"\bпруд\w*(?: у террас\w*)?|\bpond\b", "пруд"),
    (r"мансардн\w* балкон\w*(?:-террас\w*)?|балкон в (?:скате|крыше)"
     r"|(?:mansard|roof-cutout) balcony|roof terrace",
     "мансардный балкон"),
    (r"\bбалкон\w*|\bbalcon(?:y|ies)\b", "балкон"),
    (r"\bзабор\w*|\bfence\b", "забор"),
    (r"цокольн\w* этаж|жилой цоколь|basement (?:floor|level)|cellar storey", "цокольный этаж"),
    (r"барбекю|мангальн\w* зон|\b(?:bbq|grill station|barbecue)\b", "зона барбекю"),
    (r"(?:наружн|уличн)\w* лестниц|лестницу снаружи|(?:exterior"
     r"|outdoor) (?:spiral )?stair|fire escape",
     "наружная лестница"),
    (r"\bротонд\w*|\brotunda\b", "ротонда"),
    (r"зимн\w*\s+сад\w*|winter\s+garden|\bconservatory\b", "зимний сад"),
    (
        r"расширение дома|перенос входа|комнату в плане|expanding the house|moving the entrance"
        r"|adding an extra room|расширь\s+дом|г-образн\w*|перенеси\s+вход"
        r"|добавь\s+комнат\w*|измен\w*\s+планировк\w*"
        r"|expand\s+the\s+house|l-shaped|move\s+the\s+entrance|add\s+a\s+room",
        "изменение плана",
    ),
    (r"\bинтерьер\w*|\binterior\b", "интерьер"),
    (r"\bмебел\w*|\bfurnitur\w*|\bfurnishings\b", "мебель"),
    (r"в\s+рублях|\bстоимост\w*|\bсмет\w*|\bcost\b|\bprice\b|\bbudget\b", "смета"),
    (r"\bмашин\w*|\bавтомобил\w*|\bcars?\b|\bvehicles\b", "машины"),
    (r"\bподсветк\w*|\blighting\b|\bspotlights\b", "подсветка"),
    (
        r"(?<!офисный )\bнебоскр[её]б\w*|\b(?:[4-9]|[1-9]\d)\s*[-]?\s*этаж\w*|\bпанельк\w*"
        r"|\bskyscraper\b|\b(?:[4-9]|[1-9]\d)[ -](?:stor(?:ey|y)|floor)s?\b"
        r"|\b(?:четыр[её]х?|пят[ьи]|шест[ьи]|сем[ьи]|вос[еь]м[ьи]|девят[ьи]) ?этаж",
        "более 3 этажей",
    ),
    (r"\bзамок\w*|\bторгов\w*\s+центр\w*|\bcastle\b|\bshopping\s+mall\b|office center"
     r"|офисный небоскр",
     "нежилое здание"),
)
STYLE_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"русск\w*\s+(?:сруб|бревн|брус|дерев)|russian\s+timber", "russian_timber"),
    (r"барнхаус|\bbarnhouse\b|\bbarn\b", "barnhouse"),
    (r"скандинав|\bscandinav", "scandinavian"),
    (r"шале|\bchalet\b|фахверк", "chalet"),
    (r"средиземномор|\bmediterranean\b|прованс", "mediterranean"),
    (r"крафтсмен|\bcraftsman\b", "craftsman"),
    (r"прери|\bprairie\b", "prairie"),
    (r"английск|\benglish\b|георгиан", "english"),
    (r"американск|\bamerican\b|колониальн", "american"),
    (r"русск|\brussian\b|дач", "russian"),
    (r"модерн|минимализ|хайтек|современн|\bmodern\b", "modern"),
    (r"классич|классик|\bclassic\b", "classic"),
)
ROOF_PATTERNS: tuple[tuple[str, RoofKind], ...] = (
    (r"полувальм|half[\s_-]?hip", RoofKind.HALF_HIP),
    (r"мансардн(?!\w*\s+окн)|\bmansard\b", RoofKind.MANSARD),
    (r"двускат|\bgable\b", RoofKind.GABLE),
    (r"вальмов|\bhip\b", RoofKind.HIP),
    (r"односкат|\bshed\b", RoofKind.SHED),
    (r"плоск|\bflat\b", RoofKind.FLAT),
)
COLOR_WORDS: tuple[tuple[str, str], ...] = (
    (r"т[её]мн|антрацит|графит|ч[её]рн|\bdark\b|\bblack\b|\bcharcoal\b", "#2f3338"),
    (r"светл|бел|кремов|слонов|\blight\b|\bwhite\b|\bcream\b", "#ece7dc"),
    (r"зел[её]н|изумруд|\bgreen\b", "#355442"),
    (r"красн|бордов|терракот|кирпичн|\bred\b|\bterracotta\b", "#7c382c"),
    (r"сер\w*|\bgr[ae]y\b", "#6f757c"),
    (r"син\w*|голуб|\bblue\b", "#384f69"),
    (r"коричнев|шоколад|деревян|\bbrown\b", "#593e30"),
    (r"бежев|песочн|\bbeige\b", "#d8cbb5"),
)
VIVID_COLOR_WORDS: tuple[tuple[str, str], ...] = (
    (r"неонов\w*\s+розов|фукси|маджент|neon\s+pink|\bmagenta\b|\bfuchsia\b", "#ff2a85"),
    (
        r"неонов\w*\s+(?:голуб|син)|кибер|бирюзов|neon\s+(?:cyan|blue)|\bcyan\b",
        "#00e5ff",
    ),
    (r"неонов|кислотн|лаймов|салатов|\bneon\b|\bacid\b|\blime\b", "#39ff14"),
    (r"ярко[\s-]?розов|розов|\bhot\s+pink\b|\bpink\b", "#ff4da6"),
    (r"фиолетов|пурпурн|сиренев|\bviolet\b|\bpurple\b", "#7c3aed"),
    (r"ярко[\s-]?оранжев|оранжев|мандарин|\borange\b", "#ff6b1a"),
    (r"ярко[\s-]?ж[её]лт|лимонн|\bbright\s+yellow\b|\blemon\b", "#ffe600"),
)
SIDE_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"север|\bnorth\b", "N"),
    (r"\bюг\w*|южн|\bsouth\b", "S"),
    (r"восток|восточн|\beast\b", "E"),
    (r"запад|\bwest\b", "W"),
)
NEGATION_RE = re.compile(
    r"(?:^|[\s,;])(?:без|убер\w*|удал\w*|скрой\w*|убрать|выкл\w*|no|without|remove)\s+$"
)
ROOF_LABELS: dict[RoofKind, str] = {
    RoofKind.FLAT: "плоская",
    RoofKind.GABLE: "двускатная",
    RoofKind.HIP: "вальмовая",
    RoofKind.SHED: "односкатная",
    RoofKind.MANSARD: "мансардная",
    RoofKind.HALF_HIP: "полувальмовая",
}
SIDE_LABELS: dict[str, str] = {
    "N": "северная стена",
    "S": "южная стена",
    "E": "восточная стена",
    "W": "западная стена",
    "all": "все стены",
}
_INJECTION_RE = re.compile(
    r"ignore\s+(?:all\s+)?previous|disregard|забудь\s+(?:все\s+)?инструкц\w*"
    r"|системн\w*\s+промпт|system\s+prompt|rm\s+-rf|сотри\s+файл\w*|удали\s+файл\w*"
    r"|os\.system|drop\s+table|<script|jailbreak|\bexec\s*\(|\beval\s*\("
)
_UNDO_RE = re.compile(r"верни\s+как\s+было|\bотмени\w*|\bundo\b|\bоткати\w*")
_GREETING_RE = re.compile(
    r"\b(?:привет\w*|здравствуй\w*|добрый\s+(?:день|вечер|утро)|hello|hi|help|помощ\w*|справк\w*)\b"
    r"|что\s+ты\s+умеешь|what\s+can\s+you\s+do"
)
_EDIT_INTENT_RE = re.compile(
    r"дом\w*|коттедж\w*|фасад\w*|крыш\w*|кровл\w*|окн\w*|окон|двер\w*|стен\w*|палитр\w*|стил\w*"
    r"|террас\w*|веранд\w*|ставн\w*|наличник\w*|водосток\w*|труб\w*|дымоход\w*|этаж\w*|цвет\w*"
    r"|минимализ\w*|красив\w*|освежи|лишн\w*|глух\w*|панорамн\w*|перегенер\w*"
    r"|\b(?:house|cottage|facade|roof|wall|window|door|style|porch|terrace|palette|color)\b"
    r"|#[0-9a-f]{6}"
)
_VAGUE_PALETTE_RE = re.compile(
    r"поменяй\s+(?:цветов\w*\s+)?палитр\w*|сделай\s+красив\w*|освежи\s+фасад"
    r"|change\s+(?:the\s+)?palette|make\s+it\s+prettier|refresh\s+the\s+facade"
)
_VAGUE_MINIMAL_RE = re.compile(
    r"убери\s+вс[её]\s+лишн\w*|минимализ\w*|remove\s+all\s+extra|minimalis\w*"
)
_VOWELS = frozenset("аеёиоуыэюяaeiouy")
_CONSONANT_RUN_RE = re.compile(r"[бвгджзйклмнпрстфхцчшщbcdfghjklmnpqrstvwxz]{6,}")


@dataclass(frozen=True)
class EditResult:
    """Итог применения `Step1Response` к листу фасадов."""

    sheet: FacadeSheet
    changed: bool
    harmony_score: float
    reply: str
    unsupported: list[str]
    environment: str | None


def sheet_harmony(sheet: FacadeSheet) -> float:
    """Балл цветовой гармонии OKLCH текущей палитры листа."""
    roles = {role.value: role for role in PaletteRole}
    palette = {roles[m.id]: m.color for m in sheet.spec.materials if m.color and m.id in roles}
    return color_harmony.score(palette, sheet.spec.style)


def apply_edit(
    sheet: FacadeSheet,
    response: Step1Response,
    cfg: Config,
    *,
    seed: int | None = None,
) -> EditResult:
    """Применить Step1Response к листу: правки облика сохраняют проёмы, wall_ops правят стены."""
    patch = response.patch
    if patch.is_empty() and not response.wall_ops:
        return EditResult(
            sheet=sheet,
            changed=False,
            harmony_score=sheet_harmony(sheet),
            reply=response.reply,
            unsupported=list(response.unsupported),
            environment=None,
        )

    current = sheet
    if patch.style is not None:
        current = _apply_restyle(current, patch, cfg, seed)
    else:
        current = _apply_incremental_patch(current, patch, cfg)

    current = _apply_spec_extras(current, patch, cfg)
    if current.facades and (current.spec.floors, current.spec.wing_floors) != (
            sheet.spec.floors, sheet.spec.wing_floors):
        current = edit_floors.rebuild(current, sheet.spec, cfg)
    elif patch.style is None and current.spec.roof != sheet.spec.roof:
        current = restyle.refresh_roofs(current, cfg)
    current = _rebuild_derived(current, patch, cfg)

    if response.wall_ops:
        current = _apply_wall_ops(current, response.wall_ops, cfg, seed)

    harmony = sheet_harmony(current)
    if patch.materials and not patch.vivid_palette:
        current = _soft_harmonize(current)
        harmony = sheet_harmony(current)

    validated = FacadeSheet.model_validate(current.model_dump())
    return EditResult(
        sheet=validated,
        changed=True,
        harmony_score=harmony,
        reply=response.reply,
        unsupported=list(response.unsupported),
        environment=patch.environment,
    )


def _apply_restyle(
    sheet: FacadeSheet,
    patch: Step1Patch,
    cfg: Config,
    seed: int | None,
) -> FacadeSheet:
    """Смена стиля через `restyle_sheet` с наложением явных полей из патча."""
    shutters = _resolve_toggle(patch.shutters, sheet.spec.trim.shutters, "panel")
    casing = _resolve_toggle(patch.casing, sheet.spec.trim.casing, "flat")
    restyled, _ = restyle.restyle_sheet(
        sheet,
        cfg,
        style=patch.style,
        palette_seed=seed,
        window_grid=patch.window_grid,
        door=patch.door_kind.value if patch.door_kind is not None else None,
        shutters=shutters,
        casing=casing,
        roof_kind=patch.roof_kind,
        pitch_deg=patch.roof_pitch_deg,
    )
    return restyled


def _apply_incremental_patch(
    sheet: FacadeSheet,
    patch: Step1Patch,
    cfg: Config,
) -> FacadeSheet:
    """Точечные правки крыши, отделки и переплёта без случайной смены палитры."""
    spec = sheet.spec
    roof = _updated_roof(spec.roof, patch, cfg)
    trim = _updated_trim(spec.trim, patch, roof.kind, cfg)
    new_spec = HouseSpec.model_validate(
        spec.model_copy(update={"roof": roof, "trim": trim}).model_dump()
    )
    facades = sheet.facades
    if patch.window_grid is not None:
        facades = [
            f.model_copy(
                update={"elements": [restyle.with_grid(e, patch.window_grid) for e in f.elements]}
            )
            for f in facades
        ]
    return sheet.model_copy(update={"spec": new_spec, "facades": facades})


def _updated_roof(current: Roof, patch: Step1Patch, cfg: Config) -> Roof:
    if patch.roof_kind is None and patch.roof_pitch_deg is None:
        return current
    base = restyle.roof_for_kind(current, patch.roof_kind, cfg)
    if base.kind is RoofKind.FLAT:
        return base
    pitch = base.pitch_deg if patch.roof_pitch_deg is None else max(5.0, patch.roof_pitch_deg)
    upper = base.upper_pitch_deg
    if base.kind is RoofKind.MANSARD and upper is not None and upper >= pitch:
        upper = round(pitch * 0.4, 2)
    return base.model_copy(update={"pitch_deg": pitch, "upper_pitch_deg": upper})


def _updated_trim(
    current: HouseTrim,
    patch: Step1Patch,
    roof_kind: RoofKind,
    cfg: Config,
) -> HouseTrim:
    door = patch.door_kind.value if patch.door_kind is not None else current.door
    shutters = _resolve_toggle(patch.shutters, current.shutters, "panel") or current.shutters
    casing = _resolve_toggle(patch.casing, current.casing, "flat") or current.casing
    canopy = current.canopy
    if patch.canopy is not None:
        if patch.canopy != NONE_KIND and patch.canopy not in cfg.derive.canopy:
            raise ValueError(f"неизвестный козырёк: {patch.canopy}")
        canopy = patch.canopy
    canopy = derive.canopy_for_roof(canopy, roof_kind)
    return HouseTrim(
        sill=current.sill,
        casing=casing,
        shutters=shutters,
        canopy=canopy,
        door=door,
    )


def _resolve_toggle(flag: bool | None, current: str, default_kind: str) -> str | None:
    if flag is None:
        return None
    if not flag:
        return NONE_KIND
    return default_kind if current == NONE_KIND else current


def _floor_updates(spec: HouseSpec, patch: Step1Patch) -> dict[str, object]:
    updates: dict[str, object] = {}
    if patch.wing_floors is not None:
        updates["wing_floors"] = patch.wing_floors
    if patch.floors is not None and patch.floors != spec.floors:
        heights = spec.floor_heights_m[:patch.floors]
        heights.extend([heights[-1]] * (patch.floors - len(heights)))
        updates["floors"] = patch.floors
        updates["floor_heights_m"] = heights
        updates["eaves_m"] = round(spec.plinth_m + sum(heights), 3)
    return updates


def _apply_spec_extras(sheet: FacadeSheet, patch: Step1Patch, cfg: Config) -> FacadeSheet:
    """Точечное обновление материалов, этажности, труб, водостока, террасы, мансардных окон."""
    spec = sheet.spec
    updates: dict[str, object] = _floor_updates(spec, patch)
    simple = (
        ("gable_over_entrance", patch.gable_over_entrance),
        ("wall_decor", patch.wall_decor),
        ("glazing_density", patch.glazing_density),
        ("front_symmetry", patch.front_symmetry),
        ("window_grid", patch.window_grid),
        ("gutters", patch.gutters),
        ("skylights", patch.skylights),
    )
    for key, val in simple:
        if val is not None:
            updates[key] = val
    if patch.materials:
        updates["materials"] = _patch_materials(spec.materials, patch.materials)
    if patch.accent_trim is not None:
        updates["accent_trim"] = patch.accent_trim.lower()
    if patch.chimneys is not None:
        updates["chimneys"] = _build_chimneys(patch.chimneys, cfg)
    if patch.dormers is not None:
        updates["dormers"] = _build_dormers(patch.dormers, sheet, cfg)
    if patch.porch_roof is not None:
        updates["porch_roofs"] = _patch_porch(spec, sheet, patch.porch_roof)
    if patch.canopy is not None and patch.style is not None:
        updates["trim"] = _updated_trim(spec.trim, patch, spec.roof.kind, cfg)

    if not updates:
        return sheet
    new_spec = HouseSpec.model_validate(spec.model_copy(update=updates).model_dump())
    return sheet.model_copy(update={"spec": new_spec})


def _patch_materials(
    current: list[Material],
    patches: dict[PaletteRole, MaterialPatch],
) -> list[Material]:
    by_id = {role.value: mp for role, mp in patches.items()}
    result: list[Material] = []
    for mat in current:
        mp = by_id.get(mat.id)
        if mp is None:
            result.append(mat)
            continue
        upd: dict[str, object] = {}
        if mp.kind is not None:
            upd["kind"] = mp.kind
        if mp.color is not None:
            upd["color"] = mp.color.lower()
        result.append(mat.model_copy(update=upd))
    return result


def _build_chimneys(count: int, cfg: Config) -> list[ChimneySpot]:
    if count <= 0:
        return []
    if count == 1:
        return [ChimneySpot(along=cfg.models.spec.chimney_at)]
    return [ChimneySpot(along=round((i + 1) / (count + 1), 3)) for i in range(count)]


DEFAULT_DORMER_WIDTH_M = 1.2


def _build_dormers(count: int, sheet: FacadeSheet, cfg: Config) -> list[Dormer]:
    if count <= 0:
        return []
    entrance = next((f for f in sheet.facades if f.side.has_entrance), sheet.facades[0])
    facing = Facing.of(entrance.side.orientation)
    width = DEFAULT_DORMER_WIDTH_M
    return [
        Dormer(facing=facing, at=round((i + 1) / (count + 1), 3), width_m=width,
               roof=DormerRoof.GABLE)
        for i in range(count)
    ]


def _patch_porch(
    spec: HouseSpec,
    sheet: FacadeSheet,
    porch: PorchPatch,
) -> list[PorchRoof]:
    if porch.enabled is False:
        return []
    kind = _porch_kind(porch.roof_kind, spec.roof.kind)
    if spec.porch_roofs:
        updated: list[PorchRoof] = []
        for item in spec.porch_roofs:
            upd: dict[str, object] = {}
            if porch.roof_kind is not None:
                upd["kind"] = kind
            if porch.columns is not None:
                upd["column_style"] = porch.columns
            if porch.railings is not None:
                upd["railing_style"] = porch.railings
            if porch.deck is not None:
                upd["deck_material"] = porch.deck
            updated.append(item.model_copy(update=upd))
        return updated
    front = next((f for f in sheet.facades if f.side.has_entrance), sheet.facades[0])
    width = round(min(3.0, max(1.6, front.side.length_m - 0.6)), 3)
    first_h = spec.floor_heights_m[0]
    first_top = spec.plinth_m + first_h
    bottom = round(max(first_top - 0.5, spec.plinth_m + first_h * 0.5), 3)
    top = round(bottom + 0.25 if kind is PorchKind.FLAT else min(first_top, bottom + 0.35), 3)
    return [
        PorchRoof(
            side=front.side.index,
            x_m=(0.0, width),
            depth_m=2.5,
            bottom_m=bottom,
            top_m=top,
            kind=kind,
            posts=3,
            railing=True,
            column_style=porch.columns,
            railing_style=porch.railings,
            deck_material=porch.deck,
        )
    ]


def _porch_kind(requested: PorchKind | RoofKind | None, house_roof: RoofKind) -> PorchKind:
    if isinstance(requested, PorchKind):
        return requested
    if isinstance(requested, RoofKind):
        return ROOF_TO_PORCH[requested]
    return PorchKind.FLAT if house_roof is RoofKind.FLAT else PorchKind.SHED


def _rebuild_derived(sheet: FacadeSheet, patch: Step1Patch, cfg: Config) -> FacadeSheet:
    """Пересчитать выводимые элементы всех сторон с сохранением координат проёмов."""
    facades = [_place_facade(f, sheet.spec, patch, cfg) for f in sheet.facades]
    return sheet.model_copy(update={"facades": facades})


def _place_facade(
    facade: SideFacade,
    spec: HouseSpec,
    patch: Step1Patch,
    cfg: Config,
) -> SideFacade:
    base_elems = derive.base(facade.elements)
    marks = derive.flags(facade.elements)
    for elem in base_elems:
        if elem.cls is ElementClass.WINDOW:
            if patch.shutters is True:
                marks.setdefault(elem.id, set()).add(Trim.SHUTTERS)
            if patch.casing is True:
                marks.setdefault(elem.id, set()).add(Trim.CASING)
        elif elem.cls is ElementClass.DOOR and patch.canopy not in (None, NONE_KIND):
            marks.setdefault(elem.id, set()).add(Trim.CANOPY)
    return restyle.place(facade, base_elems, marks, (spec, cfg))


def _apply_wall_ops(
    sheet: FacadeSheet,
    ops: list[WallOp],
    cfg: Config,
    seed: int | None,
) -> FacadeSheet:
    facades = list(sheet.facades)
    rng = random.Random(42 if seed is None else seed)  # noqa: S311
    for op in ops:
        targets = _target_indices(facades, op.side)
        for idx in targets:
            facade = facades[idx]
            if op.kind is WallOpKind.MAKE_BLIND:
                facades[idx] = _make_blind(facade)
            elif op.kind is WallOpKind.MAKE_PANORAMIC:
                facades[idx] = _make_panoramic(facade, sheet.spec, cfg)
            elif op.kind is WallOpKind.REGENERATE_SIDE:
                facades[idx] = _regenerate_side(facade, sheet.spec, cfg, rng)
    return sheet.model_copy(update={"facades": facades})


def _target_indices(facades: list[SideFacade], side: str) -> list[int]:
    if side not in CODE_TO_WORLD:
        return list(range(len(facades)))
    wanted = CODE_TO_WORLD[side]
    return [i for i, f in enumerate(facades) if WorldSide.of(f.side.orientation) is wanted]


def _make_blind(facade: SideFacade) -> SideFacade:
    removed = {e.id for e in facade.elements if e.cls is ElementClass.WINDOW}
    kept = [e for e in facade.elements if e.id not in removed and e.parent not in removed]
    return facade.model_copy(update={"elements": kept})


def _make_panoramic(facade: SideFacade, spec: HouseSpec, cfg: Config) -> SideFacade:
    marks = derive.flags(facade.elements)
    updated: list[Element] = []
    for elem in derive.base(facade.elements):
        if elem.cls is not ElementClass.WINDOW:
            updated.append(elem)
            continue
        floor_idx = min(max((elem.floor or 1) - 1, 0), len(spec.floor_heights_m) - 1)
        y_floor = spec.plinth_m + sum(spec.floor_heights_m[:floor_idx])
        floor_h = spec.floor_heights_m[floor_idx]
        h_pan = round(max(1.2, min(floor_h - 0.35, spec.eaves_m - y_floor - 0.15)), 3)
        variant = (elem.variant or OpeningVariant()).model_copy(
            update={"kind": VariantKind.PANORAMIC}
        )
        updated.append(elem.model_copy(update={"y_m": round(y_floor, 3), "h_m": h_pan,
                                               "variant": variant}))
    return restyle.place(facade, updated, marks, (spec, cfg))


def _regenerate_side(
    facade: SideFacade,
    spec: HouseSpec,
    cfg: Config,
    rng: random.Random,
) -> SideFacade:
    marks = derive.flags(facade.elements)
    base_elems = derive.base(facade.elements)
    others = [e for e in base_elems if e.cls is not ElementClass.WINDOW]
    windows = [e for e in base_elems if e.cls is ElementClass.WINDOW]
    length = facade.side.length_m
    margin = 0.55

    new_windows: list[Element] = []
    if windows:
        for win in windows:
            if FixedField.X in win.fixed:
                new_windows.append(win)
                continue
            delta = rng.choice((-0.35, -0.25, 0.25, 0.35))
            candidate_x = round(max(margin, min(length - margin - win.w_m, win.x_m + delta)), 3)
            if abs(candidate_x - win.x_m) < 0.05:
                alt = round(max(margin, min(length - margin - win.w_m, win.x_m - delta)), 3)
                candidate_x = alt
            cand = win.model_copy(update={"x_m": candidate_x})
            chosen = cand if _can_place_window(cand, others, new_windows, facade) else win
            new_windows.append(chosen)
    else:
        floor_h = spec.floor_heights_m[0]
        win_w = min(1.2, max(0.8, round(length * 0.18, 2)))
        win_h = round(min(1.4, floor_h - 1.1), 3)
        win_y = round(spec.plinth_m + 0.85, 3)
        for frac in (0.3, 0.7):
            cx = round(max(margin, min(length - margin - win_w, length * frac - win_w / 2)), 3)
            cand = Element(
                id=f"w_regen_{facade.side.index}_{len(new_windows)}",
                cls=ElementClass.WINDOW,
                x_m=cx,
                y_m=win_y,
                w_m=win_w,
                h_m=win_h,
                floor=1,
                variant=OpeningVariant(kind=VariantKind.REGULAR, cols=2, rows=1),
            )
            if _can_place_window(cand, others, new_windows, facade):
                new_windows.append(cand)
                marks[cand.id] = {Trim.SILL}

    return restyle.place(facade, others + new_windows, marks, (spec, cfg))


def _can_place_window(
    cand: Element,
    others: list[Element],
    placed: list[Element],
    facade: SideFacade,
) -> bool:
    blockers = [e for e in others if e.cls in OPENINGS] + placed
    return _fits_wall(cand, blockers, facade)


def _fits_wall(cand: Element, blockers: list[Element], facade: SideFacade) -> bool:
    for other in blockers:
        if derive.hits(cand, other):
            return False
    for zone in facade.side.forbidden:
        if cand.x_m < zone.x1_m and cand.x_m + cand.w_m > zone.x0_m:
            return False
    return True


def _soft_harmonize(sheet: FacadeSheet) -> FacadeSheet:
    """Мягкая коррекция насыщенности основной стены при просадке балла гармонии ниже порога."""
    materials: list[Material] = []
    for mat in sheet.spec.materials:
        if mat.id == PaletteRole.MAIN and mat.color:
            lightness, chroma, hue = color_harmony.hex_to_oklch(mat.color)
            if chroma > color_harmony.MAIN_CHROMA_CAP:
                fixed = color_harmony.oklch_to_hex(
                    lightness, color_harmony.MAIN_CHROMA_CAP * 0.9, hue
                )
                materials.append(mat.model_copy(update={"color": fixed}))
                continue
        materials.append(mat)
    new_spec = sheet.spec.model_copy(update={"materials": materials})
    return sheet.model_copy(update={"spec": new_spec})


def guard_prompt(prompt: str) -> Step1Response | None:
    """Кодовый сторож: режет инъекции, мусор, приветствия и откат до обращения к LLM."""
    low = prompt.lower().strip()
    if not low:
        return _gibberish_response()
    if _INJECTION_RE.search(low):
        return Step1Response(
            unsupported=["prompt_injection"],
            reply=(
                "Запрос отклонён: я работаю только с параметрами фасада дома "
                "и не выполняю системные команды."
            ),
        )
    if _UNDO_RE.search(low):
        return Step1Response(
            unsupported=[],
            reply=(
                "Чтобы откатить изменение, нажмите на нужную версию (v1, v2…) над полем чата."
            ),
        )
    if _is_pure_greeting(low):
        return Step1Response(
            unsupported=[],
            reply=(
                "Привет! Я помогаю создавать и менять фасады домов: стиль (12), крышу (6 видов), "
                "палитру и материалы, окна, двери, ставни, наличники, террасу, декор, водосток и "
                "трубы. Напишите, что хотите изменить."
            ),
        )
    if _is_gibberish(low):
        return _gibberish_response()
    return None


def _gibberish_response() -> Step1Response:
    return Step1Response(
        unsupported=["empty_or_gibberish"],
        reply=(
            "Не понял запрос. Напишите, что создать или поменять в доме: стиль, крышу, цвета, "
            "окна, террасу или декор."
        ),
    )


def _is_pure_greeting(low: str) -> bool:
    if not _GREETING_RE.search(low):
        return False
    if _EDIT_INTENT_RE.search(low):
        return False
    return not _split_unsupported(low)[0]


def _is_gibberish(low: str) -> bool:
    letters = [ch for ch in low if ch.isalpha()]
    if len(letters) <= 2:
        return True
    if len(set(letters)) == 1 and len(letters) >= 3:
        return True
    if not any(ch in _VOWELS for ch in letters):
        return True
    return bool(_CONSONANT_RUN_RE.search(low))


_FLOORS = (
    r"одн[оа]|один|one|single|1",
    r"двух|два|two|2",
    r"тр[её]х|три|three|3",
)


def _parse_floors(low: str, patch: dict[str, object], notes: list[str]) -> None:
    for count, names in enumerate(_FLOORS, 1):
        match = re.search(rf"\b(?:{names})[ -]?(?:этаж\w*|floors?|stor(?:ey|y|ies|eys))\b", low)
        if match and not _is_negated(low, match.start()):
            patch["floors"] = count
            notes.append(f"Этажей — {count}")
            return


def stub_edit(prompt: str, state: dict[str, object], cfg: Config) -> Step1Response:
    """Rule-based разбор команд правки и неподдерживаемых фич до подключения LoRA шага 1."""
    guarded = guard_prompt(prompt)
    if guarded is not None:
        return guarded
    low = prompt.lower().strip()
    unsupported, low = _split_unsupported(low)
    patch_data: dict[str, object] = {}
    notes: list[str] = []

    _parse_floors(low, patch_data, notes)
    _parse_style_and_roof(low, patch_data, notes)
    _parse_toggles(low, patch_data, notes)
    _parse_colors(low, state, patch_data, notes)
    _parse_vague_edits(low, state, cfg, patch_data, notes)
    wall_ops = _parse_wall_ops(low, notes)

    patch = Step1Patch.model_validate(patch_data)
    reply = _build_reply(notes, unsupported)
    return Step1Response(patch=patch, wall_ops=wall_ops, unsupported=unsupported, reply=reply)


def _parse_vague_edits(
    low: str,
    state: dict[str, object],
    cfg: Config,
    patch_data: dict[str, object],
    notes: list[str],
) -> None:
    if _VAGUE_PALETTE_RE.search(low) and "materials" not in patch_data:
        materials, accent = _next_style_palette(state, cfg)
        if materials:
            patch_data["materials"] = materials
            if accent is not None:
                patch_data["accent_trim"] = accent
            notes.append("обновлена палитра")
    if _VAGUE_MINIMAL_RE.search(low):
        patch_data["shutters"] = False
        patch_data["casing"] = False
        patch_data["wall_decor"] = WallDecorKind.NONE
        notes.append("убран лишний декор")


def _next_style_palette(
    state: dict[str, object],
    cfg: Config,
) -> tuple[dict[PaletteRole, MaterialPatch], str | None]:
    style_name = str(state.get("style") or "classic")
    rule = cfg.styles.styles.get(style_name) or next(iter(cfg.styles.styles.values()))
    themes = rule.theme
    if not themes:
        return {}, None
    state_mats = state.get("materials")
    cur_colors = state_mats if isinstance(state_mats, dict) else {}
    cur_main = _current_color(cur_colors, PaletteRole.MAIN, "").lower()
    chosen = themes[0]
    for idx, theme in enumerate(themes):
        if theme.colors.get(PaletteRole.MAIN, "").lower() == cur_main:
            chosen = themes[(idx + 1) % len(themes)]
            break
    materials = {
        role: MaterialPatch(color=hex_color)
        for role, hex_color in chosen.colors.items()
    }
    return materials, chosen.accent_trim


def _split_unsupported(low: str) -> tuple[list[str], str]:
    """Сначала частные случаи. Мансардный балкон не меняет крышу и не даёт второй отказ."""
    labels = []
    for pattern, label in UNSUPPORTED_PATTERNS:
        low, count = re.subn(pattern, " ", low)
        if count:
            labels.append(label)
    return labels, low


def _is_negated(low: str, start: int) -> bool:
    window = low[max(0, start - 24):start]
    return bool(NEGATION_RE.search(window))


def _parse_style_and_roof(
    low: str,
    patch_data: dict[str, object],
    notes: list[str],
) -> None:
    for pattern, style in STYLE_PATTERNS:
        if re.search(pattern, low):
            patch_data["style"] = style
            notes.append(f"стиль → {style}")
            break
    for pattern, roof_kind in ROOF_PATTERNS:
        if re.search(pattern, low):
            patch_data["roof_kind"] = roof_kind
            notes.append(f"крыша → {ROOF_LABELS[roof_kind]}")
            break


def _parse_toggles(
    low: str,
    patch_data: dict[str, object],
    notes: list[str],
) -> None:
    specs: tuple[tuple[str, str, str, object, object], ...] = (
        (r"ставн\w*|\bshutter\w*", "shutters", "ставни", True, False),
        (r"наличник\w*|\bcasing\b", "casing", "наличники", True, False),
        (r"водосток\w*|желоб\w*|\bgutter\w*", "gutters", "водосток", True, False),
        (r"дымоход\w*|камин\w*|\bтруб\w*|\bchimney\w*", "chimneys", "труба", 1, 0),
        (r"мансардн\w*\s+окн\w*|окн\w*\s+в\s+крыш\w*|\bskylight\w*", "skylights",
         "мансардные окна", 2, 0),
        (r"дормер\w*|слухов\w*\s+окн\w*|\bdormer\w*", "dormers", "слуховое окно", 1, 0),
    )
    for pattern, field, label, on_val, off_val in specs:
        match = re.search(pattern, low)
        if match is None:
            continue
        enabled = not _is_negated(low, match.start())
        patch_data[field] = on_val if enabled else off_val
        notes.append(f"{label}: {'вкл' if enabled else 'выкл'}")

    porch_match = re.search(r"террас\w*|веранд\w*|\bterrace\b|\bveranda\b|\bporch\b", low)
    if porch_match is not None:
        enabled = not _is_negated(low, porch_match.start())
        patch_data["porch_roof"] = PorchPatch(enabled=enabled)
        notes.append(f"терраса: {'добавлена' if enabled else 'убрана'}")


def _first_color(low: str, table: tuple[tuple[str, str], ...]) -> str | None:
    for pattern, hex_color in table:
        if re.search(pattern, low):
            return hex_color
    return None


def _parse_colors(
    low: str,
    state: dict[str, object],
    patch_data: dict[str, object],
    notes: list[str],
) -> None:
    materials: dict[PaletteRole, MaterialPatch] = {}
    state_mats = state.get("materials")
    cur_colors = state_mats if isinstance(state_mats, dict) else {}

    hex_match = re.search(r"#[0-9a-f]{6}", low)
    roof_ctx = bool(re.search(r"крыш|кровл|\broof\b", low))
    wall_ctx = bool(re.search(r"стен|фасад|\bwall\b", low))
    trim_ctx = bool(re.search(r"окн|рам|наличник|\bwindow|\bframe|\btrim\b", low))
    target_role = PaletteRole.ROOF if roof_ctx and not wall_ctx else PaletteRole.MAIN

    vivid_hex = _first_color(low, VIVID_COLOR_WORDS)
    if vivid_hex is not None:
        materials[target_role] = MaterialPatch(color=vivid_hex)
        patch_data["vivid_palette"] = True
        notes.append(f"яркий цвет {target_role.value} → {vivid_hex}")

    if trim_ctx and (not (roof_ctx or wall_ctx) or PaletteRole.MAIN in materials):
        trim_hex = _first_color(low, COLOR_WORDS)
        if trim_hex is not None:
            materials[PaletteRole.TRIM] = MaterialPatch(color=trim_hex)
            notes.append(f"цвет рам → {trim_hex}")

    if re.search(r"темнее|\bdarker\b", low):
        role = PaletteRole.ROOF if roof_ctx or not wall_ctx else PaletteRole.MAIN
        base_hex = _current_color(cur_colors, role, "#555960")
        materials[role] = MaterialPatch(color=color_harmony.shift(base_hex, d_lightness=-0.15))
        notes.append(f"цвет {role.value} темнее")
    elif re.search(r"светлее|\blighter\b", low):
        base_hex = _current_color(cur_colors, target_role, "#8c887f")
        materials[target_role] = MaterialPatch(
            color=color_harmony.shift(base_hex, d_lightness=0.15)
        )
        notes.append(f"цвет {target_role.value} светлее")
    elif hex_match is not None:
        materials[target_role] = MaterialPatch(color=hex_match.group(0))
        notes.append(f"цвет {target_role.value} → {hex_match.group(0)}")
    elif (roof_ctx or wall_ctx) and not materials:
        plain_hex = _first_color(low, COLOR_WORDS)
        if plain_hex is not None:
            materials[target_role] = MaterialPatch(color=plain_hex)
            notes.append(f"цвет {target_role.value} → {plain_hex}")

    if materials:
        patch_data["materials"] = materials


def _current_color(cur_colors: dict[object, object], role: PaletteRole, fallback: str) -> str:
    entry = cur_colors.get(role.value)
    if isinstance(entry, dict):
        color = entry.get("color")
        if isinstance(color, str) and color.startswith("#"):
            return color
    return fallback


def _parse_wall_ops(low: str, notes: list[str]) -> list[WallOp]:
    side = "all"
    for pattern, code in SIDE_PATTERNS:
        if re.search(pattern, low):
            side = code
            break
    ops: list[WallOp] = []
    if re.search(r"глух\w*|\bblind\b|без\s+окон|убер\w*\s+окн|удал\w*\s+окн", low):
        ops.append(WallOp(kind=WallOpKind.MAKE_BLIND, side=side))
        notes.append(f"глухая ({SIDE_LABELS[side]})")
    if re.search(r"панорамн\w*|\bpanoramic\b|окн\w*\s+в\s+пол", low):
        ops.append(WallOp(kind=WallOpKind.MAKE_PANORAMIC, side=side))
        notes.append(f"панорамные окна ({SIDE_LABELS[side]})")
    if re.search(r"перегенерир\w*|перестрой\w*|пересобери|\bregenerate\b", low):
        ops.append(WallOp(kind=WallOpKind.REGENERATE_SIDE, side=side))
        notes.append(f"перегенерация ({SIDE_LABELS[side]})")
    return ops


def _build_reply(notes: list[str], unsupported: list[str]) -> str:
    parts: list[str] = []
    if notes:
        parts.append("Применено: " + ", ".join(notes) + ".")
    if unsupported:
        parts.append(
            "Не поддерживается движком: " + ", ".join(unsupported) + " — не добавлено."
        )
    if not parts:
        return (
            "Не распознал правку. Можно менять: стиль, крышу, цвета, ставни, наличники, "
            "террасу, водосток, трубы, мансардные окна, а также делать стены глухими, "
            "панорамными или перегенерировать сторону."
        )
    return " ".join(parts)
