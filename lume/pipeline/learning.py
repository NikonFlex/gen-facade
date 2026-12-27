"""Общий M-шаг для учителя и проверенных ансамблей."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from lume import contracts, model

from .corpus import House, Houses
from .jobs import TrainingOptions

if TYPE_CHECKING:
    from torch import Tensor

    from lume.model.network import WallTransformer


@dataclass(frozen=True, slots=True)
class Example:
    condition: model.ModelCondition
    visible: dict[str, int]
    hidden: dict[str, int]
    weight: float


type Batch = tuple[Example, ...]


def _prefixes(house: House, rng: contracts.Rng | None) -> list[Example]:
    condition = house.condition
    prefix: dict[str, int] = {}
    tasks = []
    for group in condition.groups:
        answers = {k: house.target[k] for k in group}
        targets = {k: v for k, v in answers.items() if condition.domains[k] > 1}
        if targets:
            tasks.append(Example(condition, prefix, targets, 1.0))
        prefix = prefix | answers
    if rng is not None:
        # Дополнительная маска внутри такта для диалогового восстановления.
        # Она фиксируется до оптимизации, чтобы шкала loss не менялась между шагами.
        subset = tuple(targets)
        start = int(rng.random() * len(subset))
        masked = {k: targets[k] for k in subset[start::2]}
        visible = {k: v for k, v in prefix.items() if k not in masked}
        tasks.append(Example(condition, visible, masked, 1.0))
    else:
        # Каузальный вариант с пропуском ритмов: доступны только горизонты.
        # Такой префикс учит сеть работать с неизвестными ответами прошлого такта.
        wings = {key: prefix[key] for key in condition.groups[0]}
        tasks.append(Example(condition, wings, targets, 1.0))
    return tasks


def examples(houses: Houses, rng: contracts.Rng | None, weight: float = 1.0) -> Batch:
    batch = []
    for house in houses:
        tasks = _prefixes(house, rng)
        for task in tasks:
            share = weight / (len(houses) * len(tasks))
            batch.append(Example(task.condition, task.visible, task.hidden, share))
    return tuple(batch)


def _loss(net: WallTransformer, batch: Batch) -> Tensor:
    import torch

    # У нескольких вариантов одного дома часто совпадает весь видимый префикс.
    # Общий тензор сохраняет сумму градиентов всех целевых продолжений.
    outputs = {}
    values = []
    for item in batch:
        key = (item.condition.graph.graph_id, tuple(item.visible.items()))
        if key not in outputs:
            outputs[key] = net.forward(item.condition, item.visible)
        logits = outputs[key]
        nll = [-logits[k].log_softmax(0)[i] for k, i in item.hidden.items()]
        values.append(torch.stack(nll).mean() * item.weight)
    loss = torch.stack(values).sum()
    if not loss.isfinite().item():
        raise FloatingPointError("Неконечная ошибка обучения")
    return loss


@dataclass(frozen=True, slots=True)
class History:
    losses: tuple[float, ...]
    validation: tuple[float, ...]


def optimize(
    net: WallTransformer, batch: Batch, validation: Batch, options: TrainingOptions
) -> History:
    """Full-batch SGD. В метрики входят начальная точка и каждый принятый шаг."""
    import torch

    values, checks = [], []
    for step in range(options.steps + 1):
        net.train()
        net.zero_grad(set_to_none=True)
        loss = _loss(net, batch)
        values.append(loss.item())
        if validation:
            with torch.no_grad():
                checks.append(_loss(net.eval(), validation).item())
        if step < options.steps:
            _update(net, loss, options.learning_rate)
    net.eval()
    return History(tuple(values), tuple(checks))


def _update(net: WallTransformer, loss: Tensor, rate: float) -> None:
    import torch

    loss.backward()
    with torch.no_grad():
        for parameter in net.parameters():
            if parameter.grad is not None:
                parameter.add_(parameter.grad, alpha=-rate)
