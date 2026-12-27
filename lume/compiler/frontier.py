"""ДП по живой границе. Мера сертификата равномерна на исходных доменах."""

from collections.abc import Mapping
from dataclasses import dataclass
from math import inf, log

from lume import inference
from lume.compiler.factors import CompileLimits, Factors

type PathValues = Mapping[str, int]
type State = tuple[tuple[int, ...], frozenset[str]]
type Scores = tuple[float, ...]

# Предложение обязано покрывать весь носитель модели, включая тупиковые префиксы.
MAX_GUIDANCE_LOG = 20.0


@dataclass(frozen=True, slots=True)
class _Step:
    factors: Factors
    name: str
    before: tuple[str, ...]
    after: tuple[str, ...]

    def transition(self, path: dict[str, int], waiting: frozenset[str]) -> frozenset[str] | None:
        graph, key = self.factors, self.name
        if key in graph.horizons and len(graph.horizons[key]) > 1:
            return waiting.union((key,))
        if key not in graph.slots:
            return waiting
        slot, choice = graph.slots[key], path[key]
        if not slot.allowed[choice]:
            return None
        for edge in graph.pairs[key]:
            other = graph.slots[edge.earlier].pool[path[edge.earlier]]
            if not edge.accepts(other, slot.pool[choice], path[slot.frame.wall_id]):
                return None
        wing = slot.frame.wing_id
        minimum = graph.horizons[wing][path[wing]]
        if slot.fixed is None:
            rise = slot.rise(choice)
            if rise < minimum:
                return None
            if rise == minimum:
                waiting = waiting.difference((wing,))
        return None if wing in waiting and wing not in self.after else waiting

    def edges(self, state: State, targets: dict[State, int]) -> tuple[inference.Edge, ...]:
        values, waiting = state
        path = dict(zip(self.before, values, strict=True))
        count = self.factors.domains[self.name]
        result = []
        for j in range(count):
            path[self.name] = j
            needed = self.transition(path, waiting)
            if needed is not None:
                key = (tuple(path[k] for k in self.after), needed)
                target = targets.setdefault(key, len(targets))
                result.append(inference.Edge(j, target, -log(count)))
        return tuple(result)


def build_dp(graph: Factors, limits: CompileLimits) -> inference.DPResult:
    max_states = graph.preflight(limits)
    layers = []
    states: dict[State, int] = {((), frozenset()): 0}
    cuts = (*graph.boundaries, ())
    for i, name in enumerate(graph.domains):
        step = _Step(graph, name, cuts[i], cuts[i + 1])
        targets: dict[State, int] = {}
        rows = tuple(step.edges(state, targets) for state in states)
        layers.append(inference.Layer(name, rows))
        states = targets
    bounds = inference.DPLimits(max_states, limits.max_bytes)
    problem = inference.DiscreteProblem(tuple(layers), 0, (True,) * len(states), bounds)
    return inference.run_tree_dp(problem)


@dataclass(frozen=True, slots=True)
class Guidance:
    table: inference.DPResult
    domains: dict[str, int]
    physical: bool

    def _follow(self, prefix: PathValues) -> int | None:
        state = 0
        for layer in self.table.problem.layers[: len(prefix)]:
            choice = prefix[layer.name]
            for edge in layer.rows[state]:
                if type(choice) is int and choice == edge.action:
                    state = edge.target
                    break
            else:
                return None
        return state

    def log_potential(self, step: int, path: PathValues) -> float:
        if step < 3:
            return 0.0
        valid = (
            self.physical and self.domains.keys() == path.keys() and self._follow(path) is not None
        )
        return 0.0 if valid else -inf

    def proposal(self, name: str, prefix: PathValues, logits: Scores) -> Scores:
        order = tuple(self.domains)
        if (
            self.domains[name] != len(logits)
            or len(prefix) >= len(order)
            or order[len(prefix)] != name
            or set(order[: len(prefix)]) != prefix.keys()
        ):
            raise ValueError(f"Неверный размер домена или порядок выбора {name}")
        state = self._follow(prefix)
        i = len(prefix)
        if state is None or self.table.backward[i][state] == -inf:
            return logits
        row = self.table.problem.layers[i].rows[state]
        tail = self.table.backward[i + 1]
        logs = [-inf] * len(logits)
        for edge in row:
            logs[edge.action] = tail[edge.target]
        peak = max(logs)
        return tuple(
            s + max(-MAX_GUIDANCE_LOG, z - peak) for s, z in zip(logits, logs, strict=True)
        )
