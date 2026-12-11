"""Цветовая гармония палитры дома: HEX ↔ OKLCH / CIELAB, шаблоны Cohen-Or и балл схемы.

Палитра оценивается по трём слагаемым (`facade: Цвет из палитры`, gf#510):

- гармония тонов — по шаблонам схем Токумару/Cohen-Or: секторы на круге тона, в которые цвета
  палитры укладываются с наименьшим сдвигом (`Color Harmonization`, SIGGRAPH 2006, рис. 3);
- потолок насыщенности основной стены (Chroma cap в OKLCH): кислые цвета стен — не архитектура;
- контраст по светлоте: роль должна отличаться от стены по ΔL (CIELAB), иначе дом сливается.

Всё считается без зависимостей и без torch: метрика годится и генератору синтетики, и оценке.
"""

import math
import random
from collections.abc import Mapping

from genfacade.schema import PaletteRole

# Секторы шаблонов на круге тона, градусы: (начало, конец), конец меньше начала — сектор
# переходит через 0°. Ширины — из `Color Harmonization` (Cohen-Or et al., SIGGRAPH 2006, рис. 3):
# широкий сектор 180° у T, 93,6° у V/X/Y, узкие 24,3° и 18° у i/I/L.
HUE_TEMPLATES: dict[str, tuple[tuple[float, float], ...]] = {
    "i": ((344.7, 9.0),),
    "V": ((313.2, 46.8),),
    "L": ((351.0, 9.0), (50.4, 129.6)),
    "I": ((351.0, 9.0), (171.0, 189.0)),
    "T": ((0.0, 180.0),),
    "Y": ((313.2, 46.8), (171.0, 189.0)),
    "X": ((313.2, 46.8), (133.2, 226.8)),
}
# Наибольший сдвиг одного тона, при котором схема ещё «укладывается» в шаблон, градусы.
HUE_REACH = 30.0
# Шаг поворота шаблона при поиске наименьшего сдвига: 6° — точнее ширины узкого сектора (18°).
HUE_STEP = 6
# Потолок насыщенности основной стены и запас, на котором штраф доходит до нуля, OKLCH chroma.
MAIN_CHROMA_CAP = 0.10
CHROMA_FADE = 0.12
# Контраст по светлоте: до CONTRAST_LOW роли сливаются, от CONTRAST_HIGH — уверенно различны.
CONTRAST_LOW = 8.0
CONTRAST_HIGH = 40.0
# Слагаемые балла: гармония, потолок насыщенности, контраст. Контраст весомее: палитра из
# одинаковых по светлоте цветов — главный признак несогласованной схемы.
WEIGHTS = {"harmony": 0.08, "chroma": 0.26, "contrast": 0.66}
# Нижняя граница балла, с которой палитра дома считается согласованной (gf#510): синтетика
# отбрасывает варианты ниже неё, «Переодеть дом» — повторяет вариацию темы (gf#527).
MIN_SCORE = 0.6

RGB = tuple[float, float, float]
Lab = tuple[float, float, float]
Oklch = tuple[float, float, float]

# Белая точка D65 (sRGB): Xn, Yn, Zn для CIELAB.
WHITE = (0.95047, 1.0, 1.08883)
DELTA = 6 / 29
LAB_EPS = DELTA**3


def _channels(color: str) -> RGB:
    """#rrggbb → линейные каналы sRGB (0–1) по ГОСТ/МЭК 61966-2-1."""
    if len(color) != 7 or color[0] != "#":
        raise ValueError(f"цвет не #rrggbb: {color}")
    red, green, blue = (int(color[k:k + 2], 16) / 255 for k in (1, 3, 5))
    return _linear(red), _linear(green), _linear(blue)


def _linear(channel: float) -> float:
    """Канал sRGB (0–1) → линейный: у очень тёмных — прямая ветвь."""
    return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4


