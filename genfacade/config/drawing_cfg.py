from typing import Self

from pydantic import Field, model_validator

from genfacade.config.base import HEX_COLOR, Section
from genfacade.config.viewer_cfg import Labels
from genfacade.schema import (
    ElementClass,
    GroundCover,
    HedgeKind,
    Surface,
    TreeKind,
    VariantKind,
    ZoneRole,
)


class Presentation(Section):
    """Режим «Презентация» дома объёмом (gf#396): тени, небо, участок и снимки для доклада.
    Считается только по переключателю — технический режим остаётся прежним."""

    shadow_map_px: int = Field(gt=0)      # сторона карты теней: 2048 — дом с участком
    shadow_bias: float
    shadow_normal_bias: float = Field(ge=0)
    exposure: float = Field(gt=0)
    fog_density: float = Field(ge=0)       # туман: поле на горизонте тает в цвете неба
    lawn_margin: float = Field(gt=0)       # газон вокруг дома, м
    apron_m: float = Field(gt=0)           # отмостка вокруг цоколя, м
    path_width_m: float = Field(gt=0)      # дорожка от входа, м
    tree_clearance_m: float = Field(ge=0)  # дерево не ближе этого к пятну дома
    glass: str
    glass_opacity: float = Field(ge=0, le=1)  # 3D-стекло поверх тёмной подложки интерьера
    glass_backing: str = "#15202e"         # тёмная матовая подложка за стеклом окна (gf#563)
    grass: str
    apron: str
    path: str
    tree_leaf: str
    tree_trunk: str
    sky_day_top: str
    sky_day_bottom: str
    sky_sunset_top: str
    sky_sunset_bottom: str
    sun_day: str
    sun_day_intensity: float = Field(gt=0)
    sun_sunset: str
    sun_sunset_intensity: float = Field(gt=0)
    hemi_day_sky: str
    hemi_day_ground: str
    hemi_day_intensity: float = Field(ge=0)
    hemi_sunset_sky: str
    hemi_sunset_ground: str
    hemi_sunset_intensity: float = Field(ge=0)
    fog_day: str
    fog_sunset: str
    sun_day_elevation: float               # высота солнца, радианы
    sun_day_azimuth: float
    sun_sunset_elevation: float
    sun_sunset_azimuth: float
    snap_width: int = Field(gt=0)          # снимок для доклада, px
    snap_height: int = Field(gt=0)
    snap_distance: float = Field(gt=0)     # камера снимка — на этом числе радиусов дома


class Reveal(Section):
    """Глубина откоса проёма (gf#534): по виду материала стены и виду окна. Витражи заподлицо —
    `flush`, хотя стена у них кирпичная: глубокая посадка разрезала бы сплошное остекление."""

    default: float = Field(ge=0)
    flush: float = Field(ge=0)
    flush_kinds: list[VariantKind]
    kinds: dict[str, float]

    def depth(self, kind: str | None, variant: VariantKind | None) -> float:
        """Откос окна вида `variant` в стене из материала вида `kind`."""
        if variant is not None and variant in self.flush_kinds:
            return self.flush
        return self.kinds.get(kind or "", self.default)


class Environment(Section):
    """Окружение 3D-презентации (биом, gf#560): покрытие и рельеф участка, деревья, кусты,
    валуны, небо, туман и свет. Стиль дома ссылается на запись полем `environment`; смотрелка
    берёт те же значения для ручного переключения среды."""

    title: str                     # подпись среды в переключателе — русская
    ground: str                    # цвет земли
    ground_kind: GroundCover       # рисунок процедурной текстуры газона, снега, луга
    path: str                      # цвет дорожки
    path_kind: Surface
    apron: str                     # цвет отмостки
    apron_kind: Surface
    trees: list[TreeKind] = Field(min_length=1)  # виды деревьев участка, по порядку
    leaf: str                      # листва основного вида
    leaf_alt: str                  # листва второго вида (берёза, кипарис, смесь)
    trunk: str                     # ствол
    bark: str                      # кора берёзы
    hedge: HedgeKind = HedgeKind.NONE
    boulders: int = Field(ge=0, le=20)
    hills: bool = False            # кольцо холмов на горизонте
    hill: str                      # цвет холмов
    boulder: str                   # цвет валунов
    hill_snow: bool = False        # снежные шапки на холмах
    sky_top: str                   # небо днём: верх и горизонт
    sky_bottom: str
    sun: str                       # цвет солнца днём
    fog: str                       # туман днём
    sunset_top: str | None = None  # нет — цвета заката из [house3d.presentation]
    sunset_bottom: str | None = None
    sun_sunset: str | None = None
    fog_sunset: str | None = None

    @model_validator(mode="after")
    def _colors_are_hex(self) -> Self:
        """Цвет среды — HEX: опечатка в цвете — ошибка загрузки, а не молчаливая чёрная сцена."""
        names = ("ground", "path", "apron", "leaf", "leaf_alt", "trunk", "bark", "hill",
                 "boulder", "sky_top", "sky_bottom", "sun", "fog")
        optional = ("sunset_top", "sunset_bottom", "sun_sunset", "fog_sunset")
        bad = [f for f in names if not HEX_COLOR.fullmatch(getattr(self, f))]
        bad += [f for f in optional
                if (value := getattr(self, f)) is not None and not HEX_COLOR.fullmatch(value)]
        if bad:
            raise ValueError(f"цвет среды не HEX — {bad}")
        return self


