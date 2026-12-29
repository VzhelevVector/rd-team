import argparse
import json
import os
import sys

from . import hook


def build_parser():
    parser = argparse.ArgumentParser(prog="rdteam")
    commands = parser.add_subparsers(dest="command", required=True)
    hook_parser = commands.add_parser("hook", help="called by the CLI, not by people")
    hook_parser.add_argument("event", choices=["session-start"])
    return parser


def read_payload(stream):
    try:
        return json.loads(stream.read() or "{}")
    except ValueError:
        return {}


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    if args.command == "hook":
        text = hook.session_start(os.environ, read_payload(sys.stdin))
        if text:
            print(text)
    return 0
