"""Цвета чертежа. Линейные каналы обрезаются до гамма-кодирования."""

from math import cos, radians, sin

from lume.cad.model import Lighting
from lume.contracts.inputs import OklchColor

WALL = "#e9dcc4"
ROOF = "#546575"
METAL = "#55646a"
WOOD = "#966749"
GLASS = "#a1c8d6"
LIGHT = "#ffe3a2"


def gamma(channel: float) -> int:
    c = min(1.0, max(0.0, channel))
    return round(255 * (12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055))


def srgb(color: OklchColor) -> str:
    angle = radians(color.hue_deg)
    a, b = color.chroma * cos(angle), color.chroma * sin(angle)
    light = color.lightness
    long = (light + 0.3963377774 * a + 0.2158037573 * b) ** 3
    mid = (light - 0.1055613458 * a - 0.0638541728 * b) ** 3
    short = (light - 0.0894841775 * a - 1.291485548 * b) ** 3
    red = 4.0767416621 * long - 3.3077115913 * mid + 0.2309699292 * short
    green = -1.2684380046 * long + 2.6097574011 * mid - 0.3413193965 * short
    blue = -0.0041960863 * long - 0.7034186147 * mid + 1.707614701 * short
    return "#" + bytes(map(gamma, (red, green, blue))).hex()


def shade(color: str, factor: float) -> str:
    return "#" + bytes(min(255, max(0, round(c * factor))) for c in rgb(color)).hex()


def rgb(color: str) -> bytes:
    return bytes.fromhex(color[1:])


def lit(color: str, mode: str) -> str:
    if color == LIGHT:
        return color
    return shade(
        color, {Lighting.DAY: 1, Lighting.EVENING: 0.78, Lighting.NIGHT: 0.45}[Lighting(mode)]
    )
