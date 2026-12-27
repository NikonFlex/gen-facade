"""Три центра OKLab с фиксированным выбором начальных точек."""

from io import BytesIO

import numpy as np
from PIL import Image, JpegImagePlugin

from lume.contracts import MaterialKind, OklchColor, PaletteSpec


def _jpeg(image: Image.Image) -> Image.Image:
    # В JPEG 4:2:0 соседние пиксели делят цветность. Для плоских заливок
    # восстанавливаем её по границам яркости и модели прореживания 2×2.
    image.draft("YCbCr", image.size)
    ycc = np.asarray(image).copy()
    y = ycc[:, :, 0]
    levels = np.unique(y)
    cuts = levels[1:][np.diff(levels) > 24]
    if 0 < len(cuts) <= 5:
        groups = np.searchsorted(cuts, y, side="right")
        masks = np.eye(len(cuts) + 1)[groups]
        blurred = masks
        for axis in (0, 1):
            pairs = (
                blurred.take(range(0, y.shape[axis], 2), axis)
                + blurred.take(range(1, y.shape[axis], 2), axis)
            ) / 2
            doubled = pairs.repeat(2, axis)
            ix = np.arange(y.shape[axis])
            blurred = (
                2 * doubled
                + doubled.take(ix - 1, axis, mode="clip")
                + doubled.take(ix + 1, axis, mode="clip")
            ) / 4
        design = blurred.reshape(y.size, -1)
        tones = np.linalg.lstsq(design, ycc[:, :, 1:].reshape(-1, 2), rcond=None)[0]
        ycc[:, :, 1:] = np.clip(np.rint(tones[groups]), 0, 255)
    return Image.frombytes("YCbCr", image.size, ycc.tobytes())


def _pixels(raw: bytes) -> np.ndarray:
    try:
        with Image.open(BytesIO(raw), formats=("PNG", "JPEG", "PPM")) as source:
            if (
                isinstance(source, JpegImagePlugin.JpegImageFile)
                and JpegImagePlugin.get_sampling(source) == 2
                and max(source.size) <= 512
                and source.width % 2 == 0
                and source.height % 2 == 0
            ):
                source = _jpeg(source)
            image = source.convert("RGB")
            image.thumbnail((256, 256), Image.Resampling.NEAREST)
            return np.asarray(image).reshape(-1, 3)
    except (OSError, ValueError, Image.DecompressionBombError, SyntaxError) as error:
        raise ValueError("photo_reference") from error


def _lab(rgb: np.ndarray) -> np.ndarray:
    # Матрицы sRGB → LMS → OKLab (Björn Ottosson).
    x = rgb / 255.0
    linear = np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)
    lms = linear @ np.array(
        [
            [0.4122214708, 0.2119034982, 0.0883024619],
            [0.5363325363, 0.6806995451, 0.2817188376],
            [0.0514459929, 0.1073969566, 0.6299787005],
        ]
    )
    return np.cbrt(lms) @ np.array(
        [
            [0.2104542553, 1.9779984951, 0.0259040371],
            [0.7936177850, -2.4285922050, 0.7827717662],
            [-0.0040720468, 0.4505937099, -0.8086757660],
        ]
    )


def _centers(raw: bytes) -> np.ndarray:
    rgb, weights = np.unique(_pixels(raw), axis=0, return_counts=True)
    points = _lab(rgb)
    centers = points[[weights.argmax()]]
    for _ in range(2):
        distances = ((points[:, None] - centers) ** 2).sum(axis=2)
        index = (weights * distances.min(axis=1)).argmax()
        centers = np.vstack((centers, points[index]))
    for _ in range(32):
        group = ((points[:, None] - centers) ** 2).sum(axis=2).argmin(axis=1)
        mass = np.bincount(group, weights=weights, minlength=3)
        updated = centers.copy()
        for i in np.flatnonzero(mass):
            mask = group == i
            updated[i] = np.average(points[mask], weights=weights[mask], axis=0)
        if np.array_equal(updated, centers):
            break
        centers = updated
    # Реальный цвет около медианы устойчив к JPEG-ореолам на границах.
    for i in np.flatnonzero(mass):
        mask = group == i
        centers[i] = np.median(np.repeat(points[mask], weights[mask], axis=0), axis=0)
    return centers[np.argsort(-mass, kind="stable")]


def _color(point: np.ndarray) -> OklchColor:
    lightness, a, b = point
    return OklchColor(
        lightness=np.clip(lightness, 0, 1),
        chroma=np.hypot(a, b),
        hue_deg=np.degrees(np.arctan2(b, a)) % 360,
    )


def extract_photo_palette(
    image_bytes: bytes, fallback_materials: tuple[MaterialKind, MaterialKind, MaterialKind]
) -> PaletteSpec:
    main, second, accent = map(_color, _centers(image_bytes))
    return PaletteSpec(
        primary_pct=60,
        secondary_pct=30,
        accent_pct=10,
        primary_material=fallback_materials[0],
        secondary_material=fallback_materials[1],
        accent_material=fallback_materials[2],
        primary_color=main,
        secondary_color=second,
        accent_color=accent,
    )
