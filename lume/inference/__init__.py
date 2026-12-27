"""Ярус 2: интерфейсы локального дискретного вывода без доменных зависимостей."""

from lume.contracts.inference_core import LogitProvider, SampleBatch
from lume.contracts.rng import Rng


def sample_discrete_stub(provider: LogitProvider, rng: Rng) -> SampleBatch:
    """Контрактная заглушка алгоритма дискретного семплирования."""
    detail = f"{len(provider.variable_ids)}, {type(rng).__name__}"
    raise NotImplementedError(f"sample_discrete_stub awaiting sampler ({detail})")


__all__ = ["sample_discrete_stub"]
