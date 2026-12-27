"""PDF 1.7 с TrueType (Windows Unicode BMP, cmap 4), без шрифтов хоста."""

import struct
from bisect import bisect_left

from lume.cad.drawing import INK, Page
from lume.contracts.results import A3_HEIGHT_MM, A3_WIDTH_MM

_PT = 72 / 25.4
_SYSTEM = "/CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >>"


def _word(raw: bytes, pos: int) -> int:
    return struct.unpack_from(">H", raw, pos)[0]


def _tables(raw: bytes) -> dict[bytes, bytes]:
    if raw[:4] != b"\x00\x01\x00\x00":
        raise ValueError("Ожидается TrueType")
    entries = struct.iter_unpack(">4s4xII", raw[12 : 12 + 16 * _word(raw, 4)])
    return {tag: raw[offset : offset + size] for tag, offset, size in entries}


def _font_name(table: bytes) -> str:
    records = struct.iter_unpack(">HH2xHHH", table[6 : 6 + 12 * _word(table, 2)])
    length, start = next((n, i) for platform, _, key, n, i in records if platform == 3 and key == 6)
    offset = _word(table, 4) + start
    return table[offset : offset + length].decode("utf-16be")


def _glyphs(cmap: bytes, chars: list[int]) -> list[int]:
    records = struct.iter_unpack(">HHI", cmap[4 : 4 + 8 * _word(cmap, 2)])
    block = cmap[next(i for p, e, i in records if (p, e) == (3, 1) and _word(cmap, i) == 4) :]
    count = _word(block, 6) // 2
    ends = struct.unpack_from(f">{count}H", block, 14)
    ids = []
    for char in chars:
        i = bisect_left(ends, char)
        pos = 16 + 2 * (count + i)
        start = _word(block, pos)
        delta = _word(block, pos + 2 * count)
        loc = pos + 4 * count
        skip = _word(block, loc)
        value = _word(block, loc + skip + 2 * (char - start)) if skip else char
        ids.append((value + delta) % 65536 if char >= start else 0)
    return ids


def _stream(data: bytes, extra: str = "") -> bytes:
    return f"<< /Length {len(data)} {extra} >>\nstream\n".encode() + data + b"\nendstream"


def _font(raw: bytes, chars: list[int]) -> tuple[str, list[bytes]]:
    tables = _tables(raw)
    name = _font_name(tables[b"name"])
    glyphs = _glyphs(tables[b"cmap"], [c for c in chars if c < 65535])
    if len(glyphs) != len(chars) or 0 in glyphs:
        raise ValueError("В шрифте нет символов чертежа")
    scale = 1000 / _word(tables[b"head"], 18)
    last = _word(tables[b"hhea"], 34) - 1
    widths = [round(_word(tables[b"hmtx"], 4 * min(g, last)) * scale) for g in glyphs]
    bbox = " ".join(str(round(v * scale)) for v in struct.unpack_from(">4h", tables[b"head"], 36))
    asc, desc = (round(v * scale) for v in struct.unpack_from(">hh", tables[b"hhea"], 4))
    font = f"/Type /Font /BaseFont /{name}"
    parent = f"<< {font} /Subtype /Type0 /Encoding /Identity-H /DescendantFonts [4 0 R] "
    child = f"<< {font} /Subtype /CIDFontType2 {_SYSTEM} /FontDescriptor 5 0 R "
    descriptor = (
        f"<< /Type /FontDescriptor /FontName /{name} /Flags 32 /FontBBox [{bbox}] "
        f"/Ascent {asc} /Descent {desc} /CapHeight {asc} /ItalicAngle 0 /StemV 80 "
        "/FontFile2 6 0 R >>"
    )
    sizes = " ".join(map(str, widths))
    return name, [
        (parent + "/ToUnicode 8 0 R >>").encode(),
        (child + f"/CIDToGIDMap 7 0 R /W [1 [{sizes}]] >>").encode(),
        descriptor.encode(),
        _stream(raw, f"/Length1 {len(raw)}"),
        _stream(struct.pack(f">{len(chars) + 1}H", 0, *glyphs)),
        _unicode(chars),
    ]


def _unicode(chars: list[int]) -> bytes:
    lines = [
        "/CIDInit /ProcSet findresource begin 12 dict begin begincmap",
        _SYSTEM + " def",
        "/CMapName /Lume def /CMapType 2 def",
        "1 begincodespacerange <0000> <FFFF> endcodespacerange",
    ]
    for start in range(0, len(chars), 100):
        batch = chars[start : start + 100]
        lines.append(f"{len(batch)} beginbfchar")
        lines.extend(f"<{i:04X}> <{c:04X}>" for i, c in enumerate(batch, start + 1))
        lines.append("endbfchar")
    lines.append("endcmap CMapName currentdict /CMap defineresource pop end end")
    return _stream("\n".join(lines).encode())


def _rgb(color: str) -> str:
    return " ".join(f"{c / 255:.4f}" for c in bytes.fromhex(color[1:]))


def _content(page: Page, codes: dict[str, str]) -> bytes:
    commands = [f"{_PT:.7f} 0 0 -{_PT:.7f} 0 {A3_HEIGHT_MM * _PT:.7g} cm 0.25 w {_rgb(INK)} RG"]
    for panel in page:
        for stroke in panel.strokes:
            commands.append(f"{stroke.width} w {_rgb(stroke.ink)} RG")
            for ring in (stroke.points, *stroke.holes):
                x, y = ring[0]
                commands.append(f"{x:.4f} {y:.4f} m")
                commands.extend(f"{x:.4f} {y:.4f} l" for x, y in ring[1:])
            commands.append(f"{_rgb(stroke.fill)} rg b*" if stroke.fill else "S")
        commands.append(_rgb(INK) + " rg")
        for label in panel.labels:
            encoded = "".join(codes[c] for c in label.text)
            commands.append(
                f"BT /F {label.size} Tf 1 0 0 -1 {label.x:.4f} {label.y:.4f} Tm <{encoded}> Tj ET"
            )
    return _stream("\n".join(commands).encode())


def _file(objects: list[bytes]) -> bytes:
    data = bytearray(b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n")
    count = len(objects) + 1
    index = [f"xref\n0 {count}\n0000000000 65535 f \n"]
    for i, body in enumerate(objects, 1):
        index.append(f"{len(data):010d} 00000 n \n")
        data.extend(f"{i} 0 obj\n".encode() + body + b"\nendobj\n")
    index.append(f"trailer\n<< /Size {count} /Root 1 0 R >>\nstartxref\n{len(data)}\n%%EOF\n")
    return bytes(data) + "".join(index).encode()


def pdf(pages: list[Page], raw: bytes) -> tuple[str, bytes]:
    chars = sorted(
        {ord(c) for page in pages for panel in page for label in panel.labels for c in label.text}
    )
    name, fonts = _font(raw, chars)
    codes = {chr(c): f"{i:04X}" for i, c in enumerate(chars, 1)}
    refs = " ".join(f"{9 + i * 2} 0 R" for i in range(len(pages)))
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{refs}] /Count {len(pages)} >>".encode(),
        *fonts,
    ]
    box = f"[0 0 {A3_WIDTH_MM * _PT:.7g} {A3_HEIGHT_MM * _PT:.7g}]"
    for page in pages:
        objects.append(
            (
                f"<< /Type /Page /Parent 2 0 R /MediaBox {box} "
                f"/Resources << /Font << /F 3 0 R >> >> /Contents {len(objects) + 2} 0 R >>"
            ).encode()
        )
        objects.append(_content(page, codes))
    return name, _file(objects)
