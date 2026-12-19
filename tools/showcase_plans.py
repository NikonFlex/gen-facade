"""Процедурный генератор 20 разнообразных непрямоугольных SVG-планов в формате GenPlan (gf#774).

Каждый план строится по правилам `tests/fixtures/make_nonrect_houses.py`:
1 px = 1 см, стены — чёрные `<rect>` толщиной 15 px внутрь контура, окна — разрывы `#99ccff`,
входная дверь — разрыв 90 см со створкой 5 px и четвертью дуги. Все 20 контуров ортогональны,
не имеют самопересечений и проверены препроцессором `genfacade.plan.preprocess`.
"""

from __future__ import annotations

from dataclasses import dataclass

WALL_PX = 15
LEAF_PX = 5
ORIGIN = (100, 100)
MARGIN = 100


@dataclass(frozen=True)
class Opening:
    """Проём на ребре плана (отступ от начала ребра и ширина в сантиметрах)."""

    offset: int
    width: int
    door: bool = False


@dataclass(frozen=True)
class ProceduralPlan:
    """Описание одного процедурного плана дома."""

    filename: str
    footprint: str
    title: str
    ring: tuple[tuple[int, int], ...]
    openings: dict[int, tuple[Opening, ...]]


def _w(offset: int, width: int) -> Opening:
    return Opening(offset, width)


def _d(offset: int) -> Opening:
    return Opening(offset, 90, door=True)


def _unit(a: tuple[int, int], b: tuple[int, int]) -> tuple[int, int]:
    return (b[0] > a[0]) - (b[0] < a[0]), (b[1] > a[1]) - (b[1] < a[1])


def _rect(x0: float, y0: float, x1: float, y1: float, fill: str) -> str:
    x0, x1, y0, y1 = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)
    return f'<rect x="{x0:g}" y="{y0:g}" width="{x1 - x0:g}" height="{y1 - y0:g}" fill="{fill}" />'


def _is_reflex(ring: list[tuple[int, int]], idx: int) -> bool:
    """Вершина `idx` — внутренний угол (поворот налево при обходе по часовой стрелке на экране)."""
    a, b, c = ring[idx - 1], ring[idx], ring[(idx + 1) % len(ring)]
    return (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]) < 0


def render_plan_svg(plan: ProceduralPlan) -> str:
    """Собрать SVG плана в формате GenPlan (1 px = 1 см)."""
    ring = [(x + ORIGIN[0], y + ORIGIN[1]) for x, y in plan.ring]
    width = max(x for x, _ in ring) + MARGIN
    height = max(y for _, y in ring) + MARGIN
    body: list[str] = []
    n = len(ring)
    for idx in range(n):
        a, b = ring[idx], ring[(idx + 1) % n]
        dx, dy = _unit(a, b)
        inward = (-dy, dx)
        length = abs(b[0] - a[0]) + abs(b[1] - a[1])
        lo = -WALL_PX if _is_reflex(ring, idx) else 0
        hi = length + (WALL_PX if _is_reflex(ring, (idx + 1) % n) else 0)
        gaps = sorted(plan.openings.get(idx, ()), key=lambda item: item.offset)
        cuts: list[tuple[int, int]] = []
        pos = lo
        for gap in gaps:
            cuts.append((pos, gap.offset))
            pos = gap.offset + gap.width
        cuts.append((pos, hi))

        def _box(
            t0: int, t1: int, a=a, dx=dx, dy=dy, inward=inward
        ) -> tuple[float, float, float, float]:
            return (
                a[0] + dx * t0,
                a[1] + dy * t0,
                a[0] + dx * t1 + inward[0] * WALL_PX,
                a[1] + dy * t1 + inward[1] * WALL_PX,
            )

        body += [_rect(*_box(t0, t1), "#000000") for t0, t1 in cuts if t1 > t0]
        body += [
            _rect(*_box(gap.offset, gap.offset + gap.width), "#99ccff")
            for gap in gaps
            if not gap.door
        ]
    for idx in range(n):
        a = ring[idx]
        dx, dy = _unit(a, ring[(idx + 1) % n])
        inward = (-dy, dx)
        for gap in (item for item in plan.openings.get(idx, ()) if item.door):
            hinge = (
                a[0] + dx * gap.offset + inward[0] * WALL_PX,
                a[1] + dy * gap.offset + inward[1] * WALL_PX,
            )
            jamb = (hinge[0] + dx * gap.width, hinge[1] + dy * gap.width)
            tip = (hinge[0] + inward[0] * gap.width, hinge[1] + inward[1] * gap.width)
            body.append(
                _rect(hinge[0], hinge[1], tip[0] + dx * LEAF_PX, tip[1] + dy * LEAF_PX, "#000000")
            )
            body.append(
                f'<path d="M{jamb[0]:.1f},{jamb[1]:.1f} A{gap.width},{gap.width},0,0,0,'
                f'{tip[0]:.1f},{tip[1]:.1f}" stroke="#000000" fill="none" stroke-width="5" />'
            )
    head = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"\n'
        f'     width="{width}" height="{height}" viewBox="0 0 {width} {height}">\n'
        "<defs>\n</defs>\n"
    )
    return head + "\n".join(body) + "\n</svg>\n"


