"""Ортогональные фасады с однотонными заливками, свободным полем и заданным масштабом."""

import hashlib
import io
import math
from enum import StrEnum
from typing import NamedTuple

import numpy
from pydantic import BaseModel, Field

from lume.contracts.base import FROZEN_CONFIG
from lume.contracts.enums import InputFormat, OpeningShape, RoofKind
from lume.contracts.inputs import OklchColor, PlanIR, Point2D, WallSegment
from lume.data.markup_schema import FacadeMarkupSheet, OpeningMark, markup_to_plan_and_spec


class VectorizeOptions(BaseModel):
    model_config = FROZEN_CONFIG

    pixels_per_m: float = Field(default=100, gt=0, allow_inf_nan=False)
    min_side_px: int = Field(default=3, ge=2)
    storey_height_m: float = Field(default=3, gt=0)
    arch_width_ratio: float = Field(default=0.85, gt=0, lt=1)


class VectorizeFailure(StrEnum):
    INVALID_IMAGE = "invalid_image"
    DEGENERATE = "degenerate_facade"


class VectorizedFacadeResult(BaseModel):
    model_config = FROZEN_CONFIG

    sheet: FacadeMarkupSheet | None = None
    plan: PlanIR | None = None
    failure: VectorizeFailure | None = None


def _decode(raw: bytes) -> numpy.ndarray:
    from PIL import Image

    with Image.open(io.BytesIO(raw), formats=("PNG", "PPM")) as image:
        rgba = image.convert("RGBA")
        matte = Image.new("RGBA", image.size, "white")
        return numpy.asarray(Image.alpha_composite(matte, rgba).convert("RGB"))


def _oklch(rgb: numpy.ndarray) -> OklchColor:
    """sRGB → линейный RGB → OKLab (матрицы Оттоссона) → полярные координаты."""
    channels = rgb / 255.0
    linear = numpy.where(channels <= 0.04045, channels / 12.92, ((channels + 0.055) / 1.055) ** 2.4)
    lms = numpy.array(
        [
            [0.4122214708, 0.5363325363, 0.0514459929],
            [0.2119034982, 0.6806995451, 0.1073969566],
            [0.0883024619, 0.2817188376, 0.6299787005],
        ]
    )
    lab = numpy.array(
        [
            [0.2104542553, 0.7936177850, -0.0040720468],
            [1.9779984951, -2.4285922050, 0.4505937099],
            [0.0259040371, 0.7827717662, -0.8086757660],
        ]
    )
    lightness, a, b = lab @ numpy.cbrt(lms @ linear)
    chroma = math.hypot(a, b)
    hue = math.degrees(math.atan2(b, a)) % 360 if chroma > 1e-7 else 0
    return OklchColor(lightness=lightness, chroma=chroma, hue_deg=hue)


class _Elevation(NamedTuple):
    pixels: numpy.ndarray
    foreground: numpy.ndarray
    eave: int
    base: int
    wall: numpy.ndarray


def _mode(pixels: numpy.ndarray) -> numpy.ndarray:
    colors, counts = numpy.unique(pixels.reshape(-1, 3), axis=0, return_counts=True)
    return colors[counts.argmax()]


def _elevation(image: numpy.ndarray, minimum: int) -> _Elevation:
    background = _mode(numpy.concatenate((image[0], image[-1], image[:, 0], image[:, -1])))
    mask = numpy.any(image != background, axis=2)
    rows_used = mask.any(axis=1)
    occupied = mask[rows_used]
    if not len(occupied):
        raise ValueError("Нет контура")
    # Повторяющиеся края вертикальных стен устойчивы к свесам кровли.
    left = numpy.bincount(occupied.argmax(axis=1)).argmax()
    right = image.shape[1] - numpy.bincount(occupied[:, ::-1].argmax(axis=1)).argmax()
    y = numpy.flatnonzero(rows_used)
    crop = numpy.s_[y.min() : y.max() + 1, left:right]
    pixels, foreground = image[crop], mask[crop]
    if min(foreground.shape) < minimum or not foreground[0].any():
        raise ValueError("Вырожденная маска")
    # Цвет боковых кромок исключает остекление и большую часть скатов.
    wall = _mode(pixels[:, [0, -1]][foreground[:, [0, -1]]])
    painted = numpy.all(pixels == wall, axis=2)
    edges = painted[:, 0] & painted[:, -1]
    rows = numpy.flatnonzero(edges & (painted.mean(axis=1) >= 0.4))
    if len(rows) < minimum or painted.all():
        raise ValueError("Не выделена плоскость стены")
    return _Elevation(pixels, foreground, int(rows[0]), int(rows[-1]) + 1, wall)


