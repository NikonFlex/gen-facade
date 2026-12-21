"""Независимая сверка двух выпусков gf#855 и проёмов в 3D с разметкой."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from tools.hybrid.fresh.pilot33.generate import dumps


def wall_delta(elements, openings, differences=None):
    expected = [e for e in elements if e["cls"] in ("window", "door")]
    delta = 0.0
    for e, o in zip(expected, openings, strict=True):
        v = e.get("variant") or {}
        if (e["cls"], v.get("cols", 1), v.get("rows", 1)) != (o["cls"], o["cols"], o["rows"]):
            raise ValueError("Разошлись класс проёма или переплёт в 3D")
        x, y = e["x_m"], e["y_m"]
        error = max(
            abs(o["x0"] - x),
            abs(o["y0"] - y),
            abs(o["x1"] - x - e["w_m"]),
            abs(o["y1"] - y - e["h_m"]),
        )
        delta = max(delta, error)
        if error > 1e-6 and differences is not None:
            differences[v.get("kind", e["cls"])] += 1
    return delta


def geometry(root, rows):
    counts = Counter()
    differences = Counter()
    max_delta = 0.0
    worst = None
    for row in rows:
        key = row["id"]
        data = json.loads((root / "projects" / key / "house.json").read_bytes())
        s = json.loads((root / "synthetic" / f"{key}.json").read_bytes())
        orig = s["sheet"]["facades"]
        if (s["id"], s["split"], s["texts"][0]["text"]) != (key, row["split"], row["text"]):
            raise ValueError("Нарушена связь разметки с каталогом")
        for a, b in zip(orig, data["walls"], strict=True):
            counts["walls"] += 1
            if a["side"]["index"] != b["side"]:
                raise ValueError("Нарушен порядок сторон")
            delta = wall_delta(a["elements"], b["openings"], differences)
            if delta > max_delta:
                max_delta = delta
                worst = [key, b["side"]]
            counts["clipped_walls"] += int(delta > 1e-6)
            counts.update(o["cls"] for o in b["openings"])
        counts["stepped"] += int(any(f["runs"] for f in orig))
        counts["extra_door"] += sum(
            o["external"] and o["kind"] == "door" for o in s["plan"]["openings"]
        )
        counts["russian_timber"] += int(s["sheet"]["spec"]["style"] == "russian_timber")
    return {
        "counts": counts,
        "edge_differences": differences,
        "max_edge_m": max_delta,
        "worst": worst,
    }


def decor_delta(source, restored):
    def counts(wall):
        return Counter(e.cls for e in wall.elements if e.cls not in {"window", "door"})

    a, b = counts(source), counts(restored)
    return a - b, b - a


def details(root):
    """После ревью проверяем и производные элементы. В отбор этот показатель не входил."""
    from genfacade import parts, snap
    from genfacade.datasets import store
    from genfacade.schema import Mode, Source
    from genfacade.train import tokens
    from tools.hybrid.fresh.pilot33.generate import profile

    cfg = profile()
    report: dict[Mode, dict] = {
        mode: {
            "houses": 0,
            "lost": Counter(),
            "added": Counter(),
            "first": None,
            "decoded_changed": 0,
            "lost_houses": 0,
            "added_houses": 0,
        }
        for mode in Mode
    }
    for key in store.ids(root, Source.SYNTHETIC):
        sheet = store.read(root, Source.SYNTHETIC, key).sheet
        for mode, stat in report.items():
            changed = removed = extra = pre = False
            for _, unit in parts.records(key, sheet):
                bare = tokens.given_sides(tokens.bare(unit), mode)
                decoded = tokens.decode(tokens.answer(unit, mode, cfg), bare, cfg)
                restored = snap.snap(decoded, cfg.checks)
                for src, raw, dst in zip(
                    unit.facades, decoded.facades, restored.facades, strict=True
                ):
                    pre = pre or any(decor_delta(src, raw))
                    lost, added = decor_delta(src, dst)
                    if lost or added:
                        changed = True
                        removed = removed or bool(lost)
                        extra = extra or bool(added)
                        stat["lost"].update(lost)
                        stat["added"].update(added)
                        stat["first"] = stat["first"] or key
            stat["houses"] += int(changed)
            stat["lost_houses"] += int(removed)
            stat["added_houses"] += int(extra)
            stat["decoded_changed"] += int(pre)
    return report


def compare(left, right):
    # Дата и ревизия в описях, разрешения файлов и время упаковки ZIP зависят от запуска.
    volatile = {"settings.json", "synthetic/_manifest.json", "synthetic/_tokens.json"}

    def stable(root):
        return {
            k: v
            for k, v in json.loads((root / "checks.json").read_bytes()).items()
            if k not in volatile
        }

    a, b = stable(left), stable(right)
    if a != b:
        changed = [p for p in set(a) | set(b) if a.get(p) != b.get(p)]
        raise ValueError(f"{len(changed)} отличий, пример {sorted(changed)[0]}")
    for path in volatile:
        x, y = [json.loads((root / path).read_bytes()) for root in (left, right)]
        for key in ("date", "git_sha"):
            x.pop(key, None)
            y.pop(key, None)
        if x != y:
            raise ValueError(f"Изменилась опись {path}")
    rows = json.loads((right / "rows.json").read_bytes())
    return {
        "files": len(a),
        "sha256": hashlib.sha256(dumps(a).encode()).hexdigest(),
        "geometry": geometry(right, rows),
        "details": details(right),
    }


def main():
    from tools.hybrid.fresh.pilot33.release import verify

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("left", type=Path)
    cli.add_argument("right", type=Path)
    args = cli.parse_args()
    for path in (args.left, args.right):
        verify(path)
    print(dumps(compare(args.left, args.right)))


if __name__ == "__main__":
    main()
