from pydantic import Field

from genfacade.config.base import DOOR_FIELD, Section
from genfacade.config.sheet_cfg import MuntinLook
from genfacade.schema import (
    NONE_KIND,
    CanopyShape,
    CasingShape,
    DoorShape,
    HouseTrim,
    Roof,
    RoofKind,
    ShutterShape,
    SillShape,
)


class SillLook(Section):
    shape: SillShape
    overhang_m: float
    height_m: float


class CasingLook(Section):
    shape: CasingShape
    width_m: float
    rise_m: float = 0.0  # сандрик над рамкой


class ShutterLook(Section):
    shape: ShutterShape
    share: float


class CanopyLook(Section):
    shape: CanopyShape
    pad_m: float
    gap_m: float
    height_m: float


class DoorLeaf(Section):
    """Рисунок полотна двери: доли полотна; cols, rows — филёнок, inset — отступ (доля ширины),
    side_share — боковое стекло (доля ширины проёма), glass — области стекла
    (`x0, y0, x1, y1` долями полотна) у архитектурных видов (gf#511)."""

    shape: DoorShape
    cols: int = 1
    rows: int = 1
    inset: float = 0.0
    side_share: float = 0.0
    glass: list[tuple[float, float, float, float]] = Field(default_factory=list)


class RoofShape(Section):
    """Крыша дома (gf#320): уклон и свесы по виду скатной крыши — для стаба шага 1 и синтетики.
    Свес карнизный — за стену со скатом, фронтонный — за стену без ската (gf#451); у вальмовой
    фронтонного нет."""

    pitch_deg: dict[RoofKind, float]
    overhang_m: dict[RoofKind, float]
    gable_overhang_m: dict[RoofKind, float]
    # Мансардная (gf#543): уклон верхнего ската по виду и доля перелома по полупролёту;
    # полувальмовая — доля полупролёта, срезанная вальмой на торце.
    upper_pitch_deg: dict[RoofKind, float] = {}
    break_frac: float = 0.45
    hip_frac: float = 0.4

    def roof(self, kind: RoofKind, material: str | None) -> Roof:
        """Крыша вида kind: у плоской уклона и свеса нет, у вальмовой нет фронтонного свеса."""
        if kind is RoofKind.FLAT:
            return Roof(kind=kind, material=material)
        return Roof(kind=kind, material=material, pitch_deg=self.pitch_deg[kind],
                    upper_pitch_deg=self.upper_pitch_deg.get(kind),
                    break_frac=self.break_frac, hip_frac=self.hip_frac,
                    overhang_m=self.overhang_m[kind],
                    gable_overhang_m=self.gable_overhang_m.get(kind))


class Derive(Section):
    """Выводимые элементы проёма (config/derive.toml, gf#212): виды дома и размеры каждого. Виды —
    открытый набор записей: новый вид добавляется записью, без переобучения модели (gf#318)."""

    canopy_min_h_m: float
    sill: dict[str, SillLook]
    casing: dict[str, CasingLook]
    shutters: dict[str, ShutterLook]
    canopy: dict[str, CanopyLook]
    door: dict[str, DoorLeaf]
    muntin: dict[str, MuntinLook]

    def kinds(self, name: str) -> list[str]:
        """Виды элемента дома, без none: sill, casing, shutters, canopy, door."""
        return list(getattr(self, name))

    def look(self, name: str, kind: str):
        """Запись вида; вида нет в config/derive.toml — отказ с понятным текстом, а не KeyError."""
        found = getattr(self, name)
        if kind not in found:
            raise ValueError(f"{name}: вида «{kind}» нет в derive.toml, есть {sorted(found)}")
        return found[kind]

    def find(self, name: str, kind: str):
        """Запись вида или None, если элемента у дома нет (none): у реальных домов листы бывают
        с элементом, чьего вида дом не назвал."""
        return None if kind == NONE_KIND else self.look(name, kind)

    def unknown(self, trim: HouseTrim) -> list[str]:
        """Виды дома, которых нет в записях: none допустим, кроме двери."""
        return [f"{n}={k}" for n, k in trim if k not in getattr(self, n)
                and not (k == NONE_KIND and n != DOOR_FIELD)]