def _component(mask: numpy.ndarray, y: int, x: int) -> numpy.ndarray:
    pending = [(y, x)]
    mask[y, x] = False
    points = []
    while pending:
        row, col = pending.pop()
        points.append((row, col))
        for r, c in ((row - 1, col), (row + 1, col), (row, col - 1), (row, col + 1)):
            if 0 <= r < mask.shape[0] and 0 <= c < mask.shape[1] and mask[r, c]:
                mask[r, c] = False
                pending.append((r, c))
    return numpy.array(points)


class _Box(NamedTuple):
    left: int
    bottom: int
    width: int
    height: int
    shape: OpeningShape
    color: numpy.ndarray


def _boxes(view: _Elevation, options: VectorizeOptions) -> list[_Box]:
    body = view.pixels[view.eave : view.base]
    mask = numpy.any(body != view.wall, axis=2)
    boxes = []
    for row, col in zip(*numpy.nonzero(mask), strict=True):
        if not mask[row, col]:
            continue
        ys, xs = _component(mask, row, col).T
        w, h = int(numpy.ptp(xs)) + 1, int(numpy.ptp(ys)) + 1
        if min(w, h) < options.min_side_px or w == mask.shape[1]:
            continue
        widths = numpy.bincount(ys - ys.min())
        top = widths[: max(2, (h + 2) // 3)]
        arched = top.min() < w * options.arch_width_ratio and top[-1] > top[0]
        shape = OpeningShape.ARCHED if arched else OpeningShape.RECTANGULAR
        bottom = len(body) - int(ys.max()) - 1
        boxes.append(_Box(int(xs.min()), bottom, w, h, shape, body[row, col]))
    return boxes


def _openings(
    boxes: list[_Box], view: _Elevation, floors: int, ppm: float
) -> tuple[OpeningMark, ...]:
    result = []
    main = next((b for b in boxes if b.bottom == 0), None)
    plinth = len(view.pixels) - view.base
    height = len(view.pixels) - view.eave
    for i, box in enumerate(boxes):
        centre = plinth + box.bottom + box.height / 2
        result.append(
            OpeningMark(
                opening_id=f"opening-{i}",
                wall_id="front",
                offset_m=box.left / ppm,
                width_m=box.width / ppm,
                height_m=box.height / ppm,
                sill_m=(plinth + box.bottom) / ppm,
                is_main_entrance=box is main,
                is_door=box.bottom == 0,
                storey=1 + int(centre * floors / height),
                shape=box.shape,
            )
        )
    return tuple(result)


def _roof(view: _Elevation, ppm: float) -> tuple[RoofKind, tuple[Point2D, ...], OklchColor | None]:
    height, width = view.foreground.shape
    eave = (height - view.eave) / ppm
    left, right = Point2D(x=0, y=eave), Point2D(x=width / ppm, y=eave)
    if not view.eave:
        return RoofKind.FLAT, (left, right), None
    peak = numpy.flatnonzero(view.foreground[0]).mean()
    ridge = Point2D(x=peak / ppm, y=height / ppm)
    color = _mode(view.pixels[: view.eave][view.foreground[: view.eave]])
    return RoofKind.GABLE, (left, ridge, right), _oklch(color)


def _sheet(view: _Elevation, options: VectorizeOptions, digest: str) -> FacadeMarkupSheet:
    ppm = options.pixels_per_m
    boxes = _boxes(view, options)
    roof, profile, color = _roof(view, ppm)
    height, width = view.foreground.shape
    eave = (height - view.eave) / ppm
    floors = max(1, round(eave / options.storey_height_m))
    wall = WallSegment(
        wall_id="front", wing_id="main", start=Point2D(x=0, y=0), end=Point2D(x=width / ppm, y=0)
    )
    return FacadeMarkupSheet(
        sheet_id=digest,
        image_sha256=digest,
        walls=(wall,),
        full_storeys=floors,
        eave_height_m=eave,
        ridge_height_m=height / ppm,
        roof_kind=roof,
        roof_contour=profile,
        plinth_height_m=(height - view.base) / ppm,
        openings=_openings(boxes, view, floors, ppm),
        wall_color=_oklch(view.wall),
        roof_color=color,
        frame_color=_oklch(_mode(numpy.array([b.color for b in boxes]))) if boxes else None,
    )


_DEFAULT = VectorizeOptions()


def vectorize_facade_raster(
    image_bytes: bytes, options: VectorizeOptions = _DEFAULT
) -> VectorizedFacadeResult:
    from PIL import Image

    try:
        pixels = _decode(image_bytes)
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return VectorizedFacadeResult(failure=VectorizeFailure.INVALID_IMAGE)
    try:
        view = _elevation(pixels, options.min_side_px)
        sheet = _sheet(view, options, hashlib.sha256(image_bytes).hexdigest())
        plan, _ = markup_to_plan_and_spec(sheet)
    except ValueError:
        return VectorizedFacadeResult(failure=VectorizeFailure.DEGENERATE)
    raster = plan.model_copy(update={"input_format": InputFormat.RASTER_PX})
    return VectorizedFacadeResult(sheet=sheet, plan=raster)
