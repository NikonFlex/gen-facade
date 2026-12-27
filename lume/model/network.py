"""Два потока токенов: запросы по графу и видимые ответы либо обучаемая маска."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from math import asinh, log1p, sqrt

import torch
from torch import Tensor, nn

from lume.contracts import OpeningShape, RhythmMode, WallRhythm

from .condition import BoundProvider, ModelCondition, Scores
from .config import Architecture, ModelConfig

# Порядок признаков и параметров входит в версию чекпойнта.
_CONTEXT_WIDTH = 3 + 4 + len(RhythmMode) + 3
_OPTION_WIDTH = 2 + 3 + len(OpeningShape)


def _rhythm(wall: WallRhythm) -> list[float]:
    axes = wall.axes_m
    return [
        *(float(wall.rhythm_mode is mode) for mode in RhythmMode),
        log1p(len(axes)),
        asinh(sum(asinh(x) for x in axes)),
        asinh(sum(asinh(x) ** 2 for x in axes)),
    ]


def _context(condition: ModelCondition) -> list[list[float]]:
    graph = condition.graph
    walls = {w.wall_id: _rhythm(w) for w in graph.wall_rhythms_tact2}
    features = []
    for group in condition.groups:
        for index, name in enumerate(group):
            row = [
                *(float(name in part) for part in condition.groups),
                (index + 0.5) / len(group),
                log1p(condition.domains[name]),
                log1p(graph.active_room_count),
                log1p(graph.max_separator_width),
            ]
            if name in walls:
                row.extend(walls[name])
            features.append(row + [0.0] * (_CONTEXT_WIDTH - len(row)))
    return features


def _options(condition: ModelCondition, name: str) -> list[list[float]]:
    if name in condition.candidates:
        return [
            [
                0.0,
                0.0,
                log1p(c.width_m),
                log1p(c.height_m),
                float(c.is_mandatory),
                *(float(c.shape is shape) for shape in OpeningShape),
            ]
            for c in condition.candidates[name]
        ]
    count = condition.domains[name]
    return [[(i + 1) / count, log1p(i + 1)] + [0.0] * (_OPTION_WIDTH - 2) for i in range(count)]


def _block(config: ModelConfig) -> nn.TransformerEncoderLayer:
    return nn.TransformerEncoderLayer(
        d_model=config.width,
        nhead=config.heads,
        dim_feedforward=4 * config.width,
        dropout=0.0,
        activation=nn.functional.gelu,
        batch_first=True,
        norm_first=True,
        bias=False,
        device="meta",
        dtype=torch.float32,
    )


class WallTransformer(nn.Module):
    """Каркас на meta исключает инициализацию от глобального CPU-генератора."""

    def __init__(self, config: ModelConfig):
        super().__init__()
        self.config = config
        width = config.width
        self.mask = nn.Parameter(torch.empty(1, width, device="meta", dtype=torch.float32))
        self.context = nn.Linear(
            _CONTEXT_WIDTH, width, bias=False, device="meta", dtype=torch.float32
        )
        self.options = nn.Sequential(
            nn.Linear(_OPTION_WIDTH, width, bias=False, device="meta", dtype=torch.float32),
            nn.GELU(),
            nn.Linear(width, width, bias=False, device="meta", dtype=torch.float32),
        )
        self.layers = nn.ModuleList(_block(config) for _ in range(config.depth))
        self.norm = nn.LayerNorm(width, bias=False, device="meta", dtype=torch.float32)

    def bind(self, condition: ModelCondition) -> NeuralProvider:
        return NeuralProvider(condition, self)

    def _attention_mask(self, condition: ModelCondition) -> Tensor | None:
        if self.config.architecture is Architecture.MASKGIT:
            return None
        # Запрос t предшествует всем ответам t. Через промежуточный слой
        # также невозможно увидеть ответы текущего или будущего такта.
        levels = [2 * t for t, group in enumerate(condition.groups) for _ in group]
        order = self.mask.new_tensor(levels + [v + 1 for v in levels])
        return order[None, :] > order[:, None]

    def forward(
        self, condition: ModelCondition, assignments: Mapping[str, int]
    ) -> dict[str, Tensor]:
        """Дифференцируемые логиты всех доменов, в том числе уже открытых."""
        condition.validate(assignments)
        names = condition.variable_ids
        features = [row for name in names for row in _options(condition, name)]
        keys = self.options(self.mask.new_tensor(features))
        pools = keys.split(tuple(condition.domains.values()))
        means = torch.stack([pool.mean(0) for pool in pools])
        # Известная геометрия всех стен доступна и до первого ответа AR.
        queries = self.context(self.mask.new_tensor(_context(condition))) + means
        queries = queries + queries.mean(0)
        visible = torch.stack(
            [
                pool[assignments[name]] if name in assignments else self.mask[0]
                for name, pool in zip(names, pools, strict=True)
            ]
        )
        tokens = torch.cat((queries, queries + visible))
        mask = self._attention_mask(condition)
        for layer in self.layers:
            tokens = layer(tokens, src_mask=mask)
        decoded = self.norm(tokens[: len(names)]) / sqrt(self.config.width)
        return {name: pool @ query for name, pool, query in zip(names, pools, decoded, strict=True)}


@dataclass(slots=True)
class NeuralProvider(BoundProvider):
    model: WallTransformer

    @torch.no_grad()
    def score_step(self, _assignments: Mapping[str, int]) -> Scores:
        rows = self.model(self.condition, _assignments)
        if not torch.isfinite(torch.cat(tuple(rows.values()))).all():
            raise FloatingPointError("Неконечные логиты модели")
        return {name: tuple(row.tolist()) for name, row in rows.items()}
