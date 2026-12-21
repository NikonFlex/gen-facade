"""Render comparison cards from an assembled local GenFacade studio and verify real exports."""

import argparse
import base64
import json
import tempfile
from pathlib import Path

from tools.hybrid.fresh.verify21 import verify


def publish(results):
    for number, row in results.items():
        if row.get("info", [None])[0] != int(number) or int(number) not in row.get("check", {}).get(
            "ids", []
        ):
            raise ValueError(f"export {number}")
        if not row.get("changed"):
            raise ValueError(f"unchanged {number}")
    return list(results.values())


def build(page, out, ids):
    from playwright.sync_api import sync_playwright

    out.mkdir(parents=True, exist_ok=False)
    with sync_playwright() as pw, tempfile.TemporaryDirectory() as work:
        b = pw.chromium.launch(args=["--enable-unsafe-swiftshader"])
        p = b.new_page()
        p.on("pageerror", lambda e: print("ERROR", str(e)[:250], flush=True))
        path = Path(work) / "index.html"
        path.write_text(
            page.read_text().replace(
                "const showEditor21=",
                "window.check21={lib,generate,model,T,GLTFExporter,sheet,release,modes21};"
                "const showEditor21=",
            )
        )
        p.goto(path.as_uri())
        p.wait_for_function("window.check21 !== undefined")
        prefix = Path(work) / "case"
        results = {}
        for k in ids:
            try:
                with p.expect_download(timeout=30000) as ev:
                    h, svg, before, after, info, settings = p.evaluate(
                        (Path(__file__).with_suffix(".js")).read_text(), k
                    )
                for suffix, encoded in [("a", before), ("b", after)]:
                    (out / f"{k}-{suffix}.webp").write_bytes(base64.b64decode(encoded))
                ev.value.save_as(prefix.with_suffix(".glb"))
                ev.value.delete()
                prefix.with_suffix(".json").write_text(h)
                prefix.with_suffix(".settings").write_text(json.dumps(json.loads(h)["c"]))
                prefix.with_suffix(".svg").write_text(svg)
                results[k] = dict(
                    info=info, input=settings, check=verify(prefix), changed=before != after
                )
            except Exception as e:
                print(k, str(e)[:200], flush=True)
                results[k] = {"error": str(e)[:200]}
            (out / "checks.json").write_text(json.dumps(results))
        b.close()

    rows = publish(results)
    template = Path(__file__).with_suffix(".html").read_text()
    data = json.dumps(rows, ensure_ascii=False).replace("<", "\\u003c")
    (out / "index.html").write_text(template.replace("/*ROWS*/", data))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("page", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("ids", nargs="*", type=int)
    args = parser.parse_args()
    build(args.page, args.out, args.ids or range(1, 184))
