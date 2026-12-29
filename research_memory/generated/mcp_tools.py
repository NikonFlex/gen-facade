"""Сгенерировано research_memory.codegen из contract.json — руками не править."""

# ruff: noqa: E501

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from research_memory.generated.payload_models import ProtocolPayload, ResultPayload

MCP_TOOLS = [{'description': 'Поиск прошлых исследований по словам, смыслу и связям.',
  'inputSchema': {'properties': {'limit': {'default': 5, 'type': 'integer'},
                                 'mode': {'default': 'hybrid',
                                          'enum': ['hybrid',
                                                   'lexical',
                                                   'history'],
                                          'type': 'string'},
                                 'query': {'type': 'string'}},
                  'required': ['query'],
                  'type': 'object'},
  'name': 'research_memory_search'},
 {'description': 'Получить общую сводку перед планированием или возобновлением '
                 'задачи.',
  'inputSchema': {'properties': {'limit': {'default': 5, 'type': 'integer'},
                                 'query': {'type': 'string'}},
                  'required': ['query'],
                  'type': 'object'},
  'name': 'research_memory_context'},
 {'description': 'Атомарно зарегистрировать протокол попытки исследования '
                 'после поиска.',
  'inputSchema': {'properties': {'executor': {'type': 'string'},
                                 'protocol': {'properties': {'budget': {'type': 'object'},
                                                             'code_revision': {'type': 'string'},
                                                             'dataset_split': {'type': 'string'},
                                                             'diff_description': {'type': 'string'},
                                                             'method': {'type': 'string'},
                                                             'metrics': {'items': {'type': 'string'},
                                                                         'type': 'array'},
                                                             'question': {'type': 'string'},
                                                             'reason': {'type': 'string'},
                                                             'reproduces_run_id': {'type': 'string'},
                                                             'retry_of_run_id': {'type': 'string'},
                                                             'seed': {'type': 'integer'},
                                                             'settings': {'type': 'object'},
                                                             'weights': {'type': 'string'}},
                                              'required': ['question',
                                                           'method',
                                                           'code_revision',
                                                           'dataset_split',
                                                           'weights',
                                                           'settings',
                                                           'metrics',
                                                           'budget',
                                                           'seed'],
                                              'type': 'object'},
                                 'worktree': {'type': 'string'}},
                  'required': ['protocol', 'executor', 'worktree'],
                  'type': 'object'},
  'name': 'research_memory_register_run'},
 {'description': 'Сохранить итог попытки исследования идемпотентно одной '
                 'операцией.',
  'inputSchema': {'properties': {'result': {'properties': {'conclusion': {'type': 'string'},
                                                           'dead_ends': {'items': {'type': 'string'},
                                                                         'type': 'array'},
                                                           'executor': {'type': 'string'},
                                                           'limitations': {'items': {'type': 'string'},
                                                                           'type': 'array'},
                                                           'measurements': {'type': 'object'},
                                                           'next_question': {'type': 'string'}},
                                            'required': ['executor',
                                                         'measurements',
                                                         'conclusion',
                                                         'limitations',
                                                         'dead_ends',
                                                         'next_question'],
                                            'type': 'object'},
                                 'run_id': {'type': 'string'}},
                  'required': ['run_id', 'result'],
                  'type': 'object'},
  'name': 'research_memory_finish_run'},
 {'description': 'Получить карту пробелов по темам, видам доказательств и '
                 'приоритетам.',
  'inputSchema': {'properties': {}, 'type': 'object'},
  'name': 'research_memory_gaps'},
 {'description': 'Выполнить и сохранить предварительную проверку до опыта или '
                 'обзора.',
  'inputSchema': {'properties': {'executor': {'default': 'mcp-agent',
                                              'type': 'string'},
                                 'limit': {'default': 5, 'type': 'integer'},
                                 'protocol': {'properties': {'budget': {'type': 'object'},
                                                             'code_revision': {'type': 'string'},
                                                             'dataset_split': {'type': 'string'},
                                                             'diff_description': {'type': 'string'},
                                                             'method': {'type': 'string'},
                                                             'metrics': {'items': {'type': 'string'},
                                                                         'type': 'array'},
                                                             'question': {'type': 'string'},
                                                             'reason': {'type': 'string'},
                                                             'reproduces_run_id': {'type': 'string'},
                                                             'retry_of_run_id': {'type': 'string'},
                                                             'seed': {'type': 'integer'},
                                                             'settings': {'type': 'object'},
                                                             'weights': {'type': 'string'}},
                                              'required': ['question',
                                                           'method',
                                                           'code_revision',
                                                           'dataset_split',
                                                           'weights',
                                                           'settings',
                                                           'metrics',
                                                           'budget',
                                                           'seed'],
                                              'type': 'object'},
                                 'query': {'type': 'string'},
                                 'worktree': {'default': '', 'type': 'string'}},
                  'required': ['query'],
                  'type': 'object'},
  'name': 'research_memory_precheck'},
 {'description': 'Сохранить результат обзора литературы без кода как '
                 'кандидата.',
  'inputSchema': {'properties': {'applicability': {'default': 'unspecified',
                                                   'type': 'string'},
                                 'body': {'type': 'string'},
                                 'check_id': {'type': 'string'},
                                 'evidence_scope': {'default': 'literature',
                                                    'type': 'string'},
                                 'limitations': {'default': '',
                                                 'type': 'string'},
                                 'locator': {'default': 'line:1',
                                             'type': 'string'},
                                 'quote': {'type': 'string'},
                                 'revision_trigger': {'default': 'обновление '
                                                                 'источника',
                                                      'type': 'string'},
                                 'source_path': {'type': 'string'},
                                 'title': {'type': 'string'},
                                 'topic': {'default': '', 'type': 'string'}},
                  'required': ['title',
                               'body',
                               'source_path',
                               'quote',
                               'check_id'],
                  'type': 'object'},
  'name': 'research_memory_record_review'}]

