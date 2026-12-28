"""Детерминированные рецепты витрины. Поиск выполняется только по запросу слота."""

from dataclasses import dataclass

from lume import contracts, data
from lume.contracts.style_palettes import all_style_rules
from lume.data.rooms import ATTIC_WINDOW_ROOFS

from .showcase import CertifiedHouse, _options, canonical_seed, certify

_RULES = all_style_rules()
_WINGS = (
    data.Template.L,
    data.Template.T,
    data.Template.U,
    data.Template.BAY,
    data.Template.EXTENSION,
)
_PRIORITIES = tuple(p for p in contracts.YardPriority if p is not contracts.YardPriority.BALANCED)


@dataclass(frozen=True)
class GallerySlot:
    slot_id: str
    index: int
    style_profile_id: int
    style_label: str
    options: data.RichHouseOptions
    seed: int

    def solve(self) -> CertifiedHouse:
        for attempt in range(4):
            try:
                return certify(self.seed + 100 * attempt, self.options, house_number=self.index)
            except data.UncertifiedCase:
                continue
        return certify(self.seed + 400, self.options, house_number=self.index)


def _variant_recipe(rule, batch):
    profile = rule.profile_id
    ordinal = profile + batch
    # Сравнение с № 3 при той же этажности и контуре, но с другой кровлей.
    if profile == 3 and batch == 1:
        return data.Recipe(style_profile_id=profile, roof=contracts.RoofKind.FLAT)
    wing = _WINGS[ordinal % len(_WINGS)]
    roof = rule.preferred_roofs[batch % len(rule.preferred_roofs)]
    if profile == 12 and batch == 2:
        roof = _options(profile).recipe.roof
    return data.Recipe(
        style_profile_id=profile,
        template=wing,
        roof=roof,
        full_storeys=2 if wing is data.Template.EXTENSION or ordinal % 3 else 1,
        # Без фронтона синтезатор не создаёт проём для спальни в мансарде.
        has_attic=roof in ATTIC_WINDOW_ROOFS and ordinal % 4 != 0,
    )


def _variant(rule, batch):
    profile = rule.profile_id
    ordinal = profile + batch
    return data.RichHouseOptions(
        recipe=_variant_recipe(rule, batch),
        priority=_PRIORITIES[(ordinal - 1) % len(_PRIORITIES)],
        parcel_shape=tuple(contracts.ParcelShapeKind)[(profile + 2 * batch) % 5],
        terrain_mode=tuple(contracts.TerrainMode)[(profile - batch - 1) % 3],
    )


def _slot(index: int) -> GallerySlot:
    batch, offset = divmod(index - 1, len(_RULES))
    rule = _RULES[offset]
    profile = rule.profile_id
    options = _variant(rule, batch) if batch else _options(profile)
    seed = index + 100 if batch else canonical_seed(profile)
    return GallerySlot(str(index), index, profile, rule.label, options, seed)


_SLOTS = tuple(map(_slot, range(1, 101)))


def hundred_gallery_slots() -> tuple[GallerySlot, ...]:
    return _SLOTS


def compact_gallery_slots() -> tuple[GallerySlot, ...]:
    """Отдельная подборка малых домов с сохранением исходной сотни."""
    examples = (
        (501, 1, 5, 6, 1, False, 7),
        (502, 5, 6, 5, 1, True, 3),
        (503, 11, 6, 6, 2, False, 8),
    )
    slots = []
    for index, profile, width, depth, levels, attic, seed in examples:
        rule = _RULES[profile - 1]
        recipe = data.Recipe(
            style_profile_id=profile,
            roof=rule.preferred_roofs[0],
            full_storeys=levels,
            has_attic=attic,
        )
        options = data.RichHouseOptions(
            recipe=recipe,
            compact=data.CompactSize(width_m=width, depth_m=depth, paired_bedrooms=levels == 2),
        )
        label = f"{rule.label} · {width}\u00a0×\u00a0{depth}\u00a0м"
        slots.append(GallerySlot(str(index), index, profile, label, options, seed))
    return tuple(slots)
