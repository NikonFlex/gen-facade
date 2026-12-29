"""MCP stdio JSON-RPC 2.0 сервер для research_memory (только stdlib)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError

from research_memory.generated.mcp_tools import (
    MCP_ARG_MODELS,
    MCP_TOOLS,
    ResearchMemoryContextArgs,
    ResearchMemoryFinishRunArgs,
    ResearchMemoryGapsArgs,
    ResearchMemoryPrecheckArgs,
    ResearchMemoryRecordReviewArgs,
    ResearchMemoryRegisterRunArgs,
    ResearchMemorySearchArgs,
)
from research_memory.service import MemoryService
from research_memory.state import MemoryRefusal


class JsonRpcRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")

    jsonrpc: str = "2.0"
    id: int | str | None = None
    method: str
    params: dict[str, Any] = {}


def _validate_tool_args(name: str, raw_args: object) -> BaseModel:
    model_cls = MCP_ARG_MODELS.get(name)
    if model_cls is None:
        raise ValueError(f"unknown tool: {name}")
    if not isinstance(raw_args, dict):
        raise ValueError(f"arguments for {name} must be an object")
    return model_cls.model_validate(raw_args)


def _dispatch_tool(svc: MemoryService, parsed_args: BaseModel) -> Any:
    if isinstance(parsed_args, ResearchMemorySearchArgs):
        hits = svc.search(
            parsed_args.query,
            limit=parsed_args.limit,
            mode=parsed_args.mode,
        )
        return {"hits": [hit.model_dump(mode="json") for hit in hits]}
    if isinstance(parsed_args, ResearchMemoryContextArgs):
        return {"context": svc.render_context(parsed_args.query, limit=parsed_args.limit)}
    if isinstance(parsed_args, ResearchMemoryRegisterRunArgs):
        run = svc.register_run(
            protocol=parsed_args.protocol.model_dump(exclude_none=True),
            executor=parsed_args.executor,
            worktree=parsed_args.worktree,
        )
        return run.model_dump(mode="json")
    if isinstance(parsed_args, ResearchMemoryFinishRunArgs):
        run = svc.finish_run(
            run_id=parsed_args.run_id,
            result=parsed_args.result.model_dump(exclude_none=True),
        )
        return run.model_dump(mode="json")
    if isinstance(parsed_args, ResearchMemoryGapsArgs):
        return svc.gap_map().model_dump(mode="json")
    if isinstance(parsed_args, ResearchMemoryPrecheckArgs):
        proto = (
            parsed_args.protocol.model_dump(exclude_none=True)
            if parsed_args.protocol is not None
            else None
        )
        chk = svc.precheck(
            query=parsed_args.query,
            protocol=proto,
            executor=parsed_args.executor,
            worktree=parsed_args.worktree,
            limit=parsed_args.limit,
        )
        return chk.model_dump(mode="json")
    if isinstance(parsed_args, ResearchMemoryRecordReviewArgs):
        rec = svc.record_review(
            title=parsed_args.title,
            body=parsed_args.body,
            source_path=parsed_args.source_path,
            locator=parsed_args.locator,
            quote=parsed_args.quote,
            applicability=parsed_args.applicability,
            revision_trigger=parsed_args.revision_trigger,
            limitations=parsed_args.limitations,
            topic=parsed_args.topic,
            evidence_scope=parsed_args.evidence_scope,
            check_id=parsed_args.check_id,
        )
        return rec.model_dump(mode="json")
    raise ValueError(f"unsupported args model: {type(parsed_args).__name__}")


def handle_request(svc: MemoryService, req: dict[str, Any]) -> dict[str, Any] | None:
    try:
        parsed = JsonRpcRequest.model_validate(req)
    except ValidationError as exc:
        return {
            "jsonrpc": "2.0",
            "id": req.get("id") if isinstance(req, dict) else None,
            "error": {"code": -32600, "message": f"invalid request: {exc}"},
        }
    req_id = parsed.id
    method = parsed.method
    params = parsed.params
    if method.startswith("notifications/"):
        return None
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "serverInfo": {"name": "research-memory", "version": "0.1.0"},
                "capabilities": {"tools": {}},
            },
        }
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": MCP_TOOLS}}
    if method == "tools/call":
        try:
            tool_name = params["name"]
            if not isinstance(tool_name, str) or not tool_name:
                raise ValueError("tool name must be a non-empty string")
            raw_args = params.get("arguments")
            if raw_args is None:
                raw_args = {}
            parsed_args = _validate_tool_args(tool_name, raw_args)
            data = _dispatch_tool(svc, parsed_args)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}],
                },
            }
        except MemoryRefusal as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {
                    "code": -32001,
                    "message": exc.message,
                    "data": {"code": exc.code.value, "details": exc.details},
                },
            }
        except (KeyError, TypeError, ValueError, ValidationError) as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32602, "message": f"invalid params: {exc}"},
            }
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"unknown method: {method}"},
    }


def serve_stdio(*, repo_root: Path, state_dir: Path | None = None) -> int:
    svc = MemoryService(repo_root=repo_root, state_dir=state_dir)
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError as exc:
            err = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"parse error: {exc}"},
            }
            sys.stdout.write(json.dumps(err, ensure_ascii=False) + "\n")
            sys.stdout.flush()
            continue
        if not isinstance(req, dict):
            continue
        response = handle_request(svc, req)
        if response is None:
            continue
        sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
        sys.stdout.flush()
    return 0
