"""Обратные сообщения по разделителям и прямая условная выборка."""

from array import array
from dataclasses import dataclass
from math import fsum, inf

from lume.contracts.rng import Rng

from .weights import check_log, draw_indices, log_sum, shifted


@dataclass(frozen=True, slots=True)
class Edge:
    action: int
    target: int
    log_mass: float


@dataclass(frozen=True, slots=True)
class Layer:
    """Индекс строки кодирует всё состояние, от которого зависит остаток задачи."""

    name: str
    rows: tuple[tuple[Edge, ...], ...]


@dataclass(frozen=True, slots=True)
class DPLimits:
    """Максимум состояний одного среза и байтов числовых данных всей таблицы."""

    max_width: int
    max_bytes: int


@dataclass(frozen=True, slots=True)
class DiscreteProblem:
    layers: tuple[Layer, ...]
    initial: int
    terminals: tuple[bool, ...]
    limits: DPLimits


@dataclass(frozen=True, slots=True)
class DPResult:
    problem: DiscreteProblem
    backward: tuple[memoryview, ...]

    @property
    def log_z(self) -> float:
        return self.backward[0][self.problem.initial]


def _preflight(problem: DiscreteProblem) -> None:
    limits = problem.limits
    size = len(problem.terminals)
    cells = size
    widest = size
    for layer in reversed(problem.layers):
        size = len(layer.rows)
        widest = max(widest, size)
        cells += size
    if widest > limits.max_width or cells * array("d").itemsize > limits.max_bytes:
        raise MemoryError("Превышен лимит ширины или памяти таблицы")
    if not 0 <= problem.initial < size:
        raise ValueError("Начальное состояние отсутствует")
    if len({layer.name for layer in problem.layers}) != len(problem.layers):
        raise ValueError("Повтор переменной")


def _scores(row: tuple[Edge, ...], tail: memoryview) -> tuple[float, ...]:
    return tuple(fsum((edge.log_mass, tail[edge.target])) for edge in row)


def _message(row: tuple[Edge, ...], tail: memoryview) -> float:
    actions = set()
    for edge in row:
        if edge.action in actions or not 0 <= edge.target < len(tail):
            raise ValueError("Нарушена однозначность или область перехода")
        actions.add(edge.action)
        check_log(edge.log_mass)
    return log_sum(_scores(row, tail))


def run_tree_dp(problem: DiscreteProblem) -> DPResult:
    """Одна строка на класс эквивалентных префиксов, включая недостижимые."""
    _preflight(problem)
    terminal = array("d", [0.0]) * len(problem.terminals)
    for index, valid in enumerate(problem.terminals):
        terminal[index] = 0.0 if valid else -inf
    tables = [memoryview(terminal).toreadonly()]
    for layer in reversed(problem.layers):
        table = array("d", [0.0]) * len(layer.rows)
        for state, row in enumerate(layer.rows):
            table[state] = _message(row, tables[-1])
        tables.append(memoryview(table).toreadonly())
    return DPResult(problem, tuple(reversed(tables)))


def ancestral_sample(result: DPResult, rng: Rng) -> dict[str, int]:
    if result.log_z == -inf:
        raise ValueError("При нулевой массе условное распределение не определено")
    state = result.problem.initial
    sample = {}
    for i, layer in enumerate(result.problem.layers):
        row = layer.rows[state]
        _, weights = shifted(_scores(row, result.backward[i + 1]))
        (index,) = draw_indices(weights, 1, rng)
        edge = row[index]
        sample[layer.name] = edge.action
        state = edge.target
    return sample
