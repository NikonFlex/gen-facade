"""Детерминированная кодогенерация контрактов research_memory из contract.json."""

from __future__ import annotations

import json
import pprint
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

PKG_DIR = Path(__file__).resolve().parent
CONTRACT_PATH = PKG_DIR / "contract.json"
DEFAULT_OUT_DIR = PKG_DIR / "generated"
HEADER = '"""Сгенерировано research_memory.codegen из contract.json — руками не править."""\n\n'


class TransitionSpec(BaseModel):
    model_config = ConfigDict(frozen=True)

    from_state: str
    to_state: str
    event: str
    owner: str


class RunLifecycleSpec(BaseModel):
    model_config = ConfigDict(frozen=True)

    initial_state: str
    terminal_states: tuple[str, ...]
    transitions: tuple[TransitionSpec, ...]


class SchemaPropertySpec(BaseModel):
    model_config = ConfigDict(frozen=True, populate_by_name=True)

    type: str | None = None
    items: SchemaPropertySpec | None = None
    enum: tuple[str, ...] | None = None
    default: Any = None
    schema_ref: str | None = Field(default=None, alias="$schema_ref")


class ObjectSchemaSpec(BaseModel):
    model_config = ConfigDict(frozen=True)

    type: str = "object"
    properties: dict[str, SchemaPropertySpec] = Field(default_factory=dict)
    required: tuple[str, ...] = ()


