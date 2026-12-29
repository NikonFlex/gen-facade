"""Защищённая пакетная инвентаризация docs (включая всю историю Git) для gf#944."""

from __future__ import annotations

import hashlib
import re
import zipfile
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from research_memory.history_models import (
    HISTORY_SUFFIXES,
    HistoryBlobRecord,
    HistoryExclusion,
    HistoryOccurrence,
)
from research_memory.inventory import FORBIDDEN_PARTS, _doc_type, _git_run, _list_branches
from research_memory.text import classify_topic, extract_title

_COMMIT_MARK = "__RM_COMMIT__"
_BATCH_CHUNK_SIZE = 256
_HISTORY_MAX_FILE_BYTES = 5_000_000
_SECRET_RE = re.compile(
    r"(?:"
    r"sk-[A-Za-z0-9]{20,}"
    r"|ghp_[A-Za-z0-9]{20,}"
    r"|github_pat_[A-Za-z0-9_]{20,}"
    r"|AKIA[0-9A-Z]{16}"
    r"|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"
    r")"
)


@dataclass
class InventoryBundle:
    blobs: dict[str, bytes]
    blob_records: dict[str, HistoryBlobRecord]
    occurrences: list[HistoryOccurrence]
    exclusions: list[HistoryExclusion]
    secret_digests: set[str] | None = None


@dataclass
class _CommitHeader:
    commit_sha: str
    parent_sha: str
    commit_ts: int


@dataclass
class _RawGitEntry:
    header: _CommitHeader
    rel: str
    old_sha: str
    new_sha: str
    status: str
    origin: str


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _worktree_label(wt: Path, primary: Path) -> str:
    if wt == primary:
        return "worktree"
    wt_hash = hashlib.sha1(str(wt).encode("utf-8"), usedforsecurity=False).hexdigest()[:8]
    return f"worktree:{wt.name}-{wt_hash}"


def _is_forbidden_path(rel: str) -> str | None:
    parts = set(Path(rel).parts)
    if ".." in parts:
        return "unsafe_path"
    if parts & FORBIDDEN_PARTS:
        return "forbidden_path"
    if rel.lower().endswith((".env", ".pem", ".key")):
        return "forbidden_path"
    return None


def _has_secret_content(data: bytes) -> bool:
    full_text = data.decode("utf-8", errors="ignore")
    return _SECRET_RE.search(full_text) is not None


def _doc_type_for(rel: str) -> str:
    if rel.lower().startswith("docs/decisions"):
        return "decisions"
    kind = _doc_type(rel)
    if kind == "doc":
        return Path(rel).suffix.lower().lstrip(".") or "doc"
    return kind


def _git_bytes(repo_root: Path, *args: str, input_bytes: bytes | None = None) -> bytes | None:
    return _git_run(repo_root, *args, input_bytes=input_bytes)


def _list_worktrees(repo_root: Path) -> list[Path]:
    raw = _git_bytes(repo_root, "worktree", "list", "--porcelain")
    if not raw:
        return [repo_root]
    trees = [
        Path(line[9:].strip()).resolve()
        for line in raw.decode("utf-8", errors="replace").splitlines()
        if line.startswith("worktree ")
    ]
    return sorted(set(trees)) or [repo_root]


def _make_blob_record(rel: str, data: bytes, digest: str) -> HistoryBlobRecord:
    if b"\x00" in data[:4096]:
        return HistoryBlobRecord(
            sha256=digest,
            size_bytes=len(data),
            encoding="binary",
            doc_type=_doc_type_for(rel),
            title=Path(rel).name,
            topic="architecture",
            is_binary=True,
        )
    text = data.decode("utf-8", errors="replace")
    title = extract_title(rel, text) if rel.lower().endswith(".md") else Path(rel).name
    return HistoryBlobRecord(
        sha256=digest,
        size_bytes=len(data),
        encoding="utf-8",
        doc_type=_doc_type_for(rel),
        title=title,
        topic=classify_topic(rel, text),
        is_binary=False,
    )


