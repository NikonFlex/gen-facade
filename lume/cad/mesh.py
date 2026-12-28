"""Сериализация треугольников в метрах. glTF использует Y вверх."""

import json
import struct
from io import StringIO

from lume.cad.palette import rgb
from lume.cad.solids import Solid


def obj(parts: list[Solid]) -> bytes:
    lines = []
    n = 1
    for part in parts:
        color = " ".join(f"{c / 255:.5f}" for c in rgb(part.color))
        lines.append(f"o {part.name}")
        for face in part.faces:
            lines.extend(f"v {x} {y} {z} {color}" for x, y, z in face)
            lines.append(f"f {n} {n + 1} {n + 2}")
            n += 3
    return ("\n".join(lines) + "\n").encode()


def dxf(parts: list[Solid]) -> bytes:
    # ASCII DXF, 3DFACE повторяет третью вершину треугольника.
    out = StringIO()
    out.write("0\nSECTION\n2\nHEADER\n9\n$ACADVER\n1\nAC1032\n9\n$INSUNITS\n70\n6\n0\nENDSEC\n")
    out.write("0\nSECTION\n2\nENTITIES\n")
    for part in parts:
        for face in part.faces:
            layer = part.name.replace(":", "_")
            color = int(part.color[1:], 16)
            out.write(f"0\n3DFACE\n100\nAcDbEntity\n8\n{layer}\n420\n{color}\n100\nAcDbFace\n")
            for i, (x, y, z) in enumerate((*face, face[2])):
                out.write(f"{10 + i}\n{x}\n{20 + i}\n{y}\n{30 + i}\n{z}\n")
    out.write("0\nENDSEC\n0\nEOF\n")
    return out.getvalue().encode()


def glb(parts: list[Solid]) -> bytes:
    raw = bytearray()
    nodes, meshes, views, accessors = [], [], [], []
    for i, part in enumerate(parts):
        offset = len(raw)
        for face in part.faces:
            for x, y, z in face:
                raw.extend(struct.pack("<fff", x, z, -y))
        views.append(dict(buffer=0, byteOffset=offset, byteLength=len(raw) - offset, target=34962))
        index = len(views) - 1
        accessors.append(_positions(index, raw[offset:]))
        count = 3 * len(part.faces)
        views.append(dict(buffer=0, byteOffset=len(raw), byteLength=4 * count, target=34962))
        raw.extend((rgb(part.color) + bytes([255])) * count)
        accessors.append(
            dict(
                bufferView=index + 1, componentType=5121, count=count, type="VEC4", normalized=True
            )
        )
        meshes.append(
            dict(
                name=part.name,
                primitives=[{"attributes": {"POSITION": index, "COLOR_0": index + 1}}],
            )
        )
        extras = dict(
            material=str(part.material), category=str(part.category or part.kind), layer=part.layer
        )
        nodes.append(dict(name=part.name, mesh=i, extras=extras))
    return _encode(nodes, meshes, (accessors, views), raw)


def _encode(nodes, meshes, blocks, raw):
    accessors, views = blocks
    doc = dict(
        asset={"version": "2.0"},
        scene=0,
        scenes=[dict(nodes=list(range(len(nodes))))],
        nodes=nodes,
        meshes=meshes,
        accessors=accessors,
        bufferViews=views,
        buffers=[dict(byteLength=len(raw))],
    )
    header = json.dumps(doc).encode()
    header += b" " * (-len(header) % 4)
    return (
        struct.pack("<4sIII4s", b"glTF", 2, 28 + len(header) + len(raw), len(header), b"JSON")
        + header
        + struct.pack("<I4s", len(raw), b"BIN\0")
        + raw
    )


def _positions(index: int, block: bytearray) -> dict:
    axes = list(zip(*struct.iter_unpack("<fff", block), strict=True))
    return dict(
        bufferView=index,
        componentType=5126,
        count=len(block) // 12,
        type="VEC3",
        min=list(map(min, axes)),
        max=list(map(max, axes)),
    )
