"""Самодостаточная повторная анкета из ведомости и двух каталогов изображений."""

import base64
import csv
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
LABELS = {
    "bay": "эркер",
    "extension": "пристройка",
    "l": "Г-образный план",
    "t": "Т-образный план",
    "u": "П-образный план",
    "rectangle": "прямоугольник",
}


def build(current: Path, archive: Path, output: Path, version: str) -> None:
    records = []
    with (HERE.parent / "acceptance/pairs.csv").open() as source:
        for row in csv.DictReader(source):
            paths = {
                "LUME": current / f"p{row['slot']}.jpg",
                "3.7": archive / f"{row['archive']}.webp",
            }
            order = sorted(paths, key=lambda x: x == row["first"])
            images, urls = [], []
            for name in order:
                path = paths[name]
                data = path.read_bytes()
                images.append(hashlib.sha256(data).hexdigest())
                mime = "jpeg" if path.suffix == ".jpg" else "webp"
                urls.append(f"data:image/{mime};base64," + base64.b64encode(data).decode())
            floors = {"1": "1 этаж", "2": "2 этажа"}[row["floors"]]
            records.append(
                {
                    "pair": int(row["pair"]),
                    "order": order,
                    "brief": f"{row['style']} · {floors} · {LABELS[row['outline']]}",
                    "version": version,
                    "images": images,
                    "urls": urls,
                }
            )
    if len(records) != 14 or not version.strip():
        raise ValueError("Нужны версия и все 14 пар")
    template = (HERE / "form.html").read_text()
    output.write_text(template.replace("/*DATA*/", json.dumps(records).replace("<", r"\u003c")))


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4])