def _register_content(
    bundle: InventoryBundle,
    *,
    rel: str,
    data: bytes,
    source_kind: str,
    origin: str,
    is_current: bool,
    commit_sha: str = "",
    parent_commit_sha: str = "",
    git_blob_sha: str = "",
    old_git_blob_sha: str = "",
    commit_ts: int = 0,
    git_status: str = "",
) -> None:
    if len(data) > _HISTORY_MAX_FILE_BYTES:
        bundle.exclusions.append(
            HistoryExclusion(path=rel, origin=origin, reason="oversized", detail=str(len(data)))
        )
        return
    digest = _sha256(data)
    if bundle.secret_digests is None:
        bundle.secret_digests = set()
    if digest in bundle.secret_digests:
        bundle.exclusions.append(
            HistoryExclusion(path=rel, origin=origin, reason="secret_content", detail="redacted")
        )
        return
    if digest not in bundle.blobs:
        if _has_secret_content(data):
            bundle.secret_digests.add(digest)
            bundle.exclusions.append(
                HistoryExclusion(
                    path=rel, origin=origin, reason="secret_content", detail="redacted"
                )
            )
            return
        bundle.blobs[digest] = data
        bundle.blob_records[digest] = _make_blob_record(rel, data, digest)
    bundle.occurrences.append(
        HistoryOccurrence(
            sha256=digest,
            path=rel,
            source_kind=source_kind,
            origin=origin,
            commit_sha=commit_sha,
            parent_commit_sha=parent_commit_sha,
            git_blob_sha=git_blob_sha,
            old_git_blob_sha=old_git_blob_sha,
            commit_ts=commit_ts,
            git_status=git_status,
            is_current=is_current,
        )
    )


def _is_excluded_path(bundle: InventoryBundle, rel: str, origin: str) -> bool:
    reason = _is_forbidden_path(rel)
    if reason is not None:
        bundle.exclusions.append(HistoryExclusion(path=rel, origin=origin, reason=reason))
        return True
    return False


def _scan_dir(
    bundle: InventoryBundle, root: Path, *, source_kind: str, label: str, cur: bool
) -> None:
    docs_dir = root / "docs"
    if not docs_dir.is_dir():
        return
    for item in sorted(docs_dir.rglob("*")):
        rel = item.relative_to(root).as_posix()
        origin = f"{label}:{rel}"
        if item.is_symlink():
            bundle.exclusions.append(HistoryExclusion(path=rel, origin=origin, reason="symlink"))
            continue
        if not item.is_file() or _is_excluded_path(bundle, rel, origin):
            continue
        if item.suffix.lower() not in HISTORY_SUFFIXES:
            continue
        try:
            data = item.read_bytes()
        except OSError as exc:
            bundle.exclusions.append(
                HistoryExclusion(path=rel, origin=origin, reason="unreadable", detail=str(exc))
            )
            continue
        _register_content(
            bundle, rel=rel, data=data, source_kind=source_kind, origin=origin, is_current=cur
        )


def _scan_archives(bundle: InventoryBundle, archives: list[Path] | None) -> None:
    for raw_path in sorted(archives or [], key=str):
        arch = Path(raw_path)
        if not arch.exists():
            bundle.exclusions.append(
                HistoryExclusion(
                    path=str(arch), origin=f"archive:{arch.name}", reason="archive_unavailable"
                )
            )
            continue
        if arch.is_dir():
            _scan_dir(bundle, arch, source_kind="archive", label=f"archive:{arch.name}", cur=False)
            continue
        if arch.suffix.lower() != ".zip":
            bundle.exclusions.append(
                HistoryExclusion(
                    path=str(arch), origin=f"archive:{arch.name}", reason="archive_unsupported"
                )
            )
            continue
        _scan_zip_file(bundle, arch)


