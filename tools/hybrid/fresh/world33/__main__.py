"""Описание и проверка синтетических сцен, gf#855."""

import argparse
import json
import sys
from pathlib import Path

from tools.hybrid.fresh.format33 import wire
from tools.hybrid.fresh.world33 import audit, description, server


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("command", choices=["serve", "survey", "render"])
    cli.add_argument("--site", type=Path, default=audit.SITE)
    cli.add_argument("--port", type=int, default=8840)
    cli.add_argument("--source", choices=["yaml", "project", "compact"], default="yaml")
    args = cli.parse_args()
    if args.command == "serve":
        server.serve(args.site, args.port)
        return
    if args.command == "render":
        kind, data = description.parse(args.source, sys.stdin.read(wire.MAX_BYTES + 1))
        value = server.render(args.site, kind, data)
    else:
        value = audit.survey(args.site)
    print(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False))
    if value.get("failures"):
        sys.exit(1)


if __name__ == "__main__":
    main()
