"""Ярус 2: интерфейсы локального дискретного вывода без доменных зависимостей."""

from lume.contracts.inference_core import LogitProvider, SampleBatch
from lume.contracts.rng import Rng

from .certificates import (
    Certificates,
    Conflict,
    FeasibilityOracle,
    MassTerm,
    Region,
    certify,
    find_quickxplain_core,
)
from .discrete import (
    DiscreteProblem,
    DPLimits,
    DPResult,
    Edge,
    Layer,
    ancestral_sample,
    run_tree_dp,
)
from .trajectory import (
    Budget,
    Decision,
    LogPotential,
    NoBatch,
    Proposal,
    SearchOutcome,
    SMCOptions,
    StepStats,
    TrajectoryProblem,
    run_trajectory_smc,
    search_trajectories,
)


def sample_discrete_stub(provider: LogitProvider, rng: Rng) -> SampleBatch:
    """Контрактная заглушка алгоритма дискретного семплирования."""
    detail = f"{len(provider.variable_ids)}, {type(rng).__name__}"
    raise NotImplementedError(f"sample_discrete_stub awaiting sampler ({detail})")


__all__ = [
    "Budget",
    "Certificates",
    "Conflict",
    "DPLimits",
    "DPResult",
    "Decision",
    "DiscreteProblem",
    "Edge",
    "FeasibilityOracle",
    "Layer",
    "LogPotential",
    "MassTerm",
    "NoBatch",
    "Proposal",
    "Region",
    "SMCOptions",
    "SearchOutcome",
    "StepStats",
    "TrajectoryProblem",
    "ancestral_sample",
    "certify",
    "find_quickxplain_core",
    "run_trajectory_smc",
    "run_tree_dp",
    "sample_discrete_stub",
    "search_trajectories",
]
