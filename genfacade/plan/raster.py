"""Растровый план дома (PNG/JPG) → SVG в формате GenPlan (gf#395).

Принимает картинку «тёмные стены на светлом фоне»: ортогональные стены, голубые полосы
окон и/или разрывы наружных стен под проёмы. Векторизация — своя, без кода GenPlan
(лицензии нет): Pillow чистит текст и размеры, NumPy раскладывает маску стен на осевые
прямоугольники, SVG пишется как у GenPlan, чтобы `plan.preprocess` читал его без правок.

Код — вне релиза ВКР (gf#395): удобство входа, а не новизна метода.
"""

import io
from dataclasses import dataclass
from pathlib import Path

import numpy
from PIL import Image

from genfacade.plan.genplan_svg import WALL_FILL, WINDOW_FILL, Box, PlanError

# Окна в плане GenPlan — голубая полоса; от белого фона её отличает синий канал.
WINDOW_DENOISE_PX = 3
SVG_HEAD = '<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'


@dataclass(frozen=True)
class Raster:
    """Пороги чтения растрового плана: что считать стеной, окном, шумом и входом.

    Числа — свойства формата растра (толщина штриха, яркость), а не подкрутка генерации;
    шаг 2 конвейера их не видит — он читает уже готовый SVG GenPlan.
    """

    dark_brightness: float = 100.0  # стена темнее: яркость 0–255
    window_blue: int = 170          # окно: синий канал не ниже
    window_lead: int = 40           # и на столько выше красного — голубой, а не серый
    denoise_px: int = 5             # морфологическое открытие: штрих тоньше — текст и размеры
    min_wall_px: int = 8            # стена тоньше — створка двери или мусор
    min_window_px: int = 4          # окно тоньше — линия, а не полоса
    min_segment_px: int = 20        # кусок стены короче — шум; проём уже — шов
    merge_tol_px: int = 2           # строки одного прямоугольника сдвинуты не больше
    entrance_px: int = 90           # вход по умолчанию — 0.9 м при 1 px = 1 см, как GenPlan


def raster_to_svg(source: Path | str | bytes, settings: Raster | None = None) -> str:
    """Растровый план (путь или байты) → SVG GenPlan: стены, окна и разрыв под вход."""
    settings = settings or Raster()
    image = _read(source)
    walls = _rectangles(_clean(_dark(image, settings), settings.denoise_px),
                        settings.min_segment_px, settings.min_wall_px, settings.merge_tol_px)
    windows = _rectangles(_clean(_blue(image, settings), WINDOW_DENOISE_PX),
                          settings.min_segment_px, settings.min_window_px, settings.merge_tol_px)
    if not walls:
        raise PlanError("в растре нет стен: ни одного тёмного прямоугольника на светлом фоне")
    walls = _with_entrance(walls, settings)
    height, width = image.shape[:2]
    return _svg(walls, windows, width, height)


def _read(source: Path | str | bytes) -> numpy.ndarray:
    """Картинка → RGB-массив; прозрачный фон подкладывается белым, как на листе плана."""
    try:
        if isinstance(source, bytes):
            image = Image.open(io.BytesIO(source))
        else:
            image = Image.open(source)
        image.load()
    except (OSError, ValueError) as e:
        raise PlanError(f"растр не читается: {e}") from e
    if image.mode in ("RGBA", "LA", "P") or "A" in image.getbands():
        image = image.convert("RGBA")
        white = Image.new("RGBA", image.size, (255, 255, 255, 255))
        image = Image.alpha_composite(white, image)
    return numpy.asarray(image.convert("RGB"))


def _dark(image: numpy.ndarray, settings: Raster) -> numpy.ndarray:
    return image.sum(axis=2, dtype=numpy.uint16) < settings.dark_brightness * 3


def _blue(image: numpy.ndarray, settings: Raster) -> numpy.ndarray:
    blue, red = image[:, :, 2].astype(numpy.int16), image[:, :, 0].astype(numpy.int16)
    return (blue >= settings.window_blue) & (blue - red >= settings.window_lead)


def _clean(mask: numpy.ndarray, size: int) -> numpy.ndarray:
    """Открытие: убирает текст, размерные линии и шум тоньше size, стены не трогает."""
    if size < 3:
        return mask
    return _spread(_spread(mask, size, numpy.logical_and), size, numpy.logical_or)


def _spread(mask: numpy.ndarray, size: int, join) -> numpy.ndarray:
    """Квадрат size × size по всему кадру: logical_and — эрозия, logical_or — дилатация."""
    out, radius = mask.copy(), size // 2
    for dy in range(-radius, radius + 1):
        for dx in range(-radius, radius + 1):
            if dy or dx:
                join(out, _shift(mask, dy, dx), out=out)
    return out


