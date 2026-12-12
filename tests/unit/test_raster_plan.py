"""Растровый план (gf#395): PNG/JPG → SVG GenPlan → препроцессор.

План рисуется Pillow из тех же прямоугольников GenPlan, что и фикстура SVG: сравнение
сигнатур сторон и проёмов показывает, что векторизатор не теряет стены и окна. Отказы —
на пустой и нечитаемой картинке. Три контура (прямоугольный, Г, П) — общий случай плана.
"""

import io

import numpy
import pytest
from PIL import Image, ImageDraw, ImageFilter
from simple_house import L_SHAPE, SIMPLE, U_SHAPE

from genfacade.plan.genplan_svg import WALL_FILL, WINDOW_FILL, Box, PlanError, parse
from genfacade.plan.raster import Raster, raster_to_svg
from genfacade.schema import OpeningKind

CONTOURS = {"simple": (), "L": L_SHAPE, "U": U_SHAPE}
NOISE = 6  # σ шума на канал: лёгкое сглаживание и зерно сканера, как на реальном растре
# Вход по умолчанию — 90 px нижней стены, а на плане 1 px = 1 см (`Raster.entrance_px`).
ENTRANCE_WIDTH_M = 0.9


def _fill(draw: ImageDraw.ImageDraw, box: Box, fill: str) -> None:
    draw.rectangle((box.x0, box.y0, box.x1 - 1, box.y1 - 1), fill=fill)


def _png(image: Image.Image, *, blur: float = 0.0, noise: int = 0) -> bytes:
    if blur:
        image = image.filter(ImageFilter.GaussianBlur(blur))
    if noise:
        pixels = numpy.asarray(image.convert("RGB")) + numpy.random.default_rng(0).normal(
            0, noise, (image.height, image.width, 3))
        image = Image.fromarray(numpy.clip(pixels, 0, 255).astype(numpy.uint8))
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


def _render(walls: list[Box], windows: list[Box], size=(1200, 700), *,
            transparent: bool = False) -> bytes:
    image = Image.new("RGBA" if transparent else "RGB", size,
                      (0, 0, 0, 0) if transparent else "white")
    draw = ImageDraw.Draw(image)
    for wall in walls:
        _fill(draw, wall, WALL_FILL)
    for window in windows:
        _fill(draw, window, WINDOW_FILL)
    return _png(image)


def _grid(plan) -> bytes:
    return _render(plan.walls, plan.windows, (round(plan.width), round(plan.height)))


def _signature(plan) -> list[tuple[float, list[tuple]]]:
    return [(round(side.length_m, 2),
             [(o.kind, round(o.x_m, 2), round(o.width_m, 2)) for o in side.openings])
            for side in plan.sides]


@pytest.mark.parametrize("contour", CONTOURS)
def test_plan_from_raster_matches_svg(contour, preprocess_svg, simple_svg):
    """Прямоугольный, Г- и П-контур: растровая копия даёт те же стороны, проёмы и вход."""
    text = simple_svg(*CONTOURS[contour])
    expected = preprocess_svg(text)
    got = preprocess_svg(raster_to_svg(_grid(parse(text))))
    assert _signature(got) == _signature(expected)


def test_blur_and_noise_do_not_change_plan(preprocess_svg):
    """Сглаживание и зерно на растре — толщина стен гуляет в пиксель, проёмы те же."""
    plan = parse(SIMPLE.read_text())
    image = Image.open(io.BytesIO(_grid(plan)))
    got = preprocess_svg(raster_to_svg(_png(image, blur=0.7, noise=NOISE)))
    assert _signature(got) == _signature(preprocess_svg(SIMPLE.read_text()))
    assert got.scale_m_per_px == pytest.approx(0.01)  # вход 90 px = 0.9 м


def test_transparent_background_is_white(preprocess_svg):
    """PNG без фона (как у rsvg-convert) читается: прозрачное подкладывается белым."""
    plan = parse(SIMPLE.read_text())
    got = preprocess_svg(raster_to_svg(_render(plan.walls, plan.windows, transparent=True)))
    assert _signature(got) == _signature(preprocess_svg(SIMPLE.read_text()))


def test_bytes_input_equals_path_input(tmp_path):
    """Байты и путь — один вход: смотрелка отдаёт картинку из памяти, CLI — файлом."""
    pixels = _grid(parse(SIMPLE.read_text()))
    path = tmp_path / "plan.png"
    path.write_bytes(pixels)
    assert raster_to_svg(pixels) == raster_to_svg(path)


def test_default_entrance_cut_in_bottom_wall(preprocess_svg):
    """Растр без единого проёма: вход режется по умолчанию в нижней стене, план читается."""
    walls = [Box(100, 100, 1100, 115), Box(100, 585, 1100, 600),
             Box(100, 100, 115, 600), Box(1085, 100, 1100, 600)]
    plan = preprocess_svg(raster_to_svg(_render(walls, [])))
    assert [side.length_m for side in plan.sides] == pytest.approx([10, 5, 10, 5])
    assert [(o.kind, round(o.rect.x1_m - o.rect.x0_m, 2)) for o in plan.openings] == [
        (OpeningKind.ENTRANCE, ENTRANCE_WIDTH_M)]
    assert plan.scale_m_per_px == pytest.approx(0.01)


def test_empty_image_refused():
    """Белый лист — не план: отказ с причиной, а не пустой SVG."""
    buffer = io.BytesIO()
    Image.new("RGB", (200, 200), "white").save(buffer, "PNG")
    with pytest.raises(PlanError, match="нет стен"):
        raster_to_svg(buffer.getvalue())


def test_unreadable_image_refused():
    """Не картинка — тоже отказ: причина от Pillow, а не трасса стека."""
    with pytest.raises(PlanError, match="не читается"):
        raster_to_svg(b"not a plan at all")


def test_custom_thresholds_split_a_thin_window():
    """Настройки видны снаружи: полоса тоньше min_window_px не считается окном."""
    pixels = _grid(parse(SIMPLE.read_text()))
    assert len(parse(raster_to_svg(pixels)).windows) == 4
    assert len(parse(raster_to_svg(pixels, Raster(min_window_px=20))).windows) == 0
