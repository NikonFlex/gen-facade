"""Ярус 3: представление и загрузка фасадной модели раскладки."""

from lume.contracts import ConstraintGraph, LogitProvider


def build_logit_provider_stub(graph: ConstraintGraph) -> LogitProvider:
    """Контрактная заглушка построения поставщика логитов."""
    raise NotImplementedError(f"build_logit_provider_stub awaiting model ({graph.graph_id})")


__all__ = ["build_logit_provider_stub"]
