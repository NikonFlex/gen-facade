"""Контроль внимания на кадрах пилота. Координаты получены только из исходного дома."""
import json
import math
import sys
from pathlib import Path

from PIL import Image

from tools.hybrid.gf40 import vision

BOXES = Path(__file__).with_name("doors.json")
A, E = .18, .14


def project(point, center, distance):
    x, y, z = (p-c for p, c in zip(point, center, strict=True))
    t = math.sin(A)*x + math.cos(A)*z
    depth = distance - t*math.cos(E) - y*math.sin(E)
    focal = 210/math.tan(math.radians(17.5))
    return (380 + focal*(math.cos(A)*x - math.sin(A)*z)/depth,
            210 - focal*(math.cos(E)*y - math.sin(E)*t)/depth)


def coordinates(name):
    data = json.loads(Path(f"outputs/site/art/{name}.3d.json").read_text())
    xs, ys = zip(*data["corners"], strict=True)
    h = data["eaves_m"]
    center = ((max(xs)+min(xs))/2, h/2, -(max(ys)+min(ys))/2)
    dist = 2.35*math.hypot(max(xs)-min(xs), max(ys)-min(ys), h)/2
    wall = next(w for w in data["walls"] if w["side"] == 0)
    door, = [e for e in wall["openings"] if e["cls"] == "door"]
    if wall["left"][1] != wall["right"][1]:
        raise ValueError(name)
    x = wall["left"][0]+(door["x0"]+door["x1"])/2
    z = -wall["left"][1]
    u, v = project((x, door["y1"]+.18, z), center, dist)
    scale = project((x, door["y1"]-.82, z), center, dist)[1]-v
    return round(u), round(v), round(scale)


def timber(rgb):
    r, g, b = rgb
    return r-g > 24 and g-b > 12


def prepare():
    names = sorted({p.stem.split("-")[0] for p in vision.IMAGES.glob("*.png")})
    data = {n: coordinates(n) for n in names}
    BOXES.write_text(json.dumps(data))
    for n, (x, y, s) in data.items():
        cuts = []
        for tag in ("entry", "shift"):
            with Image.open(vision.IMAGES/f"{n}-{tag}.png") as im:
                crop = im.convert("RGB").crop((x-s, y-s, x+s, y+s))
                crop.save(f"outputs/night/{n}-{tag}.png")
                cuts.append((im.getpixel((x, y)), timber(im.getpixel((x, y))[:3])))
        print(n, (x, y, s), cuts)


def run(out):
    out.mkdir(parents=True)
    processor, model = vision.load_vlm_4bit(vision.DEFAULT_VLM_MODEL)
    print(model.config.name_or_path, model.config._commit_hash)
    data = json.loads(BOXES.read_text())
    rows = []
    for n in sorted(data, key=lambda k: (k not in vision.DEV, k)):
        x, y, s = data[n]
        for tag in ("entry", "shift"):
            name = n+"-"+tag
            with Image.open(vision.IMAGES/f"{name}.png") as im:
                crop = im.convert("RGB").crop((x-s, y-s, x+s, y+s)).resize((336, 336))
                for kind in ("original", "color"):
                    for flip in (False, True):
                        text = "What color is the wall at the center? "
                        text += "A = cream, B = brown." if flip else "A = brown, B = cream."
                        text += " Reply only A or B."
                        response = vision.infer(model, processor, crop, flip,
                                                text if kind == "color" else None)
                        rows.append(dict(name=name, kind=kind, **response))
        print(n, [r["raw"] for r in rows[-8:]], flush=True)
        (out/"focus.json").write_text(json.dumps(rows))
        if len(rows) == 16 and all(r["answer"] is None for r in rows):
            raise ValueError("нет ответов на двух контрольных домах")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        run(Path(sys.argv[1]))
    else:
        prepare()