def _shift(mask: numpy.ndarray, dy: int, dx: int) -> numpy.ndarray:
    """Сдвиг маски на (dy, dx); вышедшее за кадр — False, как фон вокруг плана."""
    out = numpy.zeros_like(mask)
    rows = slice(max(0, dy), mask.shape[0] - max(0, -dy))
    cols = slice(max(0, dx), mask.shape[1] - max(0, -dx))
    out[rows, cols] = mask[max(0, -dy):mask.shape[0] - max(0, dy),
                           max(0, -dx):mask.shape[1] - max(0, dx)]
    return out


def _rectangles(mask: numpy.ndarray, min_len: int, min_thick: int,
                tol: int) -> list[Box]:
    """Маска → осевые прямоугольники: строки с одинаковыми отрезками сливаются по высоте."""
    active: list[list[int]] = []
    found: list[list[int]] = []
    for y, row in enumerate(mask):
        finished, active = _advance(active, _runs(row), y, tol)
        found.extend(finished)
    found.extend(active)
    return [_box(rect) for rect in found if _kept(rect, min_len, min_thick)]


def _runs(row: numpy.ndarray) -> list[tuple[int, int]]:
    edges = numpy.diff(numpy.concatenate(([0], row.astype(numpy.int8), [0])))
    return list(zip(numpy.flatnonzero(edges == 1).tolist(),
                    numpy.flatnonzero(edges == -1).tolist(), strict=True))


def _advance(active: list[list[int]], runs: list[tuple[int, int]], y: int,
             tol: int) -> tuple[list[list[int]], list[list[int]]]:
    """Продолжить прямоугольники на строке y; вернуть законченные и активные."""
    finished, kept = [], []
    taken = [False] * len(runs)
    for rect in active:
        i = _match(rect, [(j, s, e) for j, (s, e) in enumerate(runs) if not taken[j]], y, tol)
        if i is None:
            finished.append(rect)
            continue
        taken[i] = True
        rect[0], rect[1], rect[3] = min(rect[0], runs[i][0]), max(rect[1], runs[i][1]), y
        kept.append(rect)
    kept += [[s, e, y, y] for i, (s, e) in enumerate(runs) if not taken[i]]
    return finished, kept


def _match(rect: list[int], candidates: list[tuple[int, int, int]], y: int,
           tol: int) -> int | None:
    for i, start, end in candidates:
        if rect[3] == y - 1 and abs(start - rect[0]) <= tol and abs(end - rect[1]) <= tol:
            return i
    return None


def _kept(rect: list[int], min_len: int, min_thick: int) -> bool:
    x0, x1, y0, y1 = rect
    width, height = x1 - x0, y1 - y0 + 1
    return max(width, height) >= min_len and min(width, height) >= min_thick


def _box(rect: list[int]) -> Box:
    """Строки включительно → прямоугольник в пикселях SVG (правый и нижний край — за пикселем)."""
    x0, x1, y0, y1 = rect
    return Box(float(x0), float(y0), float(x1), float(y1 + 1))


def _with_entrance(walls: list[Box], settings: Raster) -> list[Box]:
    """Разрыв на нижней стене — вход; нет разрыва — режем самую длинную нижнюю стену."""
    bottom = max(w.y1 for w in walls)
    line = sorted((w for w in walls
                   if w.y1 >= bottom - settings.merge_tol_px and w.x1 - w.x0 >= w.y1 - w.y0),
                  key=lambda w: w.x0)
    if any(b.x0 - a.x1 >= settings.min_segment_px for a, b in zip(line, line[1:], strict=False)):
        return walls
    return _cut_entrance(walls, line, settings)


def _cut_entrance(walls: list[Box], line: list[Box], settings: Raster) -> list[Box]:
    """Разрезать самую длинную стену нижней линии на две, оставив разрыв под вход."""
    if not line:
        return walls
    host = max(line, key=lambda w: w.x1 - w.x0)
    width = host.x1 - host.x0
    if width < settings.entrance_px + 2 * settings.min_segment_px:
        return walls
    left = host.x0 + (width - settings.entrance_px) / 2
    right = left + settings.entrance_px
    pieces = [Box(host.x0, host.y0, left, host.y1), Box(right, host.y0, host.x1, host.y1)]
    return [w for w in walls if w is not host] + pieces


def _svg(walls: list[Box], windows: list[Box], width: int, height: int) -> str:
    """SVG GenPlan: `<rect>` стен чёрным, окон голубым, холст от нуля — как пишет drawsvg."""
    lines = [SVG_HEAD.format(w=width, h=height)]
    lines += [_rect(box, WALL_FILL) for box in walls]
    lines += [_rect(box, WINDOW_FILL) for box in windows]
    lines.append("</svg>")
    return "\n".join(lines) + "\n"


def _rect(box: Box, fill: str) -> str:
    return (f'<rect x="{_num(box.x0)}" y="{_num(box.y0)}" width="{_num(box.x1 - box.x0)}" '
            f'height="{_num(box.y1 - box.y0)}" fill="{fill}" />')


def _num(value: float) -> str:
    return f"{value:g}"