def _byte(value: float) -> int:
    """Линейный канал → байт sRGB с клампингом в [0, 255]: за пределами sRGB цвет не расширяется."""
    c = min(1.0, max(0.0, value))
    srgb = 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055
    return round(min(1.0, max(0.0, srgb)) * 255)


def _hex(linear: RGB) -> str:
    return "#" + "".join(f"{_byte(c):02x}" for c in linear)


def hex_to_oklch(color: str) -> Oklch:
    """#rrggbb → (L, C, h): светлота и насыщенность 0–1, тон в градусах 0–360 (OKLab, Björn
    Ottosson, 2020). Тон у серого не определён — 0."""
    r, g, b = _channels(color)
    lms = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b,
           0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b,
           0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
    l_, m_, s_ = (math.copysign(abs(v) ** (1 / 3), v) for v in lms)
    lightness = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
    a = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    bb = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_
    return lightness, math.hypot(a, bb), math.degrees(math.atan2(bb, a)) % 360


def oklch_to_hex(lightness: float, chroma: float, hue: float) -> str:
    """(L, C, h) → #rrggbb; цвет вне sRGB клампится по каналам, а не падает."""
    a = chroma * math.cos(math.radians(hue))
    b = chroma * math.sin(math.radians(hue))
    l_ = lightness + 0.3963377774 * a + 0.2158037573 * b
    m_ = lightness - 0.1055613458 * a - 0.0638541728 * b
    s_ = lightness - 0.0894841775 * a - 1.2914855480 * b
    long_, med_, short_ = l_**3, m_**3, s_**3
    return _hex((4.0767416621 * long_ - 3.3077115913 * med_ + 0.2309699292 * short_,
                 -1.2684380046 * long_ + 2.6097574011 * med_ - 0.3413193965 * short_,
                 -0.0041960863 * long_ - 0.7034186147 * med_ + 1.7076147010 * short_))


def hex_to_lab(color: str) -> Lab:
    """#rrggbb → CIELAB D65: светлота L* и оси a*, b* (МКО 1976)."""
    r, g, b = _channels(color)
    xyz = (0.4124564 * r + 0.3575761 * g + 0.1804375 * b,
           0.2126729 * r + 0.7151522 * g + 0.0721750 * b,
           0.0193339 * r + 0.1191920 * g + 0.9503041 * b)
    fx, fy, fz = (_lab_f(v / white) for v, white in zip(xyz, WHITE, strict=True))
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def lab_to_hex(lightness: float, a: float, b: float) -> str:
    """CIELAB D65 → #rrggbb; вне sRGB каналы клампятся."""
    fy = (lightness + 16) / 116
    fx, fz = fy + a / 500, fy - b / 200
    xyz = (_lab_inv(f) * white for f, white in zip((fx, fy, fz), WHITE, strict=True))
    x, y, z = xyz
    return _hex((3.2404542 * x - 1.5371385 * y - 0.4985314 * z,
                 -0.9692660 * x + 1.8760108 * y + 0.0415560 * z,
                 0.0556434 * x - 0.2040259 * y + 1.0572252 * z))


def _lab_f(t: float) -> float:
    return t ** (1 / 3) if t > LAB_EPS else t / (3 * DELTA**2) + 4 / 29


def _lab_inv(f: float) -> float:
    return f**3 if f > DELTA else 3 * DELTA**2 * (f - 4 / 29)


