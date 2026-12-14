from pydantic import Field

from genfacade.config.base import Section


class SheetLayout(Section):
    scale: int
    columns: int
    margin_left_m: float
    margin_top_m: float
    gap_x_m: float
    gap_y_m: float


class Ground(Section):
    extend_m: float


class Levels(Section):
    offset_m: float
    shelf_left_m: float
    shelf_right_m: float
    marker_half_width_m: float
    marker_height_m: float
    text_dx_m: float
    text_above_m: float
    text_below_m: float
    merge_below_m: float


class Axes(Section):
    line_from_m: float
    line_to_m: float
    bubble_y_m: float
    bubble_radius_m: float
    text_dy_m: float
    letters: str


class Title(Section):
    y_m: float


class Preview(Section):
    width_px: int


class PlanLook(Section):
    margin_m: float
    label_offset_m: float
    forbidden_inset_m: float
    legend_margin_m: float
    legend_line_m: float
    legend_swatch_m: float
    legend_gap_m: float
    legend: dict[str, str]  # ключ — класс .plan-<ключ> в sheet.css, значение — подпись


class SpecLook(Section):
    margin_m: float
    wall_m: float
    gap_m: float
    line_m: float
    swatch_m: float
    text_dx_m: float
    text_w_m: float


class DoorLook(Section):
    glass_inset: float
    glazed_span: tuple[float, float]
    transom_share: float


class MuntinLook(Section):
    """Схема переплёта окна (gf#511): доли окна, где стоят линии схемы; у схемы-разметки
    (`none`, `casement`, `colonial`) поля не нужны и остаются по умолчанию."""

    upper: float = 2 / 3       # craftsman: низ вертикалей в верхней части окна
    border: float = 0.25       # prairie: отступ периметральной рамки от края
    transom_at: float = 0.72   # transom: высота верхней фрамуги от низа окна
    rays: int = Field(default=5, ge=1)  # arch_fan: число веерных лучей


class TrimLook(Section):
    louver_step_m: float
    board_step_m: float
    panel_inset: float
    slab_m: float
    bracket_at: float
    bracket_w_m: float
    post_w_m: float
    batten_at: float


class RoofDrawing(Section):
    thickness_m: float = Field(gt=0)  # кровля: одна толщина на листе, в 3D и в IFC (gf#447)


class RoofItemsLook(Section):
    """Труба и водосток на кровле (gf#454): размеры из СНиП 41-01-2003 п. 6.6.12 (труба выше
    конька на 0,5 м) и каталогов Grand Line (желоб 125 мм, труба 90 мм); цвета листа и 3D."""

    chimney_m: float = Field(gt=0)       # сторона квадратного сечения трубы в плане
    chimney_over_m: float = Field(gt=0)  # верх трубы выше конька (у односкатной — высокой кромки)
    chimney_near_m: float = Field(gt=0)  # до этого расстояния от конька верх — выше конька на over
    chimney_far_m: float = Field(gt=0)   # до этого — вровень с коньком, дальше — линия под углом
    chimney_slope_deg: float = Field(gt=0, lt=90)  # линия вниз от конька, градусов к горизонту
    gutter_m: float = Field(gt=0)        # желоб: сторона сечения
    pipe_m: float = Field(gt=0)          # водосточная труба: диаметр
    pipe_inset_m: float = Field(ge=0)    # труба от угла дома вдоль стены
    chimney_fill: str
    gutter_fill: str
class PorchRoofLook(Section):
    """Навес на столбах (gf#472): сечение столба и цвет; толщина кровли — `RoofDrawing`."""

    post_m: float = Field(gt=0)  # сторона квадратного сечения столба
    post_fill: str
    overhang_m: float = Field(ge=0)  # свес кровли за столбы: по выносу и по краям отрезка
    pitch_tol_deg: float = Field(ge=0)  # разметка расходится с домом не больше — уклон как у дома
    max_inset_share: float = Field(gt=0, le=1)  # свес за столбы — не больше этой доли выноса
    meet_step_m: float = Field(gt=0)  # продление за стену: шаг поиска встречи с кровлей дома
    meet_max_m: float = Field(gt=0)  # предел поиска внутрь дома
    meet_samples: int = Field(ge=2)  # точек поперёк отрезка, где ищется встреча
    deck_fill: str  # цвет настила, если в палитре дома нет цоколя
    railing_h_m: float = Field(gt=0)  # высота поручня ограждения террасы над чистым полом
    railing_bar_m: float = Field(gt=0)  # толщина ригеля ограждения
    wing_wall_m: float = Field(gt=0)  # толщина боковой стены-продолжения вместо столбов


class SkylightLook(Section):
    """Мансардное окно в плоскости ската (gf#456): размер, где ставится и как рисуется."""

    width_m: float = Field(gt=0)        # поперёк ската — вдоль карниза
    length_m: float = Field(gt=0)       # по скату
    min_pitch_deg: float = Field(gt=0)  # положе — окон нет
    sill_m: float = Field(ge=0)         # низ окна над карнизом по вертикали
    gap_m: float = Field(ge=0)          # между окнами ряда
    end_margin_m: float = Field(ge=0)   # от торца кровли
    ridge_margin_m: float = Field(ge=0)  # от конька по скату
    frame_m: float = Field(gt=0)        # ширина рамы: стекло — внутри неё
    lift_m: float = Field(ge=0)         # стекло выше верха кровли, чтобы не сливалось с ней


class Sheet(Section):
    sheet: SheetLayout
    ground: Ground
    levels: Levels
    axes: Axes
    door: DoorLook
    trim: TrimLook
    roof: RoofDrawing
    roof_items: RoofItemsLook
    porch_roof: PorchRoofLook
    skylight: SkylightLook
    title: Title
    preview: Preview
    plan: PlanLook
    spec: SpecLook
