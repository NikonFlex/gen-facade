"""Ярус 2: разбор и нормализация входных планов зданий."""

from lume.contracts import PlanIR
from lume.ingest.api import ingest_plan, ingest_plan_input
from lume.ingest.models import InputRefusal, PlanInput, PlanOptions, RoomTopology
from lume.ingest.normalize import extract_room_graph
from lume.ingest.site import ingest_site


def ingest_plan_stub(raw_payload: bytes) -> PlanIR:
    """Контрактная заглушка декодирования плана здания."""
    raise NotImplementedError(f"ingest_plan_stub awaiting Wave 1 ({len(raw_payload)}B)")


__all__ = [
    "ingest_plan_stub",
    "ingest_plan",
    "ingest_plan_input",
    "ingest_site",
    "extract_room_graph",
    "InputRefusal",
    "PlanInput",
    "PlanOptions",
    "RoomTopology",
]