def _scan_zip_file(bundle: InventoryBundle, arch: Path) -> None:
    try:
        with zipfile.ZipFile(arch, "r") as zf:
            for info in sorted(zf.infolist(), key=lambda i: i.filename):
                if info.is_dir():
                    continue
                rel = info.filename.lstrip("/")
                origin = f"archive:{arch.name}:{rel}"
                if _is_excluded_path(bundle, rel, origin):
                    continue
                if Path(rel).suffix.lower() not in HISTORY_SUFFIXES:
                    continue
                if info.file_size > _HISTORY_MAX_FILE_BYTES:
                    bundle.exclusions.append(
                        HistoryExclusion(
                            path=rel,
                            origin=origin,
                            reason="oversized",
                            detail=str(info.file_size),
                        )
                    )
                    continue
                _register_content(
                    bundle,
                    rel=rel,
                    data=zf.read(info),
                    source_kind="archive",
                    origin=origin,
                    is_current=False,
                )
    except (OSError, zipfile.BadZipFile) as exc:
        bundle.exclusions.append(
            HistoryExclusion(
                path=str(arch),
                origin=f"archive:{arch.name}",
                reason="archive_unreadable",
                detail=type(exc).__name__,
            )
        )


def _batch_cat_file(
    repo_root: Path, blob_shas: list[str]
) -> tuple[dict[str, bytes], dict[str, int], set[str]]:
    blobs: dict[str, bytes] = {}
    oversized: dict[str, int] = {}
    missing: set[str] = set()
    unique = sorted(s for s in set(blob_shas) if s and set(s) != {"0"})
    for start in range(0, len(unique), _BATCH_CHUNK_SIZE):
        chunk = unique[start : start + _BATCH_CHUNK_SIZE]
        payload = ("\n".join(chunk) + "\n").encode("ascii")
        raw = _git_bytes(repo_root, "cat-file", "--batch", input_bytes=payload)
        if not raw:
            missing.update(chunk)
            continue
        _parse_cat_batch_output(raw, blobs, oversized, missing)
    return blobs, oversized, missing


def _parse_cat_batch_output(
    raw: bytes, blobs: dict[str, bytes], oversized: dict[str, int], missing: set[str]
) -> None:
    view = memoryview(raw)
    offset = 0
    end = len(raw)
    while offset < end:
        newline_at = raw.find(b"\n", offset)
        if newline_at < 0:
            return
        fields = bytes(view[offset:newline_at]).decode("ascii", errors="replace").split()
        offset = newline_at + 1
        if len(fields) >= 2 and fields[1] == "missing":
            missing.add(fields[0])
            continue
        if len(fields) < 3 or fields[1] != "blob":
            continue
        sha, size = fields[0], int(fields[2])
        if size <= _HISTORY_MAX_FILE_BYTES:
            blobs[sha] = bytes(view[offset : offset + size])
        else:
            oversized[sha] = size
        offset += size + 1


def _scan_branches(bundle: InventoryBundle, repo_root: Path) -> None:
    refs: list[tuple[str, str, str]] = []
    blob_shas: list[str] = []
    for branch in _list_branches(repo_root):
        raw = _git_bytes(repo_root, "ls-tree", "-rz", "--full-tree", branch, "--", "docs")
        if not raw:
            continue
        for entry in raw.split(b"\0"):
            parsed = _parse_ls_tree(bundle, branch, entry)
            if parsed is None:
                continue
            rel, sha = parsed
            refs.append((branch, rel, sha))
            blob_shas.append(sha)
    blobs, oversized, missing = _batch_cat_file(repo_root, blob_shas)
    for branch, rel, sha in refs:
        origin = f"branch:{branch}:{rel}"
        if sha in oversized:
            bundle.exclusions.append(
                HistoryExclusion(
                    path=rel, origin=origin, reason="oversized", detail=str(oversized[sha])
                )
            )
            continue
        if sha in missing or sha not in blobs:
            bundle.exclusions.append(
                HistoryExclusion(
                    path=rel, origin=origin, reason="git_object_unreadable", detail=sha
                )
            )
            continue
        _register_content(
            bundle,
            rel=rel,
            data=blobs[sha],
            source_kind="branch",
            origin=origin,
            git_blob_sha=sha,
            is_current=False,
        )


