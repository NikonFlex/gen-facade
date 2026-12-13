"""CV-пипетка палитры дома по растровому фото-референсу (gf#394).

Без GPU и тяжёлых весов извлекает реальные цвета ключевых зон фасада (крыша, основная стена,
контрастные рамы/наличники, цоколь) через детерминированный k-means в CIELAB с фильтрацией неба
и листвы. Используется и как точный источник HEX-цветов поверх VLM, и как CPU-fallback.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from PIL import Image

from genfacade.metrics import color_harmony
from genfacade.schema import PaletteRole

_WORK_SIZE = (160, 120)
_KMEANS_ITERS = 8
_TRIM_MIN_DE = 12.0
_VIVID_CHROMA_RATIO = 1.4


@dataclass(frozen=True)
class ReferencePalette:
    """Извлечённая палитра фото-референса и признак смелой/насыщенной окраски."""

    colors: dict[PaletteRole, str]
    vivid: bool = False


def extract_reference_palette(image: Path | bytes) -> ReferencePalette:
    """Снять палитру (`MAIN`, `ROOF`, `TRIM`, `PLINTH`) с растрового фото или рендера дома."""
    img = load_rgb(image).resize(_WORK_SIZE, Image.Resampling.BILINEAR)
    width, height = img.size
    x0, x1 = int(width * 0.12), int(width * 0.88)

    roof_pixels = _crop_pixels(img, x0, int(height * 0.08), x1, int(height * 0.34))
    wall_pixels = _crop_pixels(img, x0, int(height * 0.32), x1, int(height * 0.76))
    plinth_pixels = _crop_pixels(img, x0, int(height * 0.74), x1, int(height * 0.92))

    colors: dict[PaletteRole, str] = {}
    wall_clusters = _dominant_clusters(wall_pixels, k=3, skip_sky=True, skip_foliage=True)
    if wall_clusters:
        main_hex = wall_clusters[0][0]
        colors[PaletteRole.MAIN] = main_hex
        trim_hex = _pick_contrasting(wall_clusters[1:], main_hex)
        if trim_hex is not None:
            colors[PaletteRole.TRIM] = trim_hex

    roof_clusters = _dominant_clusters(roof_pixels, k=2, skip_sky=True, skip_foliage=False)
    if roof_clusters:
        colors[PaletteRole.ROOF] = roof_clusters[0][0]

    plinth_clusters = _dominant_clusters(plinth_pixels, k=2, skip_sky=False, skip_foliage=True)
    if plinth_clusters:
        colors[PaletteRole.PLINTH] = plinth_clusters[0][0]

    vivid = False
    if PaletteRole.MAIN in colors:
        _, chroma, _ = color_harmony.hex_to_oklch(colors[PaletteRole.MAIN])
        vivid = chroma > color_harmony.MAIN_CHROMA_CAP * _VIVID_CHROMA_RATIO
    return ReferencePalette(colors=colors, vivid=vivid)


def load_rgb(image: Path | bytes) -> Image.Image:
    """Открыть путь или байты изображения в режиме RGB."""
    source = BytesIO(image) if isinstance(image, bytes) else image
    with Image.open(source) as opened:
        return opened.convert("RGB")


def _crop_pixels(
    img: Image.Image, x0: int, y0: int, x1: int, y1: int
) -> list[tuple[int, int, int]]:
    raw = img.crop((x0, y0, x1, y1)).tobytes()
    return [(raw[i], raw[i + 1], raw[i + 2]) for i in range(0, len(raw), 3)]


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"


def _is_sky(rgb: tuple[int, int, int]) -> bool:
    r, g, b = rgb
    return b > 175 and b - r > 22 and (r + g + b) > 460


def _is_foliage(rgb: tuple[int, int, int]) -> bool:
    r, g, b = rgb
    return g > 70 and g - r > 18 and g - b > 20 and g < 220


def _filter_pixels(
    pixels: Sequence[tuple[int, int, int]],
    *,
    skip_sky: bool,
    skip_foliage: bool,
) -> list[tuple[int, int, int]]:
    kept = [
        p for p in pixels
        if not (skip_sky and _is_sky(p)) and not (skip_foliage and _is_foliage(p))
    ]
    return kept if len(kept) >= 24 else list(pixels)


def _dominant_clusters(
    pixels: Sequence[tuple[int, int, int]],
    *,
    k: int,
    skip_sky: bool,
    skip_foliage: bool,
) -> list[tuple[str, int]]:
    filtered = _filter_pixels(pixels, skip_sky=skip_sky, skip_foliage=skip_foliage)
    if not filtered:
        return []
    step = max(1, len(filtered) // 600)
    sample = filtered[::step]
    labs = [color_harmony.hex_to_lab(_rgb_to_hex(p)) for p in sample]
    centers = _kmeans_lab(labs, min(k, len(labs)))
    ranked = sorted(centers, key=lambda item: item[1], reverse=True)
    return [(color_harmony.lab_to_hex(*lab), count) for lab, count in ranked if count > 0]


def _kmeans_lab(
    points: Sequence[tuple[float, float, float]], k: int
) -> list[tuple[tuple[float, float, float], int]]:
    ordered = sorted(points, key=lambda p: p[0])
    step = max(1, len(ordered) // k)
    centers = [ordered[min(i * step, len(ordered) - 1)] for i in range(k)]
    counts = [0] * k
    for _ in range(_KMEANS_ITERS):
        sums = [[0.0, 0.0, 0.0] for _ in range(k)]
        counts = [0] * k
        for pt in points:
            best = _nearest_center(pt, centers)
            sums[best][0] += pt[0]
            sums[best][1] += pt[1]
            sums[best][2] += pt[2]
            counts[best] += 1
        centers = [
            (sums[i][0] / counts[i], sums[i][1] / counts[i], sums[i][2] / counts[i])
            if counts[i]
            else centers[i]
            for i in range(k)
        ]
    return list(zip(centers, counts, strict=True))


def _nearest_center(
    pt: tuple[float, float, float],
    centers: Sequence[tuple[float, float, float]],
) -> int:
    best_i = 0
    best_d = float("inf")
    for idx, c in enumerate(centers):
        d = (pt[0] - c[0]) ** 2 + (pt[1] - c[1]) ** 2 + (pt[2] - c[2]) ** 2
        if d < best_d:
            best_d = d
            best_i = idx
    return best_i


def _pick_contrasting(clusters: Sequence[tuple[str, int]], main_hex: str) -> str | None:
    main_lab = color_harmony.hex_to_lab(main_hex)
    for hex_color, _ in clusters:
        if color_harmony.delta_e00(main_lab, color_harmony.hex_to_lab(hex_color)) >= _TRIM_MIN_DE:
            return hex_color
    return None
