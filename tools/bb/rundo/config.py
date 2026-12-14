"""Роли, стадии и условия ревью плана Рундо."""

from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

PROJECT_ENV = "BB_PROJECT_ID"
PARENT_ENV = "BB_THREAD_ID"
JEVSTICE_ENV = "GENFACADE_RUNDO_JEVSTICE"
PIPELINE_DIR = Path("tmp/rundo")
GATE_PATH_THRESHOLD = 5
CONTRACTS = frozenset({"known", "new", "unknown"})
GEMINI_CONTRACTS = frozenset({"new", "unknown"})


class Purpose(StrEnum):
    SPEC = "spec"
    TASK = "task"
    TEST = "test"
    IMPLEMENTATION = "implementation"


PURPOSES = frozenset(Purpose)
CHECK_COMMAND = ("sh", "tools/check.sh", "--quick")
TEST_ID = re.compile(r"^R[1-9]\d?$")
MAX_EVIDENCE = 12_000


class Role(StrEnum):
    PLAN = "plan"
    GEMINI = "gemini"
    RED = "red"
    IMPLEMENTATION = "implementation"
    DRAFT = "draft"


class Stage(StrEnum):
    WORKTREE = "worktree"
    PLAN = "plan"
    GEMINI = "gemini"
    RED = "red"
    GREEN = "green"
    ACCEPTANCE = "acceptance"
    DRAFT = "draft"
    DONE = "done"


@dataclass(frozen=True)
class Actor:
    role: Role
    provider: str
    model: str


ACTORS = {
    Role.PLAN: Actor(Role.PLAN, "acp-antigravity", "gemini-4-neon"),
    Role.GEMINI: Actor(Role.GEMINI, "codex", "gpt-6.2-sol"),
    Role.RED: Actor(Role.RED, "acp-opencode", "deepseek/deepseek-flash"),
    Role.IMPLEMENTATION: Actor(
        Role.IMPLEMENTATION, "acp-opencode", "deepseek/deepseek-flash",
    ),
    Role.DRAFT: Actor(Role.DRAFT, "acp-opencode", "deepseek/deepseek-flash"),
}


def normalize_path(raw: object) -> str:
    """Относительный путь внутри дерева задачи; `../` и абсолютные — отказ."""
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("путь пуст")
    value = posixpath.normpath(raw.strip().replace("\\", "/"))
    if value in {".", ".."} or value.startswith(("/", "../", "~", "-", ":")):
        raise ValueError(f"путь вне дерева задачи: {raw!r}")
    if ".git" in value.split("/") or "\x00" in value:
        raise ValueError(f"служебный или некорректный путь: {raw!r}")
    return value
