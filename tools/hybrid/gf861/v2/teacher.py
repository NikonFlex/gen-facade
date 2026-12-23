"""One subscription-backed, ephemeral text completion with no repository visibility."""

import ctypes
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

MODEL = "gpt-6.3-astra"
LIBC = ctypes.CDLL(None, use_errno=True)
READ_FILE = 4
READ_DIR = 8


class Beneath(ctypes.Structure):
    _pack_ = 1
    _fields_ = (("access", ctypes.c_uint64), ("fd", ctypes.c_int))


def check(value):
    if value < 0:
        raise OSError(ctypes.get_errno(), "Landlock")
    return value


def allow(rules, path):
    fd = os.open(path, os.O_PATH | os.O_CLOEXEC)
    access = READ_FILE | READ_DIR if path.is_dir() else READ_FILE
    check(LIBC.syscall(445, rules, 1, ctypes.byref(Beneath(access, fd)), 0))
    os.close(fd)


def confine():
    mask = ctypes.c_uint64(READ_FILE | READ_DIR)
    rules = check(LIBC.syscall(444, ctypes.byref(mask), 8, 0))
    home = Path.home() / ".codex"
    for path in (
        Path.cwd(),
        Path("/usr"),
        Path("/etc"),
        Path("/etc/resolv.conf").resolve(),
        Path("/proc/self"),
        Path("/sys"),
        Path("/proc/meminfo"),
        Path("/proc/cpuinfo"),
        Path.cwd().parent / "client",
        Path("/dev/null"),
        Path("/dev/urandom"),
        home / "packages",
        home / "auth.json",
        home / "models_cache.json",
    ):
        if path.exists():
            allow(rules, path)
    check(LIBC.prctl(38, 1, 0, 0, 0))
    check(LIBC.syscall(446, rules, 0))
    os.close(rules)


def environment():
    return {"HOME": os.environ["HOME"], "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}


def extract(payload):
    messages = []
    usage = None
    for line in payload.splitlines():
        event = json.loads(line)
        if "item" in event:
            item = event["item"]
            if item["type"] not in {"agent_message", "reasoning"}:
                raise ValueError(f"Forbidden event {item['type']}")
            if event["type"] == "item.completed" and item["type"] == "agent_message":
                messages.append(item["text"])
        if event["type"] == "turn.completed":
            usage = event["usage"]
    if len(messages) != 1 or usage is None:
        raise ValueError("No unique final response")
    return {"text": messages[0], "usage": usage, "model": MODEL}


def command():
    binary = Path(shutil.which("codex")).resolve()
    args = [
        str(binary),
        "exec",
        "--ignore-user-config",
        "--ephemeral",
        "--skip-git-repo-check",
        "--json",
        "--sandbox",
        "read-only",
        "-m",
        MODEL,
        "-c",
        'model_reasoning_effort="low"',
        "-c",
        'web_search="disabled"',
        "-c",
        "project_doc_max_bytes=0",
    ]
    for feature in (
        "shell_tool",
        "unified_exec",
        "apps",
        "plugins",
        "multi_agent",
        "shell_snapshot",
        "in_app_browser",
        "memories",
    ):
        args.extend(["--disable", feature])
    return [*args, "-"]


def complete(prompt):
    with tempfile.TemporaryDirectory(prefix="gf861-") as root:
        cwd = Path(root) / "work"
        client = Path(root) / "client"
        cwd.mkdir()
        client.mkdir()
        (client / "auth.json").symlink_to(Path.home() / ".codex/auth.json")
        result = subprocess.run(  # noqa: S603 - fixed executable, no shell
            command(),
            input=prompt,
            cwd=cwd,
            env={**environment(), "CODEX_HOME": str(client), "TMPDIR": str(client)},
            preexec_fn=confine,
            capture_output=True,
            timeout=300,
            text=True,
        )
    if result.returncode:
        raise RuntimeError(
            f"CLI {result.returncode}: {result.stderr[-500:]} {result.stdout[-300:]}"
        )
    return extract(result.stdout)


if __name__ == "__main__":
    print(json.dumps(complete(sys.stdin.read()), ensure_ascii=False))
