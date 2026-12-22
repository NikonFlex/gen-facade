"""Локальная копия галереи GF8.5, включая кадры критика."""

import json
import re
import zipfile
from pathlib import Path

import tools.hybrid.gf6.pack

FILES = (
    "index.html",
    "styles.css",
    "data.json",
    "app.mjs",
    "state85.mjs",
    "state.mjs",
    "patch.mjs",
    "schema.mjs",
    "viewport.mjs",
    "studio/index.html",
)
README = """GF8.5 · Проверка дома

Распакуйте архив полностью. В каталоге с файлом start.py запустите
python3 start.py (в Windows — py start.py). Требуются Python 3.9+ и
браузер с WebGL. Сервер доступен только на этом компьютере.
Для остановки нажмите Ctrl+C в терминале.

Начните с h11, «Палитра и вход». Сравните три кнопки в разделе
«Сравнение шкал». Чтобы увидеть входные кадры визуального критика,
выберите «Команда + CLIP». Для h25 выберите «Свет и сад».
Методы показывают записанные решения. Загружать модели не требуется.
"""


def build(site: Path, out: Path):
    data = json.loads((site / "data.json").read_text())
    keys = {v["key"] for rec in data["records"] for side in rec["views"] for v in side}
    if not keys or not all(re.fullmatch(r"[a-f0-9]{64}", key) for key in keys):
        raise ValueError("Invalid image identifier")
    names = [*FILES, *(f"views/{key}.png" for key in sorted(keys))]
    for name in names:
        src = site / name
        if not src.is_file() or src.resolve() != site.resolve() / name:
            raise ValueError(name)
    tmp = out.with_suffix(".tmp")
    with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("README.txt", README)
        z.writestr("start.py", tools.hybrid.gf6.pack.START_PY.replace("GF6", "GF8.5"))
        for name in names:
            z.write(site / name, "site/" + name)
    tmp.replace(out)


if __name__ == "__main__":
    root = Path("outputs/gf85")
    build(root / "web", root / "GF85.zip")
