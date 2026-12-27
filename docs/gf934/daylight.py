"""Сверка вертикальной освещённости проёмов с Radiance на той же оболочке."""

import csv
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from dev import load, rows

from lume.bench.studies import calibrate_radiance
from lume.pipeline.physics import Lighting, _frame, _trace, triangles
from lume.pipeline.study import compile_plan

SKY = """void brightfunc skyfn
2 sky sky.cal
0
0
skyfn glow emit
0
0
4 1 1 1 0
emit source hemisphere
0
0
4 0 0 1 180
void plastic black
0
0
5 0 0 0 0 0
"""


def ray(folder, scene, samples):
    root = Path("tmp/rad/pyradiance").resolve()
    env = dict(os.environ, RAYPATH=f".:{root}/lib")

    def run(name, options, body):
        return subprocess.run(  # noqa: S603
            [root / "bin" / name, *options],
            env=env,
            cwd=folder,
            input=body.encode(),
            check=True,
            stdout=subprocess.PIPE,
        ).stdout

    (folder / "sky.cal").write_text("sky = 1+2*Dz;\n")
    (folder / "test.oct").write_bytes(run("oconv", ["-"], scene))
    raw = run(
        "rtrace", "-I+ -h -ab 1 -aa 0 -ad 4096 -as 0 -lw 0.00001 -u- test.oct".split(), samples
    )
    return [float(line.split()[0]) for line in raw.splitlines()]


def points(folder, item):
    ctx = compile_plan(item.plan, item.spec, item.site).context
    scene = SKY
    i = 0
    for surf in ctx.scene.surfaces:
        for tri in triangles(surf):
            coords = " ".join(str(x) for pt in tri for x in pt)
            scene += f"black polygon t{i}\n0\n0\n9 {coords}\n"
            i += 1
    samples = ""
    for frame, slot in zip(ctx.lattice.slot_frames, ctx.lattice.lattice.slots, strict=True):
        x, y, z = _frame(frame, slot, Lighting()).origin_floor_m
        u, v, _ = frame.normal
        samples += f"{x + u * 0.002} {y + v * 0.002} {z} {u} {v} 0\n"
    frames = tuple(
        f.model_copy(
            update=dict(
                point_m=tuple(v + n * 0.002 for v, n in zip(f.point_m, f.normal, strict=True))
            )
        )
        for f in ctx.lattice.slot_frames
    )
    shifted = ctx.lattice.model_copy(update=dict(slot_frames=frames))

    def trace(a, b):
        return [
            r.entry
            for r in _trace(item.site, ctx.scene, shifted, Lighting(azimuths=a, elevations=b))
        ]

    return ctx.rays.entries, ray(folder, scene, samples), trace(4, 3), trace(16, 12)


def main():
    ref, est = {}, {}
    with TemporaryDirectory() as name, Path("outputs/gf934/radiance.csv").open("w") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["id", "slot", "radiance_lux", "lume_lux", "outside", "dense"])
        folder = Path(name)
        (free,) = ray(folder, SKY, "0 0 0 1 0 0\n")
        print("free", free)
        for k, s in rows():
            if s != "val":
                continue
            entries, values, shift, dense = points(folder, load(k, s))
            for e, value, o, d in zip(entries, values, shift, dense, strict=True):
                key = f"{k}/{e.slot_id}"
                ref[key] = 7000 * value / free
                est[key] = (e.flux_ulx - e.class3_shade_ulx) / 1e6
                writer.writerow(
                    [k, e.slot_id, ref[key], est[key], o.flux_ulx / 1e6, d.flux_ulx / 1e6]
                )
            stream.flush()
    result = calibrate_radiance(ref, est, 150)
    print(
        len(ref),
        min(ref.values()),
        min(est.values()),
        result.spearman,
        result.mean_relative_error,
        result.agreement,
    )


if __name__ == "__main__":
    main()