class House3d(Section):
    """Дом объёмом в смотрелке: откуда three.js, разрешение текстур фасадов, цвета сцены."""

    three_url: str
    web_ifc_url: str       # просмотр IFC (gf#392): разбор файла в браузере
    web_ifc_wasm_dir: str
    selected: str
    px_per_m: int
    pixel_ratio_max: float = Field(gt=0)  # холст не плотнее: на 3× экране сцена в 9 раз дороже
    # потолки текстур стен (gf#353): сторона — не больше этого и не больше MAX_TEXTURE_SIZE
    # видеокарты; все стены вместе — не больше texture_budget_mpx млн пикселей (4 байта каждый)
    texture_max_px: int = Field(gt=0)
    texture_budget_mpx: float = Field(gt=0)
    roof: str
    ground: str
    background: str
    edges: str
    outline: bool  # рёбра стен, кровли и выступов линией цвета edges; выкл — углы читает свет
    # выступы стены (gf#268): глубина в метрах для зон этих ролей и элементов этих классов
    relief_role: dict[ZoneRole, float]
    relief_cls: dict[ElementClass, float]
    # формы выступов (gf#305): ступень крыльца, плита с уклоном, отлив цоколя, профиль карниза
    riser_m: float = Field(gt=0)
    tread_m: float = Field(gt=0)
    slope_edge: float = Field(gt=0, lt=1)
    plinth_wash_m: float = Field(ge=0)
    cornice_steps: list[tuple[float, float]] = Field(min_length=1)
    window_out_m: float = Field(ge=0)  # окно во фронтоне — на столько наружу от стены (gf#321)
    # 3D-стёкла окон (gf#529): отступ от контура окна на раму и вынос стекла от плоскости стены
    glazing_inset_m: float = Field(ge=0)
    glazing_lift_m: float = Field(ge=0)
    # Объём проёма (gf#534): откос по материалу стены, рама, переплёты, отлив, наличники и ставни
    reveal_m: Reveal
    frame_m: float = Field(gt=0)          # ширина 3D-рамы окна и двери по контуру проёма
    frame_depth_m: float = Field(gt=0)    # глубина коробки рамы внутрь стены
    muntin_lift_m: float = Field(ge=0)    # переплёт выступает над стеклом
    muntin_w_m: float = Field(gt=0)       # ширина бруска переплёта
    glass_setback: float = Field(ge=0, lt=1)  # стекло в глубине коробки — доля frame_depth_m
    outlet_out_m: float = Field(ge=0)     # наружный отлив под окном, вынос от стены
    outlet_h_m: float = Field(gt=0)
    outlet_pad_m: float = Field(ge=0)     # отлив шире окна на столько с каждой стороны
    casing_out_m: float = Field(ge=0)     # наличник наружу от плоскости стены
    shutter_out_m: float = Field(ge=0)    # ставня наружу от плоскости стены
    shutter_face_m: float = Field(gt=0)   # обвязка/рельеф створки над её полотном
    door_leaf_m: float = Field(gt=0)      # толщина полотна двери
    door_molding_m: float = Field(gt=0)   # ширина филёнки/рейки на полотне
    door_face_m: float = Field(gt=0)      # выступ филёнки/рейки над полотном
    garage_panel_m: float = Field(gt=0)   # шаг горизонтальных полос секционных ворот
    handle_height_m: float = Field(gt=0)
    handle_len_m: float = Field(gt=0)
    handle_r_m: float = Field(gt=0)
    hardware: str
    fascia_m: float = Field(gt=0)         # лобовая доска кровли: высота
    fascia_depth_m: float = Field(gt=0)   # её толщина
    ridge_w_m: float = Field(gt=0)        # коньковая планка: ширина и высота
    ridge_h_m: float = Field(gt=0)
    presentation: Presentation  # режим «Презентация»: свет, тени, участок, снимки (gf#396)
    # Окружение 3D-презентации (биомы, gf#560): среда по стилю и подписи переключателя. Стиля
    # нет в таблице — `environment_default`; «Авто» следует за стилем после «Переодеть дом».
    environment_label: str       # подпись переключателя — «Среда»
    environment_auto: str        # пункт «Авто (по стилю)»
    environment_default: str     # окружение дома со стилем не из таблицы 12
    environments: dict[str, Environment]

    @model_validator(mode="after")
    def _environments_are_complete(self) -> Self:
        """Окружение по умолчанию и подписи на месте: пустая таблица или опечатка — ошибка
        загрузки, а не пустой переключатель в смотрелке."""
        if self.environment_default not in self.environments:
            raise ValueError(f"house3d: окружения по умолчанию {self.environment_default!r} "
                             f"нет в [house3d.environments]")
        unnamed = [name for name, env in self.environments.items() if not env.title.strip()]
        if unnamed:
            raise ValueError(f"house3d: у окружений нет подписи — {unnamed}")
        if not self.environment_label.strip() or not self.environment_auto.strip():
            raise ValueError("house3d: нет подписи переключателя среды")
        return self


class Drawing(Section):
    house3d: House3d
    labels: Labels
