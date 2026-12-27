"""Декодирование брифа без обращения к внешним сервисам."""

import hashlib
import re
from collections.abc import Sequence

from pydantic import Field, ValidationError

from lume.contracts.enums import MaterialKind, RoofKind, TextureOrientation
from lume.contracts.inputs import OklchColor, PaletteSpec, PlanIR, TextureSpec, UserOverride
from lume.contracts.style_palettes import get_style_rule
from lume.intent.language import GRID, opening_clauses
from lume.intent.models import (
    BriefOptions,
    Conflict,
    IntentRefusal,
    IntentValue,
    OverrideField,
    ParsedBrief,
    Reason,
)
from lume.intent.photo_palette import extract_photo_palette
from lume.intent.storeys import wing_counts
from lume.intent.vocabulary import catalog_words, finishes, registry, style_words


class _Palette(PaletteSpec):
    primary_pct: int = 60
    secondary_pct: int = 30
    accent_pct: int = 10
    primary_material: MaterialKind = MaterialKind.PLASTER
    secondary_material: MaterialKind = MaterialKind.TIMBER_CLADDING
    accent_material: MaterialKind = MaterialKind.METAL_PANEL
    primary_color: OklchColor = OklchColor(lightness=0.85, chroma=0.025, hue_deg=75)
    secondary_color: OklchColor = OklchColor(lightness=0.57, chroma=0.075, hue_deg=65)
    accent_color: OklchColor = OklchColor(lightness=0.32, chroma=0.025, hue_deg=55)


class _Texture(IntentValue):
    pitch_m: float = Field(default=0.2, gt=0, allow_inf_nan=False)
    orientation: TextureOrientation = TextureOrientation.HORIZONTAL
    corner_phase_m: float = Field(default=0, allow_inf_nan=False)
    muntin_cols: int | None = Field(default=None, gt=0)
    muntin_rows: int | None = Field(default=None, gt=0)


class _Document(IntentValue):
    text: str = ""
    full_storeys: int | None = None
    has_attic: bool | None = None
    style_profile_id: int | None = None
    roof_request: RoofKind | None = None
    palette: _Palette = Field(default_factory=_Palette)
    texture: _Texture = Field(default_factory=_Texture)
    user_overrides: tuple[UserOverride, ...] = ()


def _unique[T](field: str, values: Sequence[T], default: T) -> T:
    if any(v != values[0] for v in values):
        raise Conflict(Reason.CONFLICT, field, *map(str, values))
    return next(iter(values), default)


def _profile(ids: list[int], doc: _Document) -> int:
    if doc.style_profile_id is not None:
        ids.append(doc.style_profile_id)
    return _unique("style_profile_id", ids, 1)


_ROOFS = {
    RoofKind.GABLE: "двускат",
    RoofKind.HIP: "вальмов",
    RoofKind.FLAT: "плоск",
    RoofKind.SHED: "односкат",
    RoofKind.MANSARD: "мансардн",
    RoofKind.HALF_HIP: "полувальмов",
}


def _roof(text: str, doc: _Document) -> RoofKind | None:
    kinds = [k for k, stem in _ROOFS.items() if re.search(rf"\b(?:{stem}\w*|{k.value}\b)", text)]
    if doc.roof_request is not None:
        kinds.append(doc.roof_request)
    return _unique("roof_request", kinds, None)


def _palette(text: str, palette: _Palette, base: PaletteSpec, photo: bytes | None) -> PaletteSpec:
    values = palette.model_dump(exclude_unset=True)
    if (palette.primary_pct, palette.secondary_pct, palette.accent_pct) != (60, 30, 10):
        raise Conflict(Reason.INVALID_VALUE, "palette")
    if photo is not None and not any(k.endswith("_color") for k in values):
        materials = base.primary_material, base.secondary_material, base.accent_material
        try:
            base = extract_photo_palette(photo, materials)
        except ValueError as exc:
            raise Conflict(Reason.INVALID_VALUE, "photo_reference") from exc
    for field, value in finishes(text):
        _set_value(values, field, value if isinstance(value, MaterialKind) else value.model_dump())
    return PaletteSpec.model_validate(base.model_dump() | values)


