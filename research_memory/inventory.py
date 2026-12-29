"""Воспроизводимая пакетная инвентаризация docs, веток research/* и архивов."""

from __future__ import annotations

import hashlib
import subprocess
import zipfile
from collections import defaultdict
from pathlib import Path

from research_memory.models import InventoryItem, InventoryReport
from research_memory.text import extract_title

DOC_SUFFIXES = frozenset({".md", ".tsv", ".json"})
SCAN_ROOTS = ("docs",)
MAX_FILE_BYTES = 2_000_000
FORBIDDEN_PARTS = frozenset({"incoming", ".env", "secrets"})


def _is_safe_rel_path(rel: str) -> bool:
    parts = set(Path(rel).parts)
    if parts & FORBIDDEN_PARTS:
        return False
    low = rel.lower()
    if low.endswith((".env", ".pem", ".key")):
        return False
    return True


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _doc_type(rel_path: str) -> str:
    low = rel_path.lower()
    if low.startswith("docs/tasks/"):
        return "task"
    if low.startswith("docs/journal/"):
        return "journal"
    if low.startswith("docs/research/"):
        return "research"
    if low.startswith("docs/gf"):
        return "study_report"
    return "doc"


def _git_run(repo_root: Path, *args: str, input_bytes: bytes | None = None) -> bytes | None:
    try:
        proc = subprocess.run(  # noqa: S603
            ["git", *args],  # noqa: S607
            cwd=repo_root,
            input=input_bytes,
            capture_output=True,
            check=False,
            timeout=30.0,
        )
    except subprocess.TimeoutExpired:
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout


def _list_branches(repo_root: Path) -> list[str]:
    out = _git_run(repo_root, "for-each-ref", "--format=%(refname:short)", "refs/heads")
    if not out:
        return []
    lines = out.decode("utf-8", errors="replace").splitlines()
    return sorted(line.strip() for line in lines if line.strip())


def _select_scan_branches(all_branches: list[str]) -> list[str]:
    research = [b for b in all_branches if b.startswith("research/")]
    # Для мини-репозиториев тестов (без research/*) сканируем все ветки
    return sorted(research) if research else sorted(all_branches)


def _list_worktrees(repo_root: Path) -> list[str]:
    out = _git_run(repo_root, "worktree", "list", "--porcelain")
    if not out:
        return []
    lines = out.decode("utf-8", errors="replace").splitlines()
    return sorted(line[9:].strip() for line in lines if line.startswith("worktree "))


def _collect_disk_sources(
    root: Path, *, label_prefix: str = "worktree"
) -> list[tuple[str, bytes, str]]:
    found: list[tuple[str, bytes, str]] = []
    for root_name in SCAN_ROOTS:
        root_dir = root / root_name
        if not root_dir.is_dir():
            continue
        for path in sorted(root_dir.rglob("*")):
            if path.is_symlink() or not path.is_file():
                continue
            if path.suffix.lower() not in DOC_SUFFIXES:
                continue
            rel = path.relative_to(root).as_posix()
            if not _is_safe_rel_path(rel) or path.stat().st_size > MAX_FILE_BYTES:
                continue
            found.append((rel, path.read_bytes(), f"{label_prefix}:{rel}"))
    return found


def collect_worktree_entries(
    repo_root: Path,
    worktrees: list[str] | None = None,
) -> list[tuple[str, bytes, str, bool]]:
    """Собирает docs/ из текущего и соседних рабочих деревьев с признаком is_primary."""
    primary = Path(repo_root).resolve()
    trees = _list_worktrees(primary) if worktrees is None else worktrees
    entries = [
        (rel, data, loc, True)
        for rel, data, loc in _collect_disk_sources(primary, label_prefix="worktree")
    ]
    for wt in trees:
        wt_path = Path(wt).resolve()
        if wt_path == primary or not wt_path.is_dir():
            continue
        wt_hash = hashlib.sha1(str(wt_path).encode("utf-8"), usedforsecurity=False).hexdigest()[:8]
        for rel, data, loc in _collect_disk_sources(
            wt_path, label_prefix=f"worktree:{wt_path.name}-{wt_hash}"
        ):
            entries.append((rel, data, loc, False))
    return entries


def collect_worktree_documents(
    repo_root: Path,
    worktrees: list[str] | None = None,
) -> list[tuple[str, bytes, str]]:
    """Собирает docs/ из текущего и всех соседних рабочих деревьев Git."""
    return [
        (rel, data, loc)
        for rel, data, loc, _is_primary in collect_worktree_entries(repo_root, worktrees)
    ]


