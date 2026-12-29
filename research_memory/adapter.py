"""Единый адаптер подачи контекста Research Memory в backlog resume и Рундо."""

from __future__ import annotations

import sys
from pathlib import Path


def format_agent_context(
    *,
    repo_root: Path,
    query: str,
    limit: int = 5,
    exclude_paths: set[str] | None = None,
) -> str:
    """Возвращает общую сводку для агента либо явное предупреждение об отказе."""
    root = Path(repo_root).resolve()
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    from research_memory.service import MemoryService
    from research_memory.state import MemoryRefusal

    svc = MemoryService(repo_root=root)
    try:
        chk = svc.precheck(query=query, limit=limit, exclude_paths=exclude_paths)
        return chk.context_text
    except MemoryRefusal as exc:
        return f"⚠ Research Memory [{exc.code.value}]: {exc.message}"
