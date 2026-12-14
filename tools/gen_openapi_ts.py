"""Генерация контракта смотрелки без сервера. Без --write только сверяет файлы."""

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "genfacade/viewer/static/gen"

HEADER = """// @ts-check
// Сгенерировано tools/gen_openapi_ts.py --write
import { refusedFrom } from "/static/refusal.js";

/** @typedef {import("./openapi").paths} Paths */

export async function readJson(url, init = {}) {
  const res = await fetch(url, init);
  if (!res.ok) throw await refusedFrom(res);
  return res.json();
}
"""

REQUEST = r"""export function api(method, path, options = {}) {
  const { params, query, body, signal } = options;
  const url = path.replace(/\{(\w+)\}/g, (_, key) => encodeURIComponent(params[key]));
  const entries = query
    ? Object.entries(query)
        .filter(([, v]) => v !== undefined && v !== null)
        .map(([k, v]) => [k, String(v)])
    : [];
  const search = entries.length ? "?" + new URLSearchParams(entries) : "";
  const headers = body === undefined ? {} : { "Content-Type": "application/json" };
  return readJson(url + search, { method, signal, headers, body: JSON.stringify(body) });
}
"""


def overload(method: str, path: str, operation: dict) -> str:
    op = f'Paths["{path}"]["{method}"]'
    fields = ["signal?: AbortSignal"]
    required = False
    for kind, name in (("path", "params"), ("query", "query")):
        params = [p for p in operation.get("parameters", []) if p["in"] == kind]
        if params:
            needed = any(p.get("required") for p in params)
            required |= needed
            fields.append(f'{name}{"" if needed else "?"}: {op}["parameters"]["{kind}"]')
    if "requestBody" in operation:
        required = True
        fields.append(f'body: {op}["requestBody"]["content"]["application/json"]')
    arg = "options" if required else "[options]"
    return f"""
/** @overload
 * @param {{"{method.upper()}"}} method
 * @param {{"{path}"}} path
 * @param {{{{{", ".join(fields)}}}}} {arg}
 * @returns {{Promise<{op}["responses"][200]["content"]["application/json"]>}}
 */
"""


def client(schema: dict) -> str:
    signatures = [
        overload(method, path, operation)
        for path, methods in sorted(schema["paths"].items())
        for method, operation in sorted(methods.items())
        if "application/json" in operation["responses"]["200"].get("content", {})
    ]
    return HEADER + "".join(signatures) + REQUEST


def generate(folder: Path) -> dict[str, str]:
    sys.path.insert(0, str(ROOT))
    from genfacade import config
    from genfacade.viewer.app import create_app

    schema = create_app(config.load()).openapi()
    source = folder / "openapi.json"
    source.write_text(json.dumps(schema, sort_keys=True, ensure_ascii=False), encoding="utf-8")
    target = folder / "openapi.d.ts"
    cmd = ["npx", "-y", "openapi-typescript@7.13.0", str(source),
           "--default-non-nullable", "false", "-o", str(target)]
    subprocess.run(cmd, check=True)  # noqa: S603 — фиксированный npx, временные файлы
    return {target.name: target.read_text(encoding="utf-8"), "api.js": client(schema)}


def sync(folder: Path, expected: dict[str, str], write: bool) -> list[str]:
    stale = []
    for name, content in expected.items():
        path = folder / name
        if write:
            folder.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        elif not path.exists() or path.read_text(encoding="utf-8") != content:
            stale.append(name)
    return stale


def selftest() -> int:
    operation = {"responses": {"200": {"content": {"application/json": {}}}}}
    js = client({"paths": {"/example": {"get": operation}}})
    if 'Paths["/example"]["get"]' not in js:
        return 1
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        expected = {"api.js": js}
        sync(folder, expected, True)
        if sync(folder, expected, False):
            return 1
        (folder / "api.js").write_text("stale")
        return int(sync(folder, expected, False) != ["api.js"])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    with tempfile.TemporaryDirectory() as tmp:
        stale = sync(OUT, generate(Path(tmp)), args.write)
    if stale:
        print(f"Устарели {', '.join(stale)}. Запустите python3 tools/gen_openapi_ts.py --write")
    return int(bool(stale))


if __name__ == "__main__":
    sys.exit(main())