def _set_value(values: dict, field: str, value: object) -> None:
    previous = [values[field]] if field in values else []
    values[field] = _unique(field, [*previous, value], value)


def _texture(text: str, source: _Texture, base: TextureSpec) -> TextureSpec:
    values = source.model_dump(exclude_unset=True)
    for field, pattern in (("pitch_m", "шаг|pitch"), ("corner_phase_m", "фаза|phase")):
        for number in re.findall(rf"\b(?:{pattern})\s+(-?\d+(?:[.,]\d+)?)", text):
            _set_value(values, field, float(number.replace(",", ".")))
    for orientation, pattern in (
        (TextureOrientation.VERTICAL, "вертикал|vertical"),
        (TextureOrientation.HORIZONTAL, "горизонтал|horizontal"),
    ):
        if re.search(rf"\b(?:{pattern})", text):
            _set_value(values, "orientation", orientation)
    for cols, rows in GRID.findall(text):
        _set_value(values, "muntin_cols", int(cols))
        _set_value(values, "muntin_rows", int(rows))
    checked = _Texture.model_validate(values)
    if (checked.muntin_cols is None) != (checked.muntin_rows is None):
        raise Conflict(Reason.INVALID_VALUE, "muntin_cols", "muntin_rows")
    return TextureSpec.model_validate(base.model_dump() | values)


def _attic(text: str, doc: _Document, plan: PlanIR) -> bool:
    values = [doc.has_attic] if doc.has_attic is not None else []
    values.extend(
        not negative
        for negative in re.findall(
            r"\b(?:(без|no|without)\s+)?(?:an?\s+)?(?:attic|мансард[аыу]?)\b", text
        )
    )
    return _unique("has_attic", values, any(w.has_attic for w in plan.wings))


def _items(doc: _Document, numbers: tuple[str, ...]) -> tuple[UserOverride, ...]:
    overrides = doc.user_overrides + tuple(
        UserOverride(target_id="house", field_name=OverrideField.ITEM, value_text=n)
        for n in numbers
    )
    required = {
        int(o.value_text)
        for o in overrides
        if o.field_name in (OverrideField.ITEM, OverrideField.LEGACY_ITEM)
    }
    for item in registry().items:
        if item.item_id in required and required.intersection(item.excludes):
            raise Conflict(Reason.EXCLUDES, *map(str, sorted(required)))
    return overrides


def _parse(brief: str, plan: PlanIR, options: BriefOptions) -> ParsedBrief:
    doc = (
        _Document.model_validate_json(brief)
        if brief.lstrip().startswith(("{", "["))
        else _Document(text=brief)
    )
    text = ";".join((doc.text, *options.turns)).casefold().replace("ё", "е")
    text, numbers = catalog_words(text)
    text, ids = style_words(text)
    profile = _profile(ids, doc)
    rule = get_style_rule(profile)
    overrides = _items(doc, numbers)
    return ParsedBrief(
        wing_storeys=wing_counts(plan, text, doc.full_storeys, overrides),
        has_attic=_attic(text, doc, plan),
        style_profile_id=profile,
        roof_request=_roof(text, doc),
        texture=_texture(text, doc.texture, rule.texture),
        palette=_palette(text, doc.palette, rule.palette, options.photo),
        clauses=opening_clauses(text),
        user_overrides=overrides,
        photo_reference_sha256=hashlib.sha256(options.photo).hexdigest()
        if options.photo is not None
        else "",
    )


_DEFAULT_OPTIONS = BriefOptions()


def parse_brief(
    brief: str, plan: PlanIR, options: BriefOptions = _DEFAULT_OPTIONS
) -> ParsedBrief | IntentRefusal:
    """JSON принимает поля документа и текст text. Реплики дополняют его по порядку."""
    try:
        return _parse(brief, plan, options)
    except Conflict as error:
        return error.refusal
    except ValidationError as error:
        fields = tuple(
            ".".join(map(str, e["loc"])) if e["loc"] else "brief" for e in error.errors()
        )
        return IntentRefusal(reason=Reason.INVALID_VALUE, fields=fields)
    except ValueError:
        return IntentRefusal(reason=Reason.INVALID_VALUE, fields=("user_overrides",))
