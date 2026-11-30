from __future__ import annotations

import argparse
import asyncio
import json
import math
import sys
from dataclasses import asdict
from pathlib import Path
from tempfile import NamedTemporaryFile

from .core import compare, snapshot
from .live import capture


def read(path: str):
    return json.loads(sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8"))


def write(data, path: str | None):
    content = json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    if not path or path == "-":
        sys.stdout.write(content)
        return
    destination = Path(path)
    with NamedTemporaryFile(dir=destination.parent, delete=False) as temp:
        scratch = Path(temp.name)
    try:
        scratch.write_text(content, encoding="utf-8")
        scratch.replace(destination)
    finally:
        scratch.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compare MCP tool contracts")
    sub = parser.add_subparsers(dest="action", required=True)
    normal = sub.add_parser("snapshot", help="normalize a complete tools/list document")
    normal.add_argument("input")
    normal.add_argument("-o", "--output")
    live = sub.add_parser("capture", help="start a trusted stdio server and list its tools")
    live.add_argument("-o", "--output")
    live.add_argument("--timeout", type=float, default=30.0)
    live.add_argument("command", nargs=argparse.REMAINDER)
    diff = sub.add_parser("diff", help="compare a baseline to a candidate")
    diff.add_argument("before")
    diff.add_argument("after")
    diff.add_argument("--json", action="store_true")
    diff.add_argument("--fail-on", choices=["breaking", "review", "never"], default="breaking")
    args = parser.parse_args(argv)
    try:
        if args.action == "capture":
            command = args.command[1:] if args.command[:1] == ["--"] else args.command
            if not command or not math.isfinite(args.timeout) or args.timeout <= 0:
                raise ValueError("capture requires a command and a finite positive timeout")
            write(asyncio.run(capture(command, args.timeout)), args.output)
        elif args.action == "snapshot":
            write(snapshot(read(args.input)), args.output)
        else:
            changes = compare(read(args.before), read(args.after))
            if args.json:
                write([asdict(c) for c in changes], None)
            else:
                print(
                    "\n".join(f"{c.severity.upper()} {c.path} — {c.reason}" for c in changes)
                    or "Unchanged"
                )
            blocking = {"never": set(), "breaking": {"breaking"}, "review": {"breaking", "review"}}[
                args.fail_on
            ]
            return int(any(c.severity in blocking for c in changes))
    except (TypeError, ValueError, OSError, RecursionError, TimeoutError, RuntimeError) as error:
        print(f"mcp-contract-review: {error or type(error).__name__}", file=sys.stderr)
        return 2
    except Exception as error:
        if args.action != "capture":
            raise
        print(f"capture failed: {error}", file=sys.stderr)
        return 2
    return 0
