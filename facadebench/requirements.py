"""Only externally supplied task constraints may turn omissions into errors."""

from functools import partial

from .core import Check, Context, Issue, Outcome, Status

NA = Outcome(Status.NOT_APPLICABLE)


def _verdict(errors, unknown, value=None):
    status = Status.FAIL if errors else Status.UNKNOWN if unknown else Status.PASS
    return Outcome(status, value, tuple(errors + unknown))


def _presence(ctx, kind, minimum, forbidden=False):
    items = [(w.id, e.id) for w in ctx.house.walls for e in w.elements or [] if e.type == kind]
    if forbidden and items:
        issues = tuple(Issue(f"Запрещён {kind}", w, (e,)) for w, e in items)
        return Outcome(Status.FAIL, len(items), issues)
    if not all(w.observes(kind) for w in ctx.house.walls) and (forbidden or len(items) < minimum):
        return Outcome(Status.UNKNOWN, issues=(Issue(f"Нет полной разметки {kind}"),))
    if len(items) < minimum:
        return Outcome(Status.FAIL, len(items), (Issue(f"Нужно хотя бы {minimum} {kind}"),))
    return Outcome(Status.PASS, len(items))


def _minimum(ctx, kind):
    minimum = getattr(ctx.task, f"min_{kind}s")
    return _presence(ctx, kind, minimum) if minimum else NA


def _elements(ctx):
    if not (ctx.task.required or ctx.task.forbidden):
        return NA
    errors, unknown = [], []
    for kind in ctx.task.required + ctx.task.forbidden:
        outcome = _presence(
            ctx, kind, 0 if kind in ctx.task.forbidden else 1, kind in ctx.task.forbidden
        )
        (errors if outcome.status == Status.FAIL else unknown).extend(outcome.issues)
    return _verdict(errors, unknown)


def _field(ctx, field):
    wanted = getattr(ctx.task, field)
    if wanted is None:
        return NA
    value = getattr(ctx.house, field)
    if value is None:
        return Outcome(Status.UNKNOWN, issues=(Issue(f"Нет данных о {field}"),))
    if field == "plinth":
        value = value > 0
    if value != wanted:
        return Outcome(Status.FAIL, str(value), (Issue(f"По заданию требуется {wanted}"),))
    return Outcome(Status.PASS, str(value))


def _sides(ctx):
    if not ctx.task.sides:
        return NA
    actual = {w.id for w in ctx.house.walls}
    missing = set(ctx.task.sides) - actual
    extra = actual - set(ctx.task.sides)
    return _verdict(
        [Issue("Нет стороны", w) for w in sorted(missing)]
        + [Issue("Лишняя сторона", w) for w in sorted(extra)],
        [],
        len(actual),
    )


def _materials(ctx):
    if not ctx.task.materials:
        return NA
    found = {z.material for w in ctx.house.walls for z in w.zones or []}
    missing = sorted(set(ctx.task.materials) - found)
    issues = [Issue(f"Нет отделки стен {m}") for m in missing]
    if issues and any(w.zones is None for w in ctx.house.walls):
        return _verdict([], issues)
    return _verdict(issues, [])


def _assign(edges):
    """Maximum bipartite matching. Each reported opening can satisfy only one request."""
    used = {}

    def place(i, seen):
        for key in edges[i]:
            if key in seen:
                continue
            seen.add(key)
            if key not in used or place(used[key], seen):
                used[key] = i
                return True
        return False

    return [i for i in range(len(edges)) if not place(i, set())]


def _options(wall, mark, possible):
    if wall is None:
        return []
    kinds = {"door", "garage_door"} if mark.type == "door_or_garage" else {mark.type}
    if possible and not all(wall.observes(k) for k in kinds):
        return [object()]
    return [
        (wall.id, e.id)
        for e in wall.elements or []
        if e.type in kinds
        and (e.floor == mark.floor or (possible and e.floor is None))
        and abs(e.x - mark.x) <= 0.01 + 1e-10
        and abs(e.width - mark.width) <= 0.01 + 1e-10
    ]


def _openings(ctx: Context):
    marks = ctx.task.openings
    if not marks:
        return NA
    if ctx.task.unit != ctx.house.unit:
        return Outcome(Status.UNKNOWN, issues=(Issue("Единицы задания и ответа различаются"),))
    walls = {w.id: w for w in ctx.house.walls}
    for possible in (False, True):
        missing = _assign([_options(walls.get(m.wall), m, possible) for m in marks])
        if not missing:
            if possible:
                return Outcome(Status.UNKNOWN, issues=(Issue("Не указаны проёмы или этаж"),))
            return Outcome(Status.PASS, len(marks))
    issues = tuple(
        Issue(f"Не найден отдельный {marks[i].type} при x={marks[i].x}", marks[i].wall)
        for i in missing
    )
    return Outcome(Status.FAIL, len(marks) - len(missing), issues)


CHECKS = (
    Check(
        "min_windows",
        "completeness",
        "Окна по заданию",
        "шт.",
        partial(_minimum, kind="window"),
        True,
    ),
    Check(
        "min_doors", "completeness", "Двери по заданию", "шт.", partial(_minimum, kind="door"), True
    ),
    Check("task_sides", "completeness", "Состав стен", "шт.", _sides, True),
    Check("task_openings", "requirements", "Совпавшие плановые проёмы", "шт.", _openings, True),
    Check(
        "task_elements", "requirements", "Обязательные и запрещённые элементы", "", _elements, True
    ),
    Check("task_materials", "requirements", "Заданные материалы стен", "", _materials, True),
    *(
        Check(f"task_{field}", "requirements", title, "", partial(_field, field=field), True)
        for field, title in [
            ("roof", "Тип крыши"),
            ("floors", "Этажность"),
            ("terrace", "Терраса"),
            ("plinth", "Цоколь"),
            ("decor", "Декор стен"),
        ]
    ),
)