class ResearchMemorySearchArgs(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra='forbid')

    query: str = Field(min_length=1)
    limit: int = 5
    mode: Literal['hybrid', 'lexical', 'history'] = 'hybrid'

class ResearchMemoryContextArgs(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra='forbid')

    query: str = Field(min_length=1)
    limit: int = 5

class ResearchMemoryRegisterRunArgs(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra='forbid')

    protocol: ProtocolPayload
    executor: str = Field(min_length=1)
    worktree: str = Field(min_length=1)

class ResearchMemoryFinishRunArgs(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra='forbid')

    run_id: str = Field(min_length=1)
    result: ResultPayload

class ResearchMemoryGapsArgs(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra='forbid')

    pass

class ResearchMemoryPrecheckArgs(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra='forbid')

    query: str = Field(min_length=1)
    protocol: ProtocolPayload | None = None
    executor: str = 'mcp-agent'
    worktree: str = ''
    limit: int = 5

class ResearchMemoryRecordReviewArgs(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra='forbid')

    title: str = Field(min_length=1)
    body: str = Field(min_length=1)
    source_path: str = Field(min_length=1)
    locator: str = 'line:1'
    quote: str = Field(min_length=1)
    applicability: str = 'unspecified'
    revision_trigger: str = 'обновление источника'
    limitations: str = ''
    topic: str = ''
    evidence_scope: str = 'literature'
    check_id: str = Field(min_length=1)

MCP_ARG_MODELS: dict[str, type[BaseModel]] = {
    'research_memory_search': ResearchMemorySearchArgs,
    'research_memory_context': ResearchMemoryContextArgs,
    'research_memory_register_run': ResearchMemoryRegisterRunArgs,
    'research_memory_finish_run': ResearchMemoryFinishRunArgs,
    'research_memory_gaps': ResearchMemoryGapsArgs,
    'research_memory_precheck': ResearchMemoryPrecheckArgs,
    'research_memory_record_review': ResearchMemoryRecordReviewArgs,
}
