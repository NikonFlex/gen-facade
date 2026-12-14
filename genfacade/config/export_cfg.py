from pydantic import Field

from genfacade.config.base import Section


class IfcNames(Section):
    """Имена объектов IFC; в `{…}` подставляется номер, сторона или id элемента листа."""

    project: str
    site: str
    building: str
    storey: str
    wall: str
    joint_wall: str
    window: str
    door: str
    garage_door: str
    opening: str
    slab: str
    roof: str
    roof_slab: str
    skylight: str
    shutter: str
    canopy: str
    porch: str
    chimney: str
    gutter: str   # {n} — номер
    pipe: str     # {n} — номер
    porch_roof: str  # {n} — номер
    porch_wing: str
    porch_rail: str
    porch_post: str  # {n} — номер
    porch_deck: str  # {n} — номер
    porch_step: str  # {n} — номер
    porch_gable: str  # {n} — номер


class IfcPset(Section):
    facade: str


class IfcExport(Section):
    """Выгрузка дома в BIM (config/ifc.toml, gf#392): размеры объектов, имена, допуск."""

    wall_thickness_m: float = Field(gt=0)
    slab_m: float = Field(gt=0)
    roof_seat_m: float = Field(gt=0)
    porch_gable_m: float = Field(gt=0)  # толщина фронтона навеса
    joint_wall_m: float = Field(gt=0)
    shutter_m: float = Field(gt=0)
    window_depth_m: float = Field(gt=0)
    opening_margin_m: float = Field(ge=0)
    glass_transparency: float = Field(ge=0, le=1)
    tolerance: float = Field(gt=0)
    names: IfcNames
    pset: IfcPset


class Ifc(Section):
    ifc: IfcExport


class DormerNames(Section):
    """Имена объектов дормера в IFC; {n} — номер дормера с единицы."""

    face: str
    cheek: str


class DormerRules(Section):
    """Слуховые окна (config/dormer.toml, gf#457): размеры лица, крыши и окна — для кода, который
    их строит (genfacade/dormers.py); слова и вид по умолчанию для стаба — в SpecStub.dormer."""

    face_offset_m: float = Field(gt=0)
    face_top_m: float = Field(gt=0)
    min_pitch_deg: float = Field(gt=0, lt=90)
    below_ridge_m: float = Field(ge=0)
    gable_pitch_deg: float = Field(gt=0, lt=90)
    shed_pitch_deg: float = Field(gt=0, lt=90)
    window_side_m: float = Field(ge=0)
    window_sill_m: float = Field(ge=0)
    window_head_m: float = Field(ge=0)
    window_min_h_m: float = Field(gt=0)
    names: DormerNames
