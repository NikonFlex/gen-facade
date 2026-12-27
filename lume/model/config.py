"""Профили двух трансформеров с общим пространством действий."""

from __future__ import annotations

from enum import StrEnum
from typing import TYPE_CHECKING, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from lume.contracts import Rng

if TYPE_CHECKING:
    from .network import WallTransformer


class Architecture(StrEnum):
    MASKGIT = "maskgit"
    AR = "ar"


class ModelConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    architecture: Architecture
    width: int = Field(ge=2, le=4096)
    heads: int = Field(ge=1)
    depth: int = Field(ge=1, le=64)

    @model_validator(mode="after")
    def _head_width(self) -> Self:
        if self.width % self.heads:
            raise ValueError("Ширина должна делиться на число голов")
        return self

    @classmethod
    def compact(cls, architecture: Architecture) -> Self:
        return cls(architecture=architecture, width=32, heads=4, depth=2)

    @classmethod
    def production(cls, architecture: Architecture) -> Self:
        return cls(architecture=architecture, width=256, heads=8, depth=8)


def build_model(config: ModelConfig, rng: Rng) -> WallTransformer:
    """Новая сеть для обучения. Для инференса с заданными весами используйте load_checkpoint."""
    import torch

    from .network import WallTransformer

    generator = torch.Generator(device="cpu").manual_seed(int(rng.random() * 2**53))
    net = WallTransformer(config).to_empty(device="cpu")
    for parameter in net.parameters():
        if parameter.ndim == 1:
            torch.nn.init.ones_(parameter)
        else:
            torch.nn.init.xavier_uniform_(parameter, generator=generator)
    return net
