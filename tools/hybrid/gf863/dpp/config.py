"""Frozen configuration constants for gf#863 Block 3 DPP-Guided MaskGIT."""

from dataclasses import dataclass
from enum import StrEnum

BUDGETS: tuple[int, ...] = (3, 4, 8)
MASKGIT_THRESHOLDS: tuple[float, ...] = (0.80, 0.0, 0.80, 0.0, 0.93, 0.84, 0.68, 0.0)
DECAY_SCHEDULE: tuple[float, ...] = (1.00, 0.80, 1.00, 0.60, 0.35, 0.15, 0.00, 0.00)
TEMP_STANDARD = 0.80
TEMP_HIGH = 1.15
SEED_BASE = 862000
BOOTSTRAP_SEED = 863
BOOTSTRAP_DRAWS = 10000
FULL_POOL_SIZE = 8


class SamplingArm(StrEnum):
    """Experimental arms compared at each equal budget N."""

    INDEPENDENT = "independent"
    HIGH_TEMP = "high_temp"
    DPP = "dpp"


ARM_ORDER: tuple[SamplingArm, ...] = (
    SamplingArm.INDEPENDENT,
    SamplingArm.HIGH_TEMP,
    SamplingArm.DPP,
)


@dataclass(frozen=True)
class DppConfig:
    """Numerical hyperparameters frozen before opening ResPlan/val."""

    lambda_dpp: float = 0.5
    sigma: float = 0.25
    jitter: float = 1.0e-3
    max_delta: float = 2.0
    decay: tuple[float, ...] = DECAY_SCHEDULE


DEFAULT_CONFIG = DppConfig()


def arm_temperature(arm: SamplingArm) -> float:
    """Return sampling temperature for the given arm."""
    if arm is SamplingArm.HIGH_TEMP:
        return TEMP_HIGH
    return TEMP_STANDARD


def arm_lambda(arm: SamplingArm, cfg: DppConfig) -> float:
    """Return base DPP guidance coefficient for the given arm."""
    if arm is SamplingArm.DPP:
        return cfg.lambda_dpp
    return 0.0