def delta_e00(first: Lab, second: Lab) -> float:
    """CIEDE2000 (МКО:2000) между двумя цветами CIELAB: 0 — цвета неразличимы."""
    l1, a1, b1 = first
    l2, a2, b2 = second
    c1, c2 = math.hypot(a1, b1), math.hypot(a2, b2)
    c_bar = (c1 + c2) / 2
    g = 0.5 * (1 - math.sqrt(c_bar**7 / (c_bar**7 + 25**7)))
    a1p, a2p = (1 + g) * a1, (1 + g) * a2
    c1p, c2p = math.hypot(a1p, b1), math.hypot(a2p, b2)
    h1p = _hue_angle(b1, a1p)
    h2p = _hue_angle(b2, a2p)
    dl = l2 - l1
    dc = c2p - c1p
    dh = _delta_hue(h1p, h2p, c1p, c2p)
    dh_term = 2 * math.sqrt(c1p * c2p) * math.sin(math.radians(dh / 2))
    l_bar = (l1 + l2) / 2
    c_bar_p = (c1p + c2p) / 2
    h_bar = _mean_hue(h1p, h2p, c1p, c2p)
    t = (1 - 0.17 * math.cos(math.radians(h_bar - 30))
         + 0.24 * math.cos(math.radians(2 * h_bar))
         + 0.32 * math.cos(math.radians(3 * h_bar + 6))
         - 0.20 * math.cos(math.radians(4 * h_bar - 63)))
    sl = 1 + 0.015 * (l_bar - 50) ** 2 / math.sqrt(20 + (l_bar - 50) ** 2)
    sc = 1 + 0.045 * c_bar_p
    sh = 1 + 0.015 * c_bar_p * t
    rt = (-2 * math.sqrt(c_bar_p**7 / (c_bar_p**7 + 25**7))
          * math.sin(math.radians(60 * math.exp(-(((h_bar - 275) / 25) ** 2)))))
    return math.sqrt((dl / sl) ** 2 + (dc / sc) ** 2 + (dh_term / sh) ** 2
                     + rt * (dc / sc) * (dh_term / sh))


def _hue_angle(b: float, a: float) -> float:
    """Тон CIEDE2000 в градусах 0–360; у нейтрального цвета — 0."""
    return math.degrees(math.atan2(b, a)) % 360 if a or b else 0.0


def _delta_hue(first: float, second: float, c1: float, c2: float) -> float:
    """Разность тонов CIEDE2000: нейтральный цвет тона не даёт."""
    if c1 * c2 == 0:
        return 0.0
    diff = second - first
    if abs(diff) <= 180:
        return diff
    return diff - 360 if diff > 180 else diff + 360


def _mean_hue(first: float, second: float, c1: float, c2: float) -> float:
    """Средний тон CIEDE2000; у нейтрального — тон другого; разнесённые — по короткой дуге."""
    if c1 * c2 == 0:
        return first + second
    if abs(first - second) <= 180:
        return (first + second) / 2
    return (first + second + 360) / 2 if first + second < 360 else (first + second - 360) / 2


def _sector_distance(hue: float, sector: tuple[float, float]) -> float:
    """Угловое расстояние тона до сектора шаблона: 0 внутри, иначе до ближайшего края."""
    start, end = sector
    if start <= end and start <= hue <= end:
        return 0.0
    if start > end and (hue >= start or hue <= end):
        return 0.0
    return min((hue - end) % 360, (start - hue) % 360)


def hue_harmony(palette: Mapping[PaletteRole, str]) -> float:
    """Насколько тона палитры укладываются в шаблон Cohen-Or: 1 — без сдвига, 0 — не укладываются.

    Для каждого шаблона и поворота считается суммарный сдвиг тонов до его секторов; берётся
    наименьший. Тона берутся у всех ролей палитры, включая нейтральные (тон серого — 0).
    """
    hues = [hex_to_oklch(color)[2] for color in palette.values()]
    if len(hues) < 2:
        return 1.0
    best = min(_template_shift(hues, sectors, offset)
               for sectors in HUE_TEMPLATES.values()
               for offset in range(0, 360, HUE_STEP))
    return max(0.0, 1 - best / (len(hues) * HUE_REACH))


def _template_shift(hues: list[float], sectors: tuple[tuple[float, float], ...],
                    offset: float) -> float:
    """Суммарный сдвиг тонов до повёрнутых на offset секторов шаблона, градусы."""
    shifted = [((start + offset) % 360, (end + offset) % 360) for start, end in sectors]
    return sum(min(_sector_distance(hue, sector) for sector in shifted) for hue in hues)


