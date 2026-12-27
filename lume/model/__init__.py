"""Ярус 3: представление и загрузка фасадной модели раскладки."""

from lume.contracts import ConstraintGraph, LogitProvider

from .checkpoint import CheckpointError, CheckpointReason, load_checkpoint, save_checkpoint
from .condition import AnalyticPrior, ModelCondition, build_condition
from .config import Architecture, ModelConfig, build_model


def build_logit_provider_stub(graph: ConstraintGraph) -> LogitProvider:
    """Контрактная заглушка построения поставщика логитов."""
    raise NotImplementedError(f"build_logit_provider_stub awaiting model ({graph.graph_id})")


__all__ = [
    "AnalyticPrior",
    "Architecture",
    "CheckpointError",
    "CheckpointReason",
    "ModelCondition",
    "ModelConfig",
    "build_condition",
    "build_logit_provider_stub",
    "build_model",
    "load_checkpoint",
    "save_checkpoint",
]
