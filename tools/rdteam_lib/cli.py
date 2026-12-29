"""The rdteam commands. Each one gets everything from outside through Context, so tests can replace it."""
import argparse
import json
import os
import signal
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from . import budget, hook, roles, setup
from .config import find_project
from .errors import Refused
from .files import read_text
from .lifecycle import HOST, Lifecycle
from .locks import team_home
from .system import System

EXIT_REFUSED = 2
STOP_TIMEOUT_SECONDS = 300


@dataclass
class Context:
    system: object
    cwd: Path
    home: Path
    env: dict
    out: Callable[[str], None] = print

    @property
    def role(self):
        """The role of the team session that calls us; None for the human and for Product, the human's chat."""
        return self.env.get("RDTEAM_ROLE")

    @property
    def run_id(self):
        if not self.env.get("RDTEAM_RUN"):
            raise Refused("Only a session that rd-team started can do this.")
        return self.env["RDTEAM_RUN"]

    def team(self):
        project = find_project(self.env.get("RDTEAM_PROJECT") or self.cwd)
        if not project:
            raise Refused(f"There is no team in {self.cwd} yet. Run 'rdteam init' first.")
        return Lifecycle(project, self.system, self.home)


def human_only(ctx, action):
    if ctx.role:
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


def cmd_start(args, ctx):
    if args.budget_unknown_ok:
        human_only(ctx, "start without knowing the budget")
    team = ctx.team()
    lead, opened = team.start(args.budget_unknown_ok)
    is_product = team.register_product()
    ctx.out(f"Lead started in a new tab (session {lead['id']})." if opened else
            "The team already runs in this project. Nothing was opened.")
    ctx.out("This chat is Product now." if is_product else "This chat is not Product; another chat is, or none.")
    for line in team.status_lines():
        ctx.out(line)


def cmd_status(args, ctx):
    for line in ctx.team().status_lines():
        ctx.out(line)


def cmd_stop(args, ctx):
    team = ctx.team()
    if args.now:
        team.stop_now()
        ctx.out("All team sessions are closed.")
        return 0
    working = team.stop(args.timeout)
    if working:
        ctx.out(f"Still finishing: {', '.join(working)}. Run 'rdteam stop' again to wait longer, "
                "or 'rdteam stop --now' to end them without a handoff.")
        return 1
    ctx.out("The team has stopped. 'rdteam start' continues from the handoffs.")
    return 0


def cmd_pause(args, ctx):
    ctx.team().pause()
    ctx.out("Paused. Every role finishes its current step. 'rdteam resume' continues.")


def cmd_resume(args, ctx):
    ctx.team().resume()
    ctx.out("The team continues.")


def cmd_session(args, ctx):
    # Ctrl+C belongs to the CLI in this terminal; this process has to stay and record how the session ends.
    signal.signal(signal.SIGINT, lambda *_: None)
    return ctx.team().run_session(args.run_id, ctx.env)


def cmd_run_role(args, ctx):
    team = ctx.team()
    roles.check_known([args.role], "run-role")
    role = roles.load_roles()[args.role]
    if role["launch"] != "headless":
        raise Refused(f"{args.role} is not a headless role.")
    if not role["core"] and args.role not in team.project.config["on_demand_roles"]:
        raise Refused(f"{args.role} is not enabled in \"on_demand_roles\" of team.json.")
    team.check_not_paused()
    credits = team.check_can_start(args.role)
    warning = roles.family_warning(args.role, HOST, team.project.config["models"])
    if warning:
        ctx.out(warning)
    brief = read_text(args.brief[1:]) if args.brief.startswith("@") else args.brief
    rec = team.create_session(args.role, brief, credits, cwd=args.cwd, task=args.task)
    code = team.run_session(rec["id"], ctx.env)
    report = team.report_path(rec["id"])
    ctx.out(f"{args.role} ended with exit code {code}. Report ({report}):")
    ctx.out(read_text(report).strip())
    return code


def cmd_handoff(args, ctx):
    team, run_id = ctx.team(), ctx.run_id
    path = team.memory.save_handoff(ctx.role, args.file, ctx.system.now())
    team.records.update(run_id, handoff=str(path))
    ctx.out(f"Handoff saved: {path}")


def cmd_leave(args, ctx):
    ctx.team().leave(ctx.run_id)
    ctx.out("This session closes in a few seconds. Do nothing more.")


def build_parser():
    parser = argparse.ArgumentParser(prog="rdteam")
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name, function, help_text):
        command = commands.add_parser(name, help=help_text)
        command.set_defaults(function=function)
        return command

    init = add("init", cmd_init, "prepare this project for the team")
    init.add_argument("--vcs", choices=["git", "perforce"])
    init.add_argument("--sdd-dir", help="folder for specs, plans and goals")
    init.add_argument("--build", action="append", default=[], metavar="COMMAND")
    init.add_argument("--test", action="append", default=[], metavar="COMMAND")
    init.add_argument("--vectorworks-role", action="append", default=[], metavar="ROLE")

    start = add("start", cmd_start, "open Lead and make this chat Product")
    start.add_argument("--budget-unknown-ok", action="store_true", help="start although the credits cannot be read")
    add("status", cmd_status, "what runs, what waits for you, the budget")
    stop = add("stop", cmd_stop, "let every role finish its step and write a handoff")
    stop.add_argument("--now", action="store_true", help="end all team sessions at once")
    stop.add_argument("--timeout", type=int, default=STOP_TIMEOUT_SECONDS, metavar="SECONDS")
    add("pause", cmd_pause, "finish the current step, then wait")
    add("resume", cmd_resume, "continue after a pause")
    budget_parser = add("budget", cmd_budget, "show the AI credits used this month")
    budget_parser.add_argument("--stop-at", type=int, metavar="CREDITS", help="change the limit (human only)")

    run_role = add("run-role", cmd_run_role, "for Lead: run a headless role and print its report")
    run_role.add_argument("role")
    run_role.add_argument("--brief", required=True, help="the task, or @file")
    run_role.add_argument("--task", help="task id")
    run_role.add_argument("--cwd", help="folder to work in, for example a worktree")
    handoff = add("handoff", cmd_handoff, "for roles: check and store a handoff")
    handoff.add_argument("file")
    add("leave", cmd_leave, "for Lead: close this session after the handoff")
    session = add("session", cmd_session, "internal: runs inside a new tab")
    session.add_argument("run_id")
    hook_parser = add("hook", cmd_hook, "internal: called by the CLI")
    hook_parser.add_argument("event", choices=["session-start"])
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
        code = args.function(args, ctx) or 0
        if ctx.role and args.command not in ("hook", "session", "leave"):
            signal_text = ctx.team().signal(ctx.role)
            if signal_text:
                ctx.out(signal_text)
        return code
    except Refused as refusal:
        ctx.out(str(refusal))
        return EXIT_REFUSED