PROCEDURAL_PLANS: tuple[ProceduralPlan, ...] = (
    # 1. Z-образная вилла (15×11 м)
    ProceduralPlan(
        filename="proc_01_z_villa_15x11.svg",
        footprint="z_villa",
        title="Z-образная вилла 15×11 м",
        ring=(
            (0, 0),
            (1000, 0),
            (1000, 450),
            (1500, 450),
            (1500, 1100),
            (500, 1100),
            (500, 650),
            (0, 650),
        ),
        openings={
            0: (_w(130, 180), _w(440, 140), _w(720, 160)),
            1: (_w(140, 130),),
            2: (_w(130, 190),),
            3: (_w(130, 150), _w(400, 130)),
            4: (_w(140, 170), _d(440), _w(660, 200)),
            5: (_w(130, 140),),
            6: (_w(150, 180),),
            7: (_w(120, 160), _w(390, 130)),
        },
    ),
    # 2. H-образная усадьба с двумя дворами (16×12 м)
    ProceduralPlan(
        filename="proc_02_h_manor_16x12.svg",
        footprint="h_manor",
        title="H-образная усадьба 16×12 м",
        ring=(
            (0, 0),
            (500, 0),
            (500, 350),
            (1100, 350),
            (1100, 0),
            (1600, 0),
            (1600, 1200),
            (1100, 1200),
            (1100, 850),
            (500, 850),
            (500, 1200),
            (0, 1200),
        ),
        openings={
            0: (_w(150, 170),),
            2: (_w(160, 240),),
            4: (_w(160, 150),),
            5: (_w(150, 180), _w(500, 200), _w(870, 160)),
            6: (_w(150, 160),),
            8: (_w(120, 130), _d(310)),
            10: (_w(140, 180),),
            11: (_w(140, 160), _w(480, 190), _w(860, 170)),
        },
    ),
    # 3. F-образный дом с двумя выступающими крыльями (15×11 м)
    ProceduralPlan(
        filename="proc_03_f_gallery_15x11.svg",
        footprint="f_gallery",
        title="F-образная галерея 15×11 м",
        ring=(
            (0, 0),
            (1500, 0),
            (1500, 400),
            (650, 400),
            (650, 650),
            (1250, 650),
            (1250, 1100),
            (0, 1100),
        ),
        openings={
            0: (_w(140, 200), _w(520, 160), _w(880, 180), _w(1200, 150)),
            1: (_w(110, 160),),
            2: (_w(160, 180), _w(490, 160)),
            4: (_w(160, 210),),
            5: (_w(140, 150),),
            6: (_w(150, 180), _d(480), _w(710, 170), _w(980, 140)),
            7: (_w(140, 160), _w(480, 190), _w(800, 150)),
        },
    ),
    # 4. Вертушка — асимметричный крест (14×14 м)
    ProceduralPlan(
        filename="proc_04_pinwheel_14x14.svg",
        footprint="pinwheel",
        title="Асимметричная вертушка 14×14 м",
        ring=(
            (300, 0),
            (1050, 0),
            (1050, 400),
            (1400, 400),
            (1400, 1050),
            (950, 1050),
            (950, 1400),
            (350, 1400),
            (350, 950),
            (0, 950),
            (0, 350),
            (300, 350),
        ),
        openings={
            0: (_w(130, 180), _w(440, 160)),
            1: (_w(120, 130),),
            3: (_w(130, 170), _w(400, 140)),
            4: (_w(130, 160),),
            6: (_w(130, 150), _d(360)),
            7: (_w(130, 140),),
            9: (_w(130, 160), _w(390, 120)),
            10: (_w(100, 110),),
        },
    ),
    # 5. Трёхступенчатый каскад / лесенка (16×11 м)
    ProceduralPlan(
        filename="proc_05_cascade_16x11.svg",
        footprint="cascade",
        title="Трёхступенчатый каскад 16×11 м",
        ring=(
            (0, 0),
            (600, 0),
            (600, 250),
            (1100, 250),
            (1100, 500),
            (1600, 500),
            (1600, 1100),
            (0, 1100),
        ),
        openings={
            0: (_w(140, 200),),
            2: (_w(130, 190),),
            4: (_w(140, 180),),
            5: (_w(130, 170), _w(370, 130)),
            6: (_w(140, 180), _w(460, 160), _d(760), _w(1000, 200), _w(1310, 150)),
            7: (_w(140, 160), _w(450, 180), _w(770, 170)),
        },
    ),
    # 6. Двойной эркер по главному фасаду (14×9 м)
    ProceduralPlan(
        filename="proc_06_twin_bay_14x9.svg",
        footprint="twin_bay",
        title="Дом с двумя эркерами 14×9 м",
        ring=(
            (0, 0),
            (1400, 0),
            (1400, 720),
            (1150, 720),
            (1150, 900),
            (850, 900),
            (850, 720),
            (550, 720),
            (550, 900),
            (250, 900),
            (250, 720),
            (0, 720),
        ),
        openings={
            0: (_w(140, 180), _w(520, 220), _w(920, 150), _w(1160, 120)),
            1: (_w(130, 160), _w(420, 160)),
            4: (_w(70, 160),),
            6: (_d(105),),
            8: (_w(70, 160),),
            11: (_w(130, 150), _w(420, 170)),
        },
    ),
    # 7. Асимметричный П-двор (15×12 м)
    ProceduralPlan(
        filename="proc_07_courtyard_c_15x12.svg",
        footprint="courtyard_c",
        title="Асимметричный П-двор 15×12 м",
        ring=(
            (0, 0),
            (500, 0),
            (500, 500),
            (1050, 500),
            (1050, 200),
            (1500, 200),
            (1500, 1200),
            (0, 1200),
        ),
        openings={
            0: (_w(150, 180),),
            1: (_w(140, 160),),
            2: (_w(140, 220),),
            4: (_w(130, 170),),
            5: (_w(140, 180), _w(480, 160), _w(760, 140)),
            6: (_w(140, 160), _w(440, 180), _d(740), _w(980, 190), _w(1250, 130)),
            7: (_w(150, 180), _w(500, 200), _w(860, 160)),
        },
    ),
    # 8. Компактная квадратная башня (8×8 м)
    ProceduralPlan(
        filename="proc_08_tower_8x8.svg",
        footprint="tower_square",
        title="Компактная башня 8×8 м",
        ring=((0, 0), (800, 0), (800, 800), (0, 800)),
        openings={
            0: (_w(130, 170), _w(480, 170)),
            1: (_w(140, 150), _w(480, 180)),
            2: (_w(130, 160), _d(440)),
            3: (_w(150, 190), _w(500, 140)),
        },
    ),
    # 9. Вытянутое ранчо с боковым крылом (18×8 м)
    ProceduralPlan(
        filename="proc_09_ranch_18x8.svg",
        footprint="ranch_wing",
        title="Вытянутое ранчо 18×8 м",
        ring=((0, 0), (1800, 0), (1800, 550), (1250, 550), (1250, 800), (0, 800)),
        openings={
            0: (_w(140, 200), _w(520, 180), _w(880, 220), _w(1260, 160), _w(1520, 150)),
            1: (_w(140, 190),),
            2: (_w(140, 200),),
            4: (_w(130, 180), _w(430, 160), _d(700), _w(930, 190)),
            5: (_w(130, 170), _w(460, 180)),
        },
    ),
    # 10. Г-образный дом с эркером на торце (14×12 м)
    ProceduralPlan(
        filename="proc_10_l_bay_14x12.svg",
        footprint="l_with_bay",
        title="Г-образный дом с эркером 14×12 м",
        ring=(
            (0, 0),
            (800, 0),
            (800, 500),
            (1400, 500),
            (1400, 750),
            (1560, 750),
            (1560, 1050),
            (1400, 1050),
            (1400, 1200),
            (0, 1200),
        ),
        openings={
            0: (_w(140, 180), _w(460, 180)),
            1: (_w(140, 170),),
            2: (_w(140, 220),),
            5: (_w(70, 160),),
            8: (_w(150, 180), _w(490, 160), _d(780), _w(1030, 200)),
            9: (_w(140, 170), _w(480, 200), _w(840, 170)),
        },
    ),
    # 11. Усадьба с двойным центральным ризалитом (15×10 м)
    ProceduralPlan(
        filename="proc_11_double_risalit_15x10.svg",
        footprint="double_risalit",
        title="Усадьба с двойным ризалитом 15×10 м",
        ring=(
            (0, 150),
            (450, 150),
            (450, 0),
            (1050, 0),
            (1050, 150),
            (1500, 150),
            (1500, 850),
            (1050, 850),
            (1050, 1000),
            (450, 1000),
            (450, 850),
            (0, 850),
        ),
        openings={
            0: (_w(120, 160),),
            2: (_w(130, 150), _w(360, 130)),
            4: (_w(130, 160),),
            5: (_w(140, 170), _w(420, 150)),
            6: (_w(130, 150),),
            8: (_w(110, 140), _d(340)),
            10: (_w(130, 160),),
            11: (_w(130, 160), _w(410, 160)),
        },
    ),
    # 12. Квадрат с двумя диагональными патио-вырезами (12×12 м)
    ProceduralPlan(
        filename="proc_12_diag_patio_12x12.svg",
        footprint="diag_patio",
        title="Квадрат с двумя диагональными патио 12×12 м",
        ring=(
            (0, 0),
            (850, 0),
            (850, 350),
            (1200, 350),
            (1200, 1200),
            (350, 1200),
            (350, 850),
            (0, 850),
        ),
        openings={
            0: (_w(130, 190), _w(480, 190)),
            1: (_w(100, 140),),
            2: (_w(100, 140),),
            3: (_w(140, 180), _w(490, 180)),
            4: (_w(140, 180), _d(450), _w(640, 120)),
            5: (_w(100, 140),),
            6: (_w(100, 140),),
            7: (_w(140, 180), _w(490, 170)),
        },
    ),
    # 13. Асимметричный Т-план со смещённым флигелем (15×11 м)
    ProceduralPlan(
        filename="proc_13_t_asym_15x11.svg",
        footprint="t_asymmetric",
        title="Асимметричный Т-дом 15×11 м",
        ring=(
            (0, 0),
            (1500, 0),
            (1500, 550),
            (1150, 550),
            (1150, 1100),
            (550, 1100),
            (550, 550),
            (0, 550),
        ),
        openings={
            0: (_w(150, 200), _w(520, 180), _w(880, 190), _w(1200, 150)),
            1: (_w(140, 200),),
            3: (_w(130, 180),),
            4: (_w(120, 150), _d(350)),
            5: (_w(140, 190),),
            6: (_w(140, 200),),
            7: (_w(140, 180),),
        },
    ),
    # 14. Узкий вытянутый дом-лофт (16×6 м)
    ProceduralPlan(
        filename="proc_14_narrow_loft_16x6.svg",
        footprint="narrow_loft",
        title="Вытянутый дом-лофт 16×6 м",
        ring=((0, 0), (1600, 0), (1600, 600), (0, 600)),
        openings={
            0: (_w(140, 220), _w(520, 200), _w(880, 240), _w(1260, 180)),
            1: (_w(160, 220),),
            2: (_w(140, 180), _w(480, 190), _d(810), _w(1040, 210), _w(1340, 140)),
            3: (_w(180, 200),),
        },
    ),
    # 15. Глубокий П-образный двор (14×13 м)
    ProceduralPlan(
        filename="proc_15_u_deep_14x13.svg",
        footprint="u_deep",
        title="Глубокий П-двор 14×13 м",
        ring=(
            (0, 0),
            (450, 0),
            (450, 650),
            (950, 650),
            (950, 0),
            (1400, 0),
            (1400, 1300),
            (0, 1300),
        ),
        openings={
            0: (_w(130, 170),),
            1: (_w(140, 160), _w(400, 140)),
            2: (_w(140, 200),),
            3: (_w(130, 150), _w(390, 140)),
            4: (_w(130, 170),),
            5: (_w(150, 180), _w(520, 200), _w(900, 180)),
            6: (_w(150, 180), _w(470, 160), _d(740), _w(980, 200)),
            7: (_w(150, 170), _w(520, 210), _w(910, 170)),
        },
    ),
    # 16. Ступенчатый Г-план с двойным уступом (14×11 м)
    ProceduralPlan(
        filename="proc_16_stepped_l_14x11.svg",
        footprint="stepped_l",
        title="Ступенчатый Г-план 14×11 м",
        ring=(
            (0, 0),
            (700, 0),
            (700, 350),
            (1050, 350),
            (1050, 650),
            (1400, 650),
            (1400, 1100),
            (0, 1100),
        ),
        openings={
            0: (_w(130, 180), _w(430, 150)),
            2: (_w(100, 140),),
            4: (_w(100, 140),),
            5: (_w(130, 170),),
            6: (_w(140, 180), _w(460, 160), _d(740), _w(980, 200)),
            7: (_w(140, 170), _w(460, 180), _w(780, 160)),
        },
    ),
    # 17. Павильон с двумя боковыми крыльями (15×9 м)
    ProceduralPlan(
        filename="proc_17_pavilion_15x9.svg",
        footprint="pavilion_wings",
        title="Павильон с боковыми крыльями 15×9 м",
        ring=(
            (300, 0),
            (1200, 0),
            (1200, 250),
            (1500, 250),
            (1500, 650),
            (1200, 650),
            (1200, 900),
            (300, 900),
            (300, 650),
            (0, 650),
            (0, 250),
            (300, 250),
        ),
        openings={
            0: (_w(140, 180), _w(460, 220)),
            3: (_w(120, 160),),
            6: (_w(130, 170), _d(420), _w(640, 150)),
            9: (_w(120, 160),),
        },
    ),
    # 18. Компактный коттедж с угловым крыльцом (9×8 м)
    ProceduralPlan(
        filename="proc_18_corner_porch_9x8.svg",
        footprint="corner_porch",
        title="Коттедж с угловым крыльцом 9×8 м",
        ring=((0, 0), (900, 0), (900, 800), (350, 800), (350, 550), (0, 550)),
        openings={
            0: (_w(130, 180), _w(480, 200)),
            1: (_w(140, 170), _w(480, 170)),
            2: (_w(120, 160), _d(360)),
            4: (_w(100, 150),),
            5: (_w(130, 180),),
        },
    ),
    # 19. Большой крестообразный особняк (16×15 м)
    ProceduralPlan(
        filename="proc_19_grand_cross_16x15.svg",
        footprint="grand_cross",
        title="Большой крестообразный особняк 16×15 м",
        ring=(
            (450, 0),
            (1150, 0),
            (1150, 400),
            (1600, 400),
            (1600, 1050),
            (1150, 1050),
            (1150, 1500),
            (450, 1500),
            (450, 1050),
            (0, 1050),
            (0, 400),
            (450, 400),
        ),
        openings={
            0: (_w(130, 180), _w(410, 160)),
            1: (_w(120, 150),),
            3: (_w(140, 170), _w(400, 150)),
            4: (_w(130, 160),),
            6: (_w(120, 160), _d(390)),
            7: (_w(130, 150),),
            9: (_w(140, 180), _w(410, 140)),
            10: (_w(120, 150),),
        },
    ),
    # 20. Вытянутый зигзаг с террасным вырезом (17×10 м)
    ProceduralPlan(
        filename="proc_20_zigzag_terrace_17x10.svg",
        footprint="zigzag_terrace",
        title="Зигзаг с террасным вырезом 17×10 м",
        ring=(
            (0, 0),
            (1200, 0),
            (1200, 350),
            (1700, 350),
            (1700, 1000),
            (950, 1000),
            (950, 700),
            (500, 700),
            (500, 1000),
            (0, 1000),
        ),
        openings={
            0: (_w(140, 200), _w(520, 180), _w(860, 190)),
            2: (_w(140, 200),),
            3: (_w(140, 180), _w(400, 140)),
            4: (_w(140, 180), _w(450, 170)),
            6: (_d(160),),
            8: (_w(140, 190),),
            9: (_w(150, 180), _w(520, 200)),
        },
    ),
)

PROCEDURAL_BY_NAME: dict[str, ProceduralPlan] = {p.filename: p for p in PROCEDURAL_PLANS}
