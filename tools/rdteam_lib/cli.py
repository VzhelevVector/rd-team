"""The rdteam commands. Each one gets everything from outside through Context, so tests can replace it."""
import argparse
import json
import os
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from . import budget, hook, setup
from .errors import Refused
from .locks import team_home
from .system import System

EXIT_REFUSED = 2


@dataclass
class Context:
    system: object
    cwd: Path
    home: Path
    env: dict
    out: Callable[[str], None] = print


def human_only(ctx, action):
    if ctx.env.get("RDTEAM_ROLE"):
        raise Refused(f"Only the human may {action}.")


def cmd_hook(args, ctx):
    text = hook.session_start(ctx.env, read_payload(sys.stdin))
    if text:
        ctx.out(text)


def cmd_init(args, ctx):
    project, created = setup.init(ctx.cwd, ctx.system, vcs=args.vcs, sdd_dir=args.sdd_dir, build=args.build,
                                  test=args.test, vectorworks_roles=args.vectorworks_role)
    path = project.team_dir / "team.json"
    ctx.out(f"Created {path}" if created else f"{path} already exists and was not changed.")
    ctx.out(f"Project: {project.config['project']} ({project.config['vcs']}), documents in {project.sdd_dir}")
    if not project.config["test"]:
        ctx.out("No test command yet: add it to \"test\" in team.json, the quality gate needs it.")
    if setup.context_tools_enabled(ctx.env) is False:
        ctx.out("Copilot sessions cannot measure their context yet. Turn it on with: "
                "/settings contextManagementTools on")


def cmd_budget(args, ctx):
    if args.stop_at is not None:
        human_only(ctx, "change the budget")
        budget.set_stop(ctx.home, args.stop_at)
    ctx.out(budget.read_status(ctx.system, ctx.home).line())


def build_parser():
    parser = argparse.ArgumentParser(prog="rdteam")
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name, function, help_text):
        command = commands.add_parser(name, help=help_text)
        command.set_defaults(function=function)
        return command

    hook_parser = add("hook", cmd_hook, "called by the CLI, not by people")
    hook_parser.add_argument("event", choices=["session-start"])

    init = add("init", cmd_init, "prepare this project for the team")
    init.add_argument("--vcs", choices=["git", "perforce"])
    init.add_argument("--sdd-dir", help="folder for specs, plans and goals")
    init.add_argument("--build", action="append", default=[], metavar="COMMAND")
    init.add_argument("--test", action="append", default=[], metavar="COMMAND")
    init.add_argument("--vectorworks-role", action="append", default=[], metavar="ROLE")

    budget_parser = add("budget", cmd_budget, "show the AI credits used this month")
    budget_parser.add_argument("--stop-at", type=int, metavar="CREDITS", help="change the limit (human only)")
    return parser


def read_payload(stream):
    try:
        return json.loads(stream.read() or "{}")
    except ValueError:
        return {}


def main(argv=None, ctx=None):
    if ctx is None:
        sys.stdout.reconfigure(encoding="utf-8")
        ctx = Context(system=System(), cwd=Path.cwd(), home=team_home(), env=dict(os.environ))
    args = build_parser().parse_args(argv)
    try:
        return args.function(args, ctx) or 0
    except Refused as refusal:
        ctx.out(str(refusal))
        return EXIT_REFUSED
