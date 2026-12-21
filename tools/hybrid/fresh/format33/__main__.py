"""Проверка формата 3.3, измерение и локальный редактор."""

import argparse
import json
import sys
from pathlib import Path

from tools.hybrid.fresh.format33 import codec, measure, wire


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("command", choices=["to-yaml", "from-yaml", "survey", "serve"])
    cli.add_argument("--kind", choices=[*codec.SCHEMAS, "G1"])
    cli.add_argument("--pilot", type=Path, default=measure.PILOT)
    cli.add_argument("--gallery", type=Path, default=measure.GALLERY)
    cli.add_argument("--tokenizer", type=Path, default=measure.TOKENIZER)
    cli.add_argument("--port", type=int, default=8838)
    args = cli.parse_args()
    try:
        if args.command == "survey":
            result = measure.survey(args.pilot, args.gallery, args.tokenizer)
            print(json.dumps(result, ensure_ascii=False, indent=2))
        elif args.command == "serve":
            from tools.hybrid.fresh.format33 import server

            server.serve(
                args.port,
                server.examples(args.pilot, args.gallery),
                measure.counter(args.tokenizer),
            )
        elif not args.kind:
            cli.error("Требуется --kind")
        elif args.command == "to-yaml":
            print(
                codec.render_yaml(
                    args.kind, codec.parse(args.kind, sys.stdin.read(wire.MAX_BYTES + 1))
                )
            )
        else:
            print(
                codec.compact(
                    args.kind, codec.read_yaml(args.kind, sys.stdin.read(wire.MAX_BYTES + 1))
                )
            )
    except (ValueError, OSError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