def collect_archive_documents(
    archives: list[Path] | None,
) -> tuple[list[tuple[str, bytes, str]], list[str]]:
    """Читает каталоги и zip-архивы без распаковки на диск; ошибки пишет в пропуски."""
    found: list[tuple[str, bytes, str]] = []
    gaps: list[str] = []
    for archive in sorted(archives or [], key=lambda p: str(p)):
        arch_path = Path(archive)
        if not arch_path.exists():
            gaps.append(f"archive_unavailable:{arch_path}")
            continue
        if arch_path.is_dir():
            found.extend(_collect_disk_sources(arch_path, label_prefix=f"archive:{arch_path.name}"))
            continue
        if arch_path.suffix.lower() != ".zip":
            gaps.append(f"archive_unsupported:{arch_path}")
            continue
        try:
            with zipfile.ZipFile(arch_path, "r") as zf:
                for info in sorted(zf.infolist(), key=lambda i: i.filename):
                    if info.is_dir() or info.file_size > MAX_FILE_BYTES:
                        continue
                    rel = info.filename.lstrip("/")
                    if ".." in Path(rel).parts or Path(rel).suffix.lower() not in DOC_SUFFIXES:
                        continue
                    if not _is_safe_rel_path(rel):
                        continue
                    found.append((rel, zf.read(info), f"archive:{arch_path.name}:{rel}"))
        except (OSError, zipfile.BadZipFile) as exc:
            gaps.append(f"archive_unreadable:{arch_path}:{type(exc).__name__}")
    return found, gaps


def _read_blobs_batch(repo_root: Path, blob_shas: list[str]) -> dict[str, bytes]:
    if not blob_shas:
        return {}
    payload = ("\n".join(blob_shas) + "\n").encode("ascii")
    raw = _git_run(repo_root, "cat-file", "--batch", input_bytes=payload)
    if not raw:
        return {}
    blobs: dict[str, bytes] = {}
    pos = 0
    total = len(raw)
    while pos < total:
        nl = raw.find(b"\n", pos)
        if nl == -1:
            break
        header = raw[pos:nl].decode("ascii", errors="replace").split()
        pos = nl + 1
        if len(header) < 3 or header[1] != "blob":
            continue
        sha = header[0]
        size = int(header[2])
        content = raw[pos : pos + size]
        pos += size + 1
        if size <= MAX_FILE_BYTES:
            blobs[sha] = content
    return blobs


def _parse_ls_tree_entry(entry: bytes) -> tuple[str, str] | None:
    if not entry or b"\t" not in entry:
        return None
    meta_bytes, path_bytes = entry.split(b"\t", 1)
    meta_parts = meta_bytes.decode("ascii", errors="replace").split()
    if len(meta_parts) != 3:
        return None
    mode, obj_type, sha = meta_parts
    if mode == "120000" or obj_type != "blob":
        return None
    rel = path_bytes.decode("utf-8", errors="replace")
    if Path(rel).suffix.lower() not in DOC_SUFFIXES or not _is_safe_rel_path(rel):
        return None
    return rel, sha


def collect_branch_documents(
    repo_root: Path,
    branches: list[str] | None = None,
) -> list[tuple[str, bytes, str]]:
    """Пакетно собирает документы с веток через `ls-tree -rz` и `cat-file --batch`."""
    all_branches = _list_branches(repo_root) if branches is None else branches
    targets = _select_scan_branches(all_branches)
    if not targets:
        return []
    blob_refs: list[tuple[str, str, str]] = []
    unique_shas: set[str] = set()
    for branch in targets:
        out = _git_run(repo_root, "ls-tree", "-rz", "--full-tree", branch, "--", "docs")
        if not out:
            continue
        for entry in out.split(b"\0"):
            parsed = _parse_ls_tree_entry(entry)
            if parsed is None:
                continue
            rel, sha = parsed
            unique_shas.add(sha)
            blob_refs.append((branch, rel, sha))
    blobs = _read_blobs_batch(repo_root, sorted(unique_shas))
    return [
        (rel, blobs[sha], f"branch:{branch}:{rel}")
        for branch, rel, sha in blob_refs
        if sha in blobs
    ]


def build_inventory(
    *,
    repo_root: Path,
    archives: list[Path] | None = None,
    include_branches: bool = True,
) -> InventoryReport:
    """Строит воспроизводимый перечень источников с дедупликацией по SHA-256."""
    repo_root = Path(repo_root).resolve()
    branches = _list_branches(repo_root) if include_branches else []
    worktrees = _list_worktrees(repo_root)
    arch_entries, missing_archives = collect_archive_documents(archives)
    entries = collect_worktree_documents(repo_root, worktrees)
    entries.extend(arch_entries)
    if include_branches:
        entries.extend(collect_branch_documents(repo_root, branches))

    grouped_locs: dict[str, set[str]] = defaultdict(set)
    meta: dict[str, tuple[str, str, int]] = {}
    total_locations = 0

    for rel, data, loc in entries:
        digest = _sha256_bytes(data)
        grouped_locs[digest].add(loc)
        total_locations += 1
        if digest not in meta:
            text = data.decode("utf-8", errors="replace")
            title = extract_title(rel, text) if rel.endswith(".md") else Path(rel).name
            meta[digest] = (title, _doc_type(rel), len(data))

    items = tuple(
        InventoryItem(
            sha256=digest,
            title=meta[digest][0],
            doc_type=meta[digest][1],
            size_bytes=meta[digest][2],
            locations=tuple(sorted(grouped_locs[digest])),
        )
        for digest in sorted(grouped_locs)
    )
    saved = max(0, total_locations - len(items))
    return InventoryReport(
        repo_root=str(repo_root),
        items=items,
        branches=tuple(branches),
        worktrees=tuple(worktrees),
        missing_archives=tuple(missing_archives),
        duplicate_locations_saved=saved,
    )