def main_chroma_score(palette: Mapping[PaletteRole, str]) -> float:
    """Потолок насыщенности основной стены: 1 — стена в пределах нормы, 0 — кислотная."""
    if PaletteRole.MAIN not in palette:
        return 0.0
    chroma = hex_to_oklch(palette[PaletteRole.MAIN])[1]
    if chroma <= MAIN_CHROMA_CAP:
        return 1.0
    return max(0.0, 1 - (chroma - MAIN_CHROMA_CAP) / CHROMA_FADE)


def contrast_score(palette: Mapping[PaletteRole, str]) -> float:
    """Контраст по светлоте с основной стеной: среднее по остальным ролям палитры, 0–1."""
    if PaletteRole.MAIN not in palette:
        return 0.0
    main_l = hex_to_lab(palette[PaletteRole.MAIN])[0]
    other = [role for role in palette if role != PaletteRole.MAIN]
    if not other:
        return 0.0
    return sum(_lightness_step(abs(hex_to_lab(palette[role])[0] - main_l))
               for role in other) / len(other)


def _lightness_step(delta: float) -> float:
    """Разность светлоты ΔL* → 0–1: ниже CONTRAST_LOW сливаются, выше CONTRAST_HIGH различны."""
    return min(1.0, max(0.0, (delta - CONTRAST_LOW) / (CONTRAST_HIGH - CONTRAST_LOW)))


def score(palette: Mapping[PaletteRole, str], style: str | None = None) -> float:
    """Балл согласованности палитры 0–1 (`facade: Цвет из палитры`, gf#510).

    Кислотные палитры (высокая насыщенность основной стены) и малоконтрастные (роли одной
    светлоты) получают низкий балл, проверенные схемы стилей — высокий. `style` — запас на
    стилевые пороги: этап 1 (gf#510) балл от стиля не зависит, стиль входит через темы-якоря.
    """
    del style  # пороги по стилям — этап 2 (gf#497); сейчас схемы стилей проверяются одним баллом
    if not palette:
        return 0.0
    total = (WEIGHTS["harmony"] * hue_harmony(palette)
             + WEIGHTS["chroma"] * main_chroma_score(palette)
             + WEIGHTS["contrast"] * contrast_score(palette))
    return round(min(1.0, max(0.0, total)), 4)


def shift(color: str, d_lightness: float = 0.0, d_chroma: float = 0.0,
          d_hue: float = 0.0) -> str:
    """Сдвиг цвета в OKLCH на заданные дельты, выход — #rrggbb с клампингом в sRGB.

    Насыщенность ниже нуля не уходит: отрицательная хрома невозможна.
    """
    lightness, chroma, hue = hex_to_oklch(color)
    return oklch_to_hex(lightness + d_lightness, max(0.0, chroma + d_chroma), hue + d_hue)


def varied(color: str, rng: random.Random, d_lightness: float = 0.02,
           d_chroma: float = 0.01, d_hue: float = 3.0) -> str:
    """Контролируемая вариация цвета вокруг темы-якоря: равномерно в пределах дельт OKLCH."""
    return shift(color, rng.uniform(-d_lightness, d_lightness),
                 rng.uniform(-d_chroma, d_chroma), rng.uniform(-d_hue, d_hue))


def varied_palette(rng: random.Random, anchor: Mapping[PaletteRole, str], style: str | None = None,
                   attempts: int = 16, threshold: float = MIN_SCORE
                   ) -> tuple[dict[PaletteRole, str], float]:
    """Палитра вокруг темы-якоря с вариацией в OKLCH: первый вариант не ниже `threshold`, иначе
    сама тема. Возвращает цвета и балл — одним правилом для синтетики и «Переодеть дом» (gf#527)."""
    for _ in range(attempts):
        candidate = {role: varied(color, rng) for role, color in anchor.items()}
        got = score(candidate, style)
        if got >= threshold:
            return candidate, got
    return dict(anchor), score(anchor, style)