def _parse_ls_tree(bundle: InventoryBundle, branch: str, entry: bytes) -> tuple[str, str] | None:
    if not entry or b"\t" not in entry:
        return None
    meta, path_b = entry.split(b"\t", 1)
    parts = meta.decode("ascii", errors="replace").split()
    if len(parts) != 3:
        return None
    mode, obj_type, sha = parts
    rel = path_b.decode("utf-8", errors="replace")
    origin = f"branch:{branch}:{rel}"
    if mode == "120000":
        bundle.exclusions.append(HistoryExclusion(path=rel, origin=origin, reason="symlink"))
        return None
    if obj_type != "blob":
        return None
    if _is_excluded_path(bundle, rel, origin):
        return None
    if Path(rel).suffix.lower() not in HISTORY_SUFFIXES:
        return None
    return rel, sha


def _parse_git_log_raw(raw: bytes) -> tuple[list[_RawGitEntry], list[HistoryExclusion]]:
    tokens = raw.split(b"\0")
    entries: list[_RawGitEntry] = []
    exclusions: list[HistoryExclusion] = []
    idx = 0
    header: _CommitHeader | None = None
    while idx < len(tokens):
        tok = tokens[idx].lstrip(b"\r\n")
        if tok.endswith(_COMMIT_MARK.encode("ascii")) and idx + 3 < len(tokens):
            csha = tokens[idx + 1].decode("ascii", errors="replace")
            parents = tokens[idx + 2].decode("ascii", errors="replace").split()
            cts_raw = tokens[idx + 3].decode("ascii", errors="replace").strip()
            header = _CommitHeader(csha, parents[0] if parents else "", int(cts_raw or "0"))
            idx += 4
            continue
        if tok.startswith(b":") and header is not None and idx + 1 < len(tokens):
            pcount = len(tok) - len(tok.lstrip(b":"))
            meta = tok[pcount:].decode("ascii", errors="replace").split()
            rel = tokens[idx + 1].decode("utf-8", errors="replace")
            idx += 2
            _collect_raw_entry(header, pcount, meta, rel, entries, exclusions)
            continue
        idx += 1
    return entries, exclusions


def _collect_raw_entry(
    header: _CommitHeader,
    pcount: int,
    meta: list[str],
    rel: str,
    entries: list[_RawGitEntry],
    exclusions: list[HistoryExclusion],
) -> None:
    if pcount == 1:
        if len(meta) < 5:
            return
        new_mode, old_sha, new_sha, status = meta[1], meta[2], meta[3], meta[4]
        clean_old = "" if set(old_sha) == {"0"} else old_sha
    else:
        if len(meta) < 2 * pcount + 3:
            return
        new_mode = meta[pcount]
        new_sha = meta[2 * pcount + 1]
        status = meta[2 * pcount + 2]
        clean_old = ""
    if status.startswith("D"):
        return
    origin = f"git:{header.commit_sha[:12]}:{rel}"
    if new_mode == "120000":
        exclusions.append(HistoryExclusion(path=rel, origin=origin, reason="symlink"))
        return
    reason = _is_forbidden_path(rel)
    if reason is not None:
        exclusions.append(HistoryExclusion(path=rel, origin=origin, reason=reason))
        return
    if Path(rel).suffix.lower() not in HISTORY_SUFFIXES or set(new_sha) == {"0"}:
        return
    entries.append(_RawGitEntry(header, rel, clean_old, new_sha, status, origin))


