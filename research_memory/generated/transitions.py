"""Сгенерировано research_memory.codegen из contract.json — руками не править."""

from __future__ import annotations

from dataclasses import dataclass

from research_memory.generated.enums import ActorRole, RunState


@dataclass(frozen=True)
class TransitionEdge:
    from_state: RunState
    to_state: RunState
    event: str
    owner: ActorRole

INITIAL_RUN_STATE = RunState('running')
TERMINAL_RUN_STATES = frozenset({
    RunState('completed'),
    RunState('failed'),
    RunState('aborted'),
})

RUN_TRANSITIONS: tuple[TransitionEdge, ...] = (
    TransitionEdge(
        from_state=RunState('running'),
        to_state=RunState('completed'),
        event='record_result',
        owner=ActorRole('executor'),
    ),
    TransitionEdge(
        from_state=RunState('running'),
        to_state=RunState('failed'),
        event='execution_error',
        owner=ActorRole('executor'),
    ),
    TransitionEdge(
        from_state=RunState('running'),
        to_state=RunState('aborted'),
        event='abort_with_reason',
        owner=ActorRole('executor'),
    ),
)

REQUIRED_RESULT_FIELDS: tuple[str, ...] = ('executor',
 'measurements',
 'conclusion',
 'limitations',
 'dead_ends',
 'next_question')
PROTOCOL_FIELDS: tuple[str, ...] = ('question',
 'method',
 'code_revision',
 'dataset_split',
 'weights',
 'settings',
 'metrics',
 'budget',
 'seed')
