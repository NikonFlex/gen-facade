"""PNG-превью листа для проверки глазами."""

import importlib
import shutil
import subprocess  # noqa: S404 — вызываем только rsvg-convert с путями, которые пишем сами
from pathlib import Path


def to_png(svg: Path, png: Path, width_px: int) -> bool:
    """rsvg-convert или cairosvg, если есть в окружении; иначе превью пропускается (False)."""
    exe = shutil.which("rsvg-convert")
    if exe is not None:
        subprocess.run([exe, "-w", str(width_px), "-o", str(png), str(svg)], check=True)  # noqa: S603
        return True
    try:
        cairosvg = importlib.import_module("cairosvg")
    except ImportError:
        return False
    cairosvg.svg2png(url=str(svg), write_to=str(png), output_width=width_px)
    return True