def _scan_git_history(bundle: InventoryBundle, repo_root: Path) -> None:
    raw = _git_bytes(
        repo_root,
        "log",
        "--all",
        "--raw",
        "-c",
        "-z",
        "--no-abbrev",
        "--no-renames",
        f"--pretty=format:{_COMMIT_MARK}%x00%H%x00%P%x00%ct%x00",
        "--",
        "docs",
    )
    if raw is None:
        bundle.exclusions.append(
            HistoryExclusion(path="docs", origin="git:log", reason="git_log_failed")
        )
        return
    if not raw:
        return
    entries, exclusions = _parse_git_log_raw(raw)
    bundle.exclusions.extend(exclusions)
    blobs, oversized, missing = _batch_cat_file(repo_root, [entry.new_sha for entry in entries])
    for entry in entries:
        if entry.new_sha in oversized:
            bundle.exclusions.append(
                HistoryExclusion(
                    path=entry.rel,
                    origin=entry.origin,
                    reason="oversized",
                    detail=str(oversized[entry.new_sha]),
                )
            )
            continue
        data = blobs.get(entry.new_sha)
        if data is None or entry.new_sha in missing:
            bundle.exclusions.append(
                HistoryExclusion(
                    path=entry.rel,
                    origin=entry.origin,
                    reason="git_object_unreadable",
                    detail=entry.new_sha,
                )
            )
            continue
        _register_content(
            bundle,
            rel=entry.rel,
            data=data,
            source_kind="git_history",
            origin=entry.origin,
            commit_sha=entry.header.commit_sha,
            parent_commit_sha=entry.header.parent_sha,
            git_blob_sha=entry.new_sha,
            old_git_blob_sha=entry.old_sha,
            commit_ts=entry.header.commit_ts,
            git_status=entry.status,
            is_current=False,
        )


def _assign_versions(occurrences: list[HistoryOccurrence]) -> list[HistoryOccurrence]:
    """Привязывает версии и предшественников ТОЛЬКО по настоящему git old_sha."""
    blob_to_sha256: dict[str, str] = {}
    for occ in occurrences:
        if occ.git_blob_sha:
            blob_to_sha256.setdefault(occ.git_blob_sha, occ.sha256)

    by_path: dict[str, list[HistoryOccurrence]] = defaultdict(list)
    for occ in occurrences:
        by_path[occ.path].append(occ)

    updated: list[HistoryOccurrence] = []
    for path in sorted(by_path):
        items = sorted(
            by_path[path],
            key=lambda o: (1 if o.is_current else 0, o.commit_ts, o.source_kind, o.origin),
        )
        sha_to_ver: dict[str, int] = {}
        for occ in items:
            if occ.sha256 not in sha_to_ver:
                sha_to_ver[occ.sha256] = len(sha_to_ver) + 1
            pred = ""
            if occ.old_git_blob_sha:
                candidate = blob_to_sha256.get(occ.old_git_blob_sha, "")
                if candidate and candidate != occ.sha256:
                    pred = candidate
            updated.append(
                occ.model_copy(
                    update={
                        "version_num": sha_to_ver[occ.sha256],
                        "predecessor_sha256": pred,
                    }
                )
            )
    return updated


def load_pilot_hashes(pilot_path: Path | None) -> set[str] | None:
    if pilot_path is None:
        return None
    hashes: set[str] = set()
    for line in pilot_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        first = stripped.split()[0].lower()
        if len(first) == 64 and all(ch in "0123456789abcdef" for ch in first):
            hashes.add(first)
    return hashes


def collect_history_inventory(
    repo_root: Path,
    archives: list[Path] | None = None,
    *,
    include_history: bool = True,
    include_branches: bool = True,
) -> InventoryBundle:
    """Собирает единый защищённый перечень docs из деревьев, веток, архивов и истории Git."""
    primary = repo_root.resolve()
    bundle = InventoryBundle(blobs={}, blob_records={}, occurrences=[], exclusions=[])
    for wt in _list_worktrees(primary):
        is_primary = wt == primary
        _scan_dir(
            bundle,
            wt,
            source_kind="worktree",
            label=_worktree_label(wt, primary),
            cur=is_primary,
        )
    _scan_archives(bundle, archives)
    if include_branches:
        _scan_branches(bundle, primary)
    if include_history:
        _scan_git_history(bundle, primary)
    bundle.occurrences = _assign_versions(bundle.occurrences)
    return bundle