class CliArgSpec(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    help: str
    action: str | None = None
    default: Any = None
    type: str | None = None
    required: bool = False
    choices: tuple[str, ...] | None = None


class CliCommandSpec(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    help: str
    args: tuple[CliArgSpec, ...] = ()


class McpToolSpec(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    description: str
    inputSchema: ObjectSchemaSpec


class TopicSpec(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    label: str


class ContractSpec(BaseModel):
    model_config = ConfigDict(frozen=True)

    contract_version: str
    spec_ref: str
    enums: dict[str, tuple[tuple[str, str], ...]]
    refusal_messages: dict[str, str]
    run_lifecycle: RunLifecycleSpec
    schemas: dict[str, ObjectSchemaSpec]
    cli_commands: tuple[CliCommandSpec, ...]
    mcp_tools: tuple[McpToolSpec, ...]
    guarded_research_commands: tuple[str, ...] = ()
    topics: tuple[TopicSpec, ...]
    view_columns: tuple[str, ...]


def load_contract(path: Path = CONTRACT_PATH) -> ContractSpec:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return ContractSpec.model_validate(raw)


def _sql_in(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


def _enum_values(contract: ContractSpec, name: str) -> tuple[str, ...]:
    return tuple(value for _key, value in contract.enums[name])


def _render_enums(contract: ContractSpec) -> str:
    lines = [HEADER + "from __future__ import annotations\n\nfrom enum import StrEnum\n"]
    for cls_name, members in contract.enums.items():
        lines.append(f"\nclass {cls_name}(StrEnum):")
        for key, value in members:
            lines.append(f'    {key} = "{value}"')
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _render_schema_sql(contract: ContractSpec) -> str:
    kinds = _sql_in(_enum_values(contract, "RecordKind"))
    verdicts = _sql_in(_enum_values(contract, "Verdict"))
    states = _sql_in(_enum_values(contract, "RunState"))
    links = _sql_in(_enum_values(contract, "LinkKind"))
    ev_classes = _sql_in(_enum_values(contract, "EvidenceClass"))
    ev_scopes = _sql_in(_enum_values(contract, "EvidenceScope"))
    decisions = _sql_in(_enum_values(contract, "CheckDecision"))
    refusals = _sql_in(_enum_values(contract, "RefusalCode"))
    ddl = f"""PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sources (
    source_id TEXT PRIMARY KEY,
    path TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    doc_type TEXT NOT NULL,
    title TEXT NOT NULL,
    topic TEXT NOT NULL,
    version TEXT NOT NULL,
    evidence_class TEXT NOT NULL CHECK (evidence_class IN ({ev_classes})),
    conditions TEXT NOT NULL,
    outcome TEXT NOT NULL,
    limitations TEXT NOT NULL,
    body TEXT NOT NULL,
    locations_json TEXT NOT NULL,
    size_bytes INTEGER NOT NULL
);

CREATE VIRTUAL TABLE IF NOT EXISTS sources_fts USING fts5(
    source_id UNINDEXED,
    path,
    title,
    topic,
    conditions,
    outcome,
    limitations,
    lemmas,
    body
);

CREATE TABLE IF NOT EXISTS source_chunks (
    chunk_id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL,
    path TEXT NOT NULL,
    version TEXT NOT NULL,
    chunk_idx INTEGER NOT NULL,
    heading TEXT NOT NULL,
    body TEXT NOT NULL
);

CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
    chunk_id UNINDEXED,
    source_id UNINDEXED,
    path,
    heading,
    lemmas,
    body
);

CREATE VIRTUAL TABLE IF NOT EXISTS links_fts USING fts5(
    target_path,
    source_path UNINDEXED,
    description,
    lemmas
);

CREATE TABLE IF NOT EXISTS records (
    record_id TEXT PRIMARY KEY,
    kind TEXT NOT NULL CHECK (kind IN ({kinds})),
    verdict TEXT NOT NULL CHECK (verdict IN ({verdicts})),
    evidence_class TEXT NOT NULL CHECK (evidence_class IN ({ev_classes})),
    evidence_scope TEXT NOT NULL DEFAULT 'unspecified' CHECK (evidence_scope IN ({ev_scopes})),
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    topic TEXT NOT NULL,
    source_path TEXT NOT NULL,
    locator TEXT NOT NULL,
    applicability TEXT NOT NULL,
    revision_trigger TEXT NOT NULL,
    version INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS record_versions (
    record_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    verdict TEXT NOT NULL CHECK (verdict IN ({verdicts})),
    body TEXT NOT NULL,
    source_path TEXT NOT NULL,
    locator TEXT NOT NULL,
    source_sha256 TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (record_id, version),
    FOREIGN KEY (record_id) REFERENCES records(record_id)
);

CREATE TABLE IF NOT EXISTS links (
    link_id TEXT PRIMARY KEY,
    src_id TEXT NOT NULL,
    dst_id TEXT NOT NULL,
    link_kind TEXT NOT NULL CHECK (link_kind IN ({links})),
    note TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    protocol_hash TEXT NOT NULL,
    question TEXT NOT NULL,
    method TEXT NOT NULL,
    code_revision TEXT NOT NULL,
    dataset_split TEXT NOT NULL,
    weights TEXT NOT NULL,
    settings_json TEXT NOT NULL,
    metrics_json TEXT NOT NULL,
    budget_json TEXT NOT NULL,
    seed INTEGER NOT NULL,
    state TEXT NOT NULL CHECK (state IN ({states})),
    executor TEXT NOT NULL,
    worktree TEXT NOT NULL DEFAULT '',
    diff_description TEXT NOT NULL DEFAULT '',
    reproduces_run_id TEXT,
    reproduction_reason TEXT NOT NULL DEFAULT '',
    retry_of_run_id TEXT,
    hypothesis_id TEXT,
    check_id TEXT NOT NULL DEFAULT '',
    result_json TEXT,
    failure_reason TEXT NOT NULL DEFAULT '',
    refusal_code TEXT CHECK (refusal_code IS NULL OR refusal_code IN ({refusals})),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_runs_unique_active_protocol
    ON runs (protocol_hash) WHERE state = 'running';

CREATE TABLE IF NOT EXISTS run_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    from_state TEXT,
    to_state TEXT NOT NULL CHECK (to_state IN ({states})),
    event TEXT NOT NULL,
    actor TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (run_id) REFERENCES runs(run_id)
);

CREATE TABLE IF NOT EXISTS citations (
    citation_id TEXT PRIMARY KEY,
    record_id TEXT NOT NULL,
    source_path TEXT NOT NULL,
    locator TEXT NOT NULL,
    quote TEXT NOT NULL,
    source_sha256 TEXT NOT NULL,
    verified INTEGER NOT NULL CHECK (verified IN (0, 1)),
    checked_at TEXT NOT NULL,
    FOREIGN KEY (record_id) REFERENCES records(record_id)
);

CREATE TABLE IF NOT EXISTS external_confirmations (
    confirmation_id TEXT PRIMARY KEY,
    record_id TEXT NOT NULL,
    source_ref TEXT NOT NULL,
    source_version TEXT NOT NULL,
    source_sha256 TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ({verdicts})),
    note TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (record_id) REFERENCES records(record_id)
);

CREATE TABLE IF NOT EXISTS missing_archives (
    archive_path TEXT PRIMARY KEY,
    reason TEXT NOT NULL,
    checked_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS prechecks (
    check_id TEXT PRIMARY KEY,
    query TEXT NOT NULL,
    protocol_hash TEXT NOT NULL,
    index_version TEXT NOT NULL,
    matched_source_ids_json TEXT NOT NULL,
    matched_paths_json TEXT NOT NULL,
    context_text TEXT NOT NULL,
    decision TEXT NOT NULL CHECK (decision IN ({decisions})),
    executor TEXT NOT NULL,
    worktree TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""
    return (
        HEADER
        + "# ruff: noqa: E501\n"
        + "from __future__ import annotations\n\n"
        + 'SCHEMA_SQL = """\n'
        + ddl.rstrip("\n")
        + '\n"""\n'
    )


def _render_transitions(contract: ContractSpec) -> str:
    lifecycle = contract.run_lifecycle
    lines = [
        HEADER + "from __future__ import annotations\n",
        "from dataclasses import dataclass\n",
        "from research_memory.generated.enums import ActorRole, RunState\n",
        "",
        "@dataclass(frozen=True)",
        "class TransitionEdge:",
        "    from_state: RunState",
        "    to_state: RunState",
        "    event: str",
        "    owner: ActorRole",
        "",
        f"INITIAL_RUN_STATE = RunState({lifecycle.initial_state!r})",
        "TERMINAL_RUN_STATES = frozenset({",
    ]
    for state in lifecycle.terminal_states:
        lines.append(f"    RunState({state!r}),")
    lines.append("})")
    lines.append("")
    lines.append("RUN_TRANSITIONS: tuple[TransitionEdge, ...] = (")
    for edge in lifecycle.transitions:
        lines.append("    TransitionEdge(")
        lines.append(f"        from_state=RunState({edge.from_state!r}),")
        lines.append(f"        to_state=RunState({edge.to_state!r}),")
        lines.append(f"        event={edge.event!r},")
        lines.append(f"        owner=ActorRole({edge.owner!r}),")
        lines.append("    ),")
    lines.append(")")
    lines.append("")
    req_fields = contract.schemas["RunResult"].required
    proto_fields = contract.schemas["Protocol"].required
    req_body = pprint.pformat(req_fields, width=72)
    proto_body = pprint.pformat(proto_fields, width=72)
    lines.append(f"REQUIRED_RESULT_FIELDS: tuple[str, ...] = {req_body}")
    lines.append(f"PROTOCOL_FIELDS: tuple[str, ...] = {proto_body}")
    return "\n".join(lines).rstrip() + "\n"


def _prop_to_json_schema(
    prop: SchemaPropertySpec, schemas: dict[str, ObjectSchemaSpec]
) -> dict[str, Any]:
    if prop.schema_ref is not None:
        return _object_schema_to_json(schemas[prop.schema_ref], schemas)
    out: dict[str, Any] = {}
    if prop.type is not None:
        out["type"] = prop.type
    if prop.items is not None:
        out["items"] = _prop_to_json_schema(prop.items, schemas)
    if prop.enum is not None:
        out["enum"] = list(prop.enum)
    if prop.default is not None:
        out["default"] = prop.default
    return out


def _object_schema_to_json(
    schema: ObjectSchemaSpec, schemas: dict[str, ObjectSchemaSpec]
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "type": schema.type,
        "properties": {
            key: _prop_to_json_schema(prop, schemas) for key, prop in schema.properties.items()
        },
    }
    if schema.required:
        out["required"] = list(schema.required)
    return out


def _py_type(spec: SchemaPropertySpec) -> str:
    if spec.schema_ref == "Protocol":
        return "ProtocolPayload"
    if spec.schema_ref == "RunResult":
        return "ResultPayload"
    if spec.enum is not None:
        opts = ", ".join(repr(item) for item in spec.enum)
        return f"Literal[{opts}]"
    kind = spec.type
    if kind == "string":
        return "str"
    if kind == "integer":
        return "int"
    if kind == "number":
        return "float"
    if kind == "boolean":
        return "bool"
    if kind == "object":
        return "dict[str, Any]"
    if kind == "array":
        item_type = _py_type(spec.items) if spec.items is not None else "Any"
        return f"list[{item_type}]"
    return "Any"


def _render_model_block(
    cls_name: str, schema: ObjectSchemaSpec, *, extra_forbid: bool = False
) -> list[str]:
    required = set(schema.required)
    cfg = "frozen=True, strict=True, extra='forbid'" if extra_forbid else "frozen=True, strict=True"
    lines = [
        f"class {cls_name}(BaseModel):",
        f"    model_config = ConfigDict({cfg})",
        "",
    ]
    if not schema.properties:
        lines.append("    pass")
        lines.append("")
        return lines
    for field, spec in schema.properties.items():
        py_t = _py_type(spec)
        if field in required:
            if py_t == "str":
                lines.append(f"    {field}: str = Field(min_length=1)")
            else:
                lines.append(f"    {field}: {py_t}")
        elif spec.default is not None:
            lines.append(f"    {field}: {py_t} = {spec.default!r}")
        else:
            lines.append(f"    {field}: {py_t} | None = None")
    lines.append("")
    return lines


def _render_payload_models(contract: ContractSpec) -> str:
    lines = [
        HEADER + "from __future__ import annotations\n",
        "from typing import Any\n",
        "from pydantic import BaseModel, ConfigDict, Field\n\n",
    ]
    lines.extend(_render_model_block("ProtocolPayload", contract.schemas["Protocol"]))
    lines.extend(_render_model_block("ResultPayload", contract.schemas["RunResult"]))
    return "\n".join(lines).rstrip() + "\n"


def _cli_arg_to_dict(arg: CliArgSpec) -> dict[str, Any]:
    out: dict[str, Any] = {"help": arg.help, "name": arg.name}
    if arg.action is not None:
        out["action"] = arg.action
    if arg.default is not None:
        out["default"] = arg.default
    if arg.type is not None:
        out["type"] = arg.type
    if arg.required:
        out["required"] = True
    if arg.choices is not None:
        out["choices"] = list(arg.choices)
    return out


def _render_cli_spec(contract: ContractSpec) -> str:
    serialized = [
        {
            "args": [_cli_arg_to_dict(arg) for arg in cmd.args],
            "help": cmd.help,
            "name": cmd.name,
        }
        for cmd in contract.cli_commands
    ]
    body = pprint.pformat(serialized, width=96, sort_dicts=True)
    guarded = pprint.pformat(contract.guarded_research_commands, width=56)
    return (
        HEADER
        + "from __future__ import annotations\n\n"
        + "from typing import TypedDict\n\n\n"
        + "class _CliArgRequired(TypedDict):\n"
        + "    help: str\n"
        + "    name: str\n\n\n"
        + "class CliArgDict(_CliArgRequired, total=False):\n"
        + "    action: str\n"
        + "    choices: list[str]\n"
        + "    default: int | str | list[str]\n"
        + "    required: bool\n"
        + "    type: str\n\n\n"
        + "class CliCommandDict(TypedDict):\n"
        + "    args: list[CliArgDict]\n"
        + "    help: str\n"
        + "    name: str\n\n\n"
        + f"CLI_COMMANDS: list[CliCommandDict] = {body}\n\n"
        + f"GUARDED_RESEARCH_COMMANDS: tuple[str, ...] = {guarded}\n"
    )


def _tool_args_cls_name(tool_name: str) -> str:
    parts = [part.capitalize() for part in tool_name.split("_")]
    return "".join(parts) + "Args"


def _render_mcp_tools(contract: ContractSpec) -> str:
    serialized = [
        {
            "description": tool.description,
            "inputSchema": _object_schema_to_json(tool.inputSchema, contract.schemas),
            "name": tool.name,
        }
        for tool in contract.mcp_tools
    ]
    body = pprint.pformat(serialized, width=80, sort_dicts=True)
    lines = [
        HEADER + "# ruff: noqa: E501\n",
        "from __future__ import annotations\n",
        "from typing import Literal\n",
        "from pydantic import BaseModel, ConfigDict, Field\n",
        "from research_memory.generated.payload_models import ProtocolPayload, ResultPayload\n",
        f"MCP_TOOLS = {body}\n",
    ]
    mapping_lines = ["MCP_ARG_MODELS: dict[str, type[BaseModel]] = {"]
    for tool in contract.mcp_tools:
        cls_name = _tool_args_cls_name(tool.name)
        lines.extend(_render_model_block(cls_name, tool.inputSchema, extra_forbid=True))
        mapping_lines.append(f"    {tool.name!r}: {cls_name},")
    mapping_lines.append("}")
    lines.extend(mapping_lines)
    return "\n".join(lines).rstrip() + "\n"


def _render_prompts(contract: ContractSpec) -> str:
    lines = [
        HEADER + "from __future__ import annotations\n",
        "from research_memory.generated.enums import RefusalCode\n",
        "REFUSAL_MESSAGES: dict[RefusalCode, str] = {",
    ]
    for code, msg in sorted(contract.refusal_messages.items()):
        lines.append(f"    RefusalCode({code!r}): (")
        lines.append(f"        {msg!r}")
        lines.append("    ),")
    lines.append("}")
    lines.append("")
    lines.append(
        'CONTEXT_HEADER = "## Контекст Research Memory (до планирования и запуска)"'
    )
    lines.append(
        "CONTEXT_FOOTER = (\n"
        '    "Проверяй точные условия, ограничения и статус перед запуском нового опыта."\n'
        ")"
    )
    return "\n".join(lines).rstrip() + "\n"


def _render_views(contract: ContractSpec) -> str:
    topics = pprint.pformat(
        [{"id": topic.id, "label": topic.label} for topic in contract.topics],
        width=90,
        sort_dicts=True,
    )
    cols = pprint.pformat(contract.view_columns, width=72)
    return (
        HEADER
        + "from __future__ import annotations\n\n"
        + f"TOPICS = {topics}\n\n"
        + f"VIEW_COLUMNS: tuple[str, ...] = {cols}\n"
    )


def render_all(contract_path: Path = CONTRACT_PATH) -> dict[str, str]:
    contract = load_contract(contract_path)
    return {
        "__init__.py": HEADER + '"""Сгенерированные модули контракта research_memory."""\n',
        "enums.py": _render_enums(contract),
        "schema_sql.py": _render_schema_sql(contract),
        "transitions.py": _render_transitions(contract),
        "payload_models.py": _render_payload_models(contract),
        "cli_spec.py": _render_cli_spec(contract),
        "mcp_tools.py": _render_mcp_tools(contract),
        "prompts.py": _render_prompts(contract),
        "views.py": _render_views(contract),
    }


def write_all(
    out_dir: Path = DEFAULT_OUT_DIR, contract_path: Path = CONTRACT_PATH
) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    rendered = render_all(contract_path)
    written: list[Path] = []
    for name in sorted(rendered):
        target = out_dir / name
        target.write_text(rendered[name], encoding="utf-8")
        written.append(target)
    return written


def check_generated(
    out_dir: Path = DEFAULT_OUT_DIR, contract_path: Path = CONTRACT_PATH
) -> list[str]:
    rendered = render_all(contract_path)
    drift: list[str] = []
    for name in sorted(rendered):
        target = out_dir / name
        if not target.is_file():
            drift.append(f"missing: {name}")
        elif target.read_text(encoding="utf-8") != rendered[name]:
            drift.append(f"drift: {name}")
    return drift
