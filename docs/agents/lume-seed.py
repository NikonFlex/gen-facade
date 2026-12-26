"""Эталонная затравка кристалла LUME-2. Повтори устройство, а не имена.

Минимальный образец сущности с жизненным циклом: замороженная модель Pydantic v2,
перечисления StrEnum, таблица переходов TRANSITIONS, единственная атомарная функция
перехода advance(), типизированный отказ RefusalCode и протокол источника случайности Rng.
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict


class ItemState(StrEnum):
    """Закрытый набор состояний жизненного цикла сущности."""

    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


class ItemEvent(StrEnum):
    """События, переводящие сущность между состояниями."""

    START = "start"
    COMPLETE = "complete"
    FAIL = "fail"


class RefusalCode(StrEnum):
    """Типизированные коды отказа вместо свободного текста."""

    TIMEOUT = "timeout"
    INVALID = "invalid"


TRANSITIONS: Mapping[tuple[ItemState, ItemEvent], ItemState] = {
    (ItemState.QUEUED, ItemEvent.START): ItemState.RUNNING,
    (ItemState.RUNNING, ItemEvent.COMPLETE): ItemState.DONE,
    (ItemState.RUNNING, ItemEvent.FAIL): ItemState.FAILED,
}
REFUSAL_STATES: frozenset[ItemState] = frozenset({ItemState.FAILED})


@runtime_checkable
class Rng(Protocol):
    """Инъецируемый генератор псевдослучайных чисел без глобального состояния."""

    def random(self) -> float: ...


class WorkItem(BaseModel):
    """Неизменяемое состояние сущности с запретом лишних полей."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    item_id: str = "seed-1"
    state: ItemState
    refusal: RefusalCode | None = None


def advance(
    item: WorkItem,
    event: ItemEvent,
    *,
    refusal: RefusalCode | None = None,
) -> WorkItem:
    """Единственная функция перехода по таблице TRANSITIONS с проверкой RefusalCode."""
    key = (item.state, event)
    if key not in TRANSITIONS:
        raise ValueError(f"недопустимый переход: {item.state} + {event}")
    next_state = TRANSITIONS[key]
    expects_refusal = next_state in REFUSAL_STATES
    if expects_refusal and refusal is None:
        raise ValueError(f"переход в {next_state} требует код отказа RefusalCode")
    if not expects_refusal and refusal is not None:
        raise ValueError(f"переход в {next_state} не принимает код отказа {refusal}")
    return item.model_copy(update={"state": next_state, "refusal": refusal})
