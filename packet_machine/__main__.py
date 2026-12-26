"""Process a case or trace per line. Inputs are JSON Lines, never executable code."""

import argparse
from contextlib import nullcontext
import json
import sys

from .core import loads, replay
from .lookup import OPERATORS, lookup, verify_lookup


def _read(path):
    return nullcontext(sys.stdin) if path == "-" else open(path, encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="packet-machine", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("lookup", help="emit one trace per lookup case")
    build.add_argument("source", nargs="?", default="-")
    build.add_argument("--serial", action="store_true", help="finish one query at a time")
    check = commands.add_parser("verify", help="replay traces and optionally check lookup inputs")
    check.add_argument("source", nargs="?", default="-")
    check.add_argument("--case", help="trusted cases, one per trace, in order")
    args = parser.parse_args(argv)
    count = 0
    try:
        with _read(args.source) as source:
            if args.command == "lookup":
                for line in source:
                    case = loads(line)
                    text = lookup(case, serial=args.serial).dumps()
                    verify_lookup(case, text)
                    print(text)
                    count += 1
            elif args.case is not None:
                if args.case == args.source:
                    raise ValueError("Supply independent cases and traces")
                with _read(args.case) as cases:
                    for line, case in zip(source, cases, strict=True):
                        answers = verify_lookup(loads(case), line)
                        print(json.dumps({"answers": answers}))
                        count += 1
            else:
                for line in source:
                    trace = replay(line, operators=OPERATORS)
                    print(json.dumps({"replayed": trace.digest}))
                    count += 1
        if not count:
            raise ValueError("Empty input")
    except (ValueError, OSError, RecursionError) as exc:
        parser.exit(1, f"Record {count + 1} failed. {exc}\n")


if __name__ == "__main__":
    main()
