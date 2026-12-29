"""The rdteam commands. Each one gets everything from outside through Context, so tests can replace it."""
import argparse
import json
import os
import signal
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from . import budget, hook, hosts, metrics, process, roles, setup
from .config import find_project
from .errors import Refused
from .files import read_text
from .lifecycle import CLI_NAMES, Lifecycle
from .locks import team_home
from .mailbox import format_message
from .system import System

EXIT_REFUSED = 2
STOP_TIMEOUT_SECONDS = 300
WAIT_POLL_SECONDS = 2
CLEANUP_DAYS = 7
ROLE_COMMANDS = "Used by the roles themselves"
COMMANDS = {
    "Every day": ["start", "status", "stop", "pause", "resume"],
    "Talk to the team": ["send", "inbox", "questions", "answer", "advise", "ask"],
    "Settings and care": ["init", "auto-merge", "budget", "metrics", "add-rule", "cleanup", "help"],
    ROLE_COMMANDS: ["run-role", "task", "gate", "accept-flag", "review", "merge", "cl-description", "worktree",
                    "ask-human", "wait", "handoff", "context", "refresh", "leave"],
    None: ["session", "hook"],
}
GROUPS = {name: group for group, names in COMMANDS.items() for name in names}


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
        host = hosts.current(project.config["host"], self.env, self.system.which)
        return Lifecycle(project, self.system, self.home, host)

    def task(self, args):
        return args.task or self.env.get("RDTEAM_TASK") or None


def text_argument(value):
    """Long texts come from a file: @path."""
    return read_text(value[1:]) if value.startswith("@") else value


def human_only(ctx, action):
    if ctx.role:
        raise Refused(f"Only the human may {action}.")


def cmd_menu(args, ctx):
    project = find_project(ctx.env.get("RDTEAM_PROJECT") or ctx.cwd)
    lines = ctx.team().status_lines() if project else ["There is no team in this folder yet: init prepares it."]
    for line in lines:
        ctx.out(line)
    ctx.out("Common commands: start | stop | pause | resume | status | ask | advise | init | cleanup | help")


def cmd_help(args, ctx):
    texts = {action.dest: action.help for action in args.commands._choices_actions}
    for group, names in COMMANDS.items():
        if group:
            ctx.out(f"{group}:")
            for name in names:
                ctx.out(f"  {name:<15} {texts[name]}")
    ctx.out("Roles:")
    for name, role in roles.load_roles().items():
        ctx.out(f"  {name:<15} {role['job']}{'' if role['core'] else ' (only when needed)'}")
    ctx.out("Details of a command: rdteam <command> --help")


def cmd_advise(args, ctx):
    args.role, args.brief, args.cwd = "advisor", args.text, None
    return cmd_run_role(args, ctx)


def cmd_ask(args, ctx):
    ctx.team().open_question_tab(ctx.env)
    ctx.out("A separate chat for questions is open. It does not belong to the team; close it when you like.")


def cmd_metrics(args, ctx):
    team = ctx.team()
    names = [args.task] if args.task else team.tasks.names()
    ctx.out("\n".join(metrics.format_metrics(team.metrics(name)) for name in names) or "No tasks yet.")


def cmd_add_rule(args, ctx):
    human_only(ctx, "change the rules of the team")
    if args.role != "all":
        roles.check_known([args.role], "add-rule")
    team = ctx.team()
    team.memory.add_rule(args.role, text_argument(args.text))
    ctx.out(f"Added to {team.memory.rules_path(args.role)}. New sessions follow it.")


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
    if not roles.is_headless(args.role):
        raise Refused(f"{args.role} is not a headless role.")
    if not role["core"] and args.role not in team.project.config["on_demand_roles"]:
        raise Refused(f"{args.role} is not enabled in \"on_demand_roles\" of team.json.")
    team.check_not_paused()
    task = ctx.task(args)
    team.check_role_may_work(args.role, task)
    host, warning = team.host_for(args.role, team.host)
    credits = team.check_can_start(args.role, host=host)
    if warning:
        ctx.out(warning)
    rec = team.create_session(args.role, text_argument(args.brief), credits, cwd=args.cwd, host=host, task=task)
    code = team.run_session(rec["id"], ctx.env)
    if args.role == "advisor" and task and code == 0:
        team.tasks.add_help(task, "advisor", ctx.system.now())
    report = team.report_path(rec["id"])
    ctx.out(f"{args.role} ended with exit code {code}. Report ({report}):")
    ctx.out(read_text(report).strip())
    return code


def cmd_handoff(args, ctx):
    team, run_id = ctx.team(), ctx.run_id
    path = team.memory.save_handoff(ctx.role, args.file, ctx.system.now())
    team.records.update(run_id, handoff=str(path))
    ctx.out(f"Handoff saved: {path}")


def cmd_context(args, ctx):
    team = ctx.team()
    if not team.report_context(ctx.run_id, args.used):
        ctx.out("OK, continue.")
    elif roles.is_headless(ctx.role):
        ctx.out("REFRESH: finish the current small step, write the handoff, then end with a report of what is left.")
    else:
        ctx.out("REFRESH: finish the current small step, write the handoff, then run 'rdteam refresh'.")


def cmd_refresh(args, ctx):
    new = ctx.team().refresh(ctx.run_id)
    ctx.out(f"The new Lead runs (session {new['id']}). This session closes in a few seconds. Do nothing more.")


def cmd_cleanup(args, ctx):
    removed, archived = ctx.team().cleanup(args.days)
    ctx.out(f"Removed the files of {removed} old sessions, archived {archived} handoffs.")


def cmd_leave(args, ctx):
    ctx.team().leave(ctx.run_id)
    ctx.out("This session closes in a few seconds. Do nothing more.")


def cmd_send(args, ctx):
    mailbox = ctx.team().mailbox
    message = mailbox.send(ctx.role or "human", args.to, text_argument(args.text), ctx.system.now())
    ctx.out(f"Sent as {message['id']}.")
    questions = mailbox.open_questions() if args.to == "lead" else []
    if questions:
        ctx.out("Still open:\n" + "\n".join(map(format_message, questions)))
        ctx.out("If your message settles one of them, also run: rdteam answer <number> \"...\". Until then it stays open.")


def cmd_ask_human(args, ctx):
    message = ctx.team().mailbox.ask(ctx.role or "human", text_argument(args.text), ctx.system.now(), args.blocking,
                                     args.default, ctx.task(args))
    if args.blocking:
        ctx.system.notify("rd-team needs your answer", message["text"][:200])
        ctx.out(f"Asked as {message['id']}. Do not continue with anything that depends on the answer.")
    else:
        ctx.out(f"Asked as {message['id']}. Continue with: {args.default}")


def cmd_questions(args, ctx):
    questions = ctx.team().mailbox.open_questions()
    ctx.out("\n".join(map(format_message, questions)) or "No open questions.")


def cmd_answer(args, ctx):
    human_only(ctx, "answer questions of the team")
    team = ctx.team()
    message = team.mailbox.answer(args.question, text_argument(args.text), ctx.system.now())
    if message["task"]:
        team.tasks.add_help(message["task"], "human", ctx.system.now())
    ctx.out(f"The answer goes to Lead as {message['id']}.")


def cmd_task(args, ctx):
    team = ctx.team()
    if args.action == "start":
        if not args.title or not args.goal:
            raise Refused("A task needs --title and --goal.")
        team.tasks.check_goal(args.goal)
        head = team.repository(ctx.cwd).head()
        team.start_task(args.task, args.title, args.goal, args.level, head)
        ctx.out(f"Task {args.task} started at revision {head}, level {args.level}, goal {args.goal}.")
    elif args.action == "finish":
        team.finish_task(args.task)
        ctx.out(metrics.format_metrics(team.metrics(args.task)))
        ctx.out(f"Task {args.task} is finished. Now look back: rdteam run-role retro --task {args.task} --brief "
                "\"What should we change?\"")
    else:
        team.tasks.add_event(args.task, "bug after merge", ctx.system.now())
        ctx.out(f"Counted for the metrics of task {args.task}. Fix it in a task of its own.")


def cmd_gate(args, ctx):
    team = ctx.team()
    passed, lines = team.gate.run(ctx.task(args), team.repository(ctx.cwd), ctx.role or "human", args.expect_fail)
    for line in lines:
        ctx.out(line)
    return 0 if passed else 1


def cmd_accept_flag(args, ctx):
    if ctx.role not in (None, "verifier", "lead"):
        raise Refused("Only Verifier, Lead or the human accept a flag, never the author of the change.")
    if not args.reason.strip():
        raise Refused("A flag is accepted only with a reason.")
    ctx.team().tasks.add_event(ctx.task(args), "accepted flag", ctx.system.now(), flag=args.flag,
                               reason=args.reason.strip(), role=ctx.role or "human")
    ctx.out(f"{args.flag} is accepted. Reviewer sees the reason.")


def cmd_review(args, ctx):
    team = ctx.team()
    name = ctx.task(args)
    task = team.delivery.review(name, ctx.role, args.verdict, read_text(args.file), team.repository(ctx.cwd).head())
    ctx.out(f"Review of task {name} recorded: {args.verdict}.")
    if team.tasks.review_limit_reached(task):
        ctx.out("The limit of review rounds is reached: Lead now asks the human how to go on.")


def cmd_merge(args, ctx):
    merged = ctx.team().delivery.merge(args.number, ctx.task(args))
    ctx.out(f"Merged pull request {args.number}: {merged['title']}")


def cmd_cl_description(args, ctx):
    text, path = ctx.team().delivery.cl_description(args.task)
    ctx.out(text.strip())
    ctx.out(f"\nSaved in {path}. The human submits.")


def cmd_auto_merge(args, ctx):
    human_only(ctx, "switch auto-merge")
    project = ctx.team().project
    if args.state == "on" and project.config["vcs"] != "git":
        raise Refused("Perforce projects have no auto-merge: the human submits.")
    project.set("auto_merge", args.state == "on")
    ctx.out(f"Auto-merge is {args.state}.")


def cmd_worktree(args, ctx):
    worktrees = ctx.team().worktrees
    if args.action == "add":
        ctx.out(f"Worktree with branch team/{args.name}: {worktrees.add(args.name)}")
    else:
        worktrees.remove(args.name)
        ctx.out(f"Worktree {args.name} and its branch are removed.")


def reader(ctx):
    return "lead" if ctx.role == "lead" else "human"


def cmd_inbox(args, ctx):
    messages = ctx.team().mailbox.receive(reader(ctx), ctx.system.now())
    ctx.out("\n".join(map(format_message, messages)) or "No new messages.")


def cmd_wait(args, ctx):
    """Ends when there is something to do, which wakes the chat that runs this in the background."""
    team = ctx.team()
    is_lead = reader(ctx) == "lead"
    was_paused = is_lead and team.pause_flag.exists()
    had_lead = "lead" in team.live()
    chat = process.ancestor(ctx.system.own_pid, CLI_NAMES, ctx.system.table())
    while True:
        if is_lead and team.stop_flag.exists():
            ctx.out(team.signal("lead"))
            return 0
        if was_paused and not team.pause_flag.exists():
            ctx.out("RESUME: the human continues the team. Go on with your next action.")
            return 0
        if not (is_lead and team.pause_flag.exists()):
            messages = team.mailbox.receive(reader(ctx), ctx.system.now())
            if messages:
                ctx.out("\n".join(map(format_message, messages)))
                return 0
        if not is_lead and had_lead and not team.stop_flag.exists() and "lead" not in team.live():
            ctx.out("Lead ended unexpectedly. 'rdteam start' opens a new one, which continues from the files.")
            return 0
        if chat and ctx.system.created(chat.pid) != chat.created:
            return EXIT_REFUSED
        ctx.system.sleep(WAIT_POLL_SECONDS)


def build_parser():
    parser = argparse.ArgumentParser(prog="rdteam")
    commands = parser.add_subparsers(dest="command")
    parser.set_defaults(function=cmd_menu, commands=commands)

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

    send = add("send", cmd_send, "send a message to Lead, or from a role to the human")
    send.add_argument("to", help="lead or human")
    send.add_argument("text", help="the message, or @file")
    add("questions", cmd_questions, "open questions of the team to the human")
    answer = add("answer", cmd_answer, "answer a question of the team")
    answer.add_argument("question", metavar="NUMBER", help="for example O-3")
    answer.add_argument("text", help="the answer, or @file")
    add("inbox", cmd_inbox, "show new messages")
    add("wait", cmd_wait, "end as soon as a message, a stop or a resume arrives")

    cleanup = add("cleanup", cmd_cleanup, "remove files of old sessions, archive old handoffs")
    cleanup.add_argument("--days", type=int, default=CLEANUP_DAYS, help="age of the sessions to remove")

    ask = add("ask-human", cmd_ask_human, "ask the human a question")
    ask.add_argument("text", help="the question with its options, or @file")
    ask.add_argument("--blocking", action="store_true", help="work cannot continue without the answer")
    ask.add_argument("--default", help="what you recommend; used until the human answers")
    ask.add_argument("--task", help="task that waits for the answer")

    advise = add("advise", cmd_advise, "ask Advisor for other approaches to a problem")
    advise.add_argument("text", help="goal, what was tried, what fails; or @file")
    advise.add_argument("--task", help="counts for the limit of this task")
    add("ask", cmd_ask, "open a separate chat for side questions")
    metrics_parser = add("metrics", cmd_metrics, "what the tasks cost and how smoothly they went")
    metrics_parser.add_argument("task", nargs="?")
    add_rule = add("add-rule", cmd_add_rule, "add an improvement you agreed to, for one role or all")
    add_rule.add_argument("role", help="a role, or all")
    add_rule.add_argument("text", help="the rule, or @file")
    add("help", cmd_help, "all commands and roles")

    auto_merge = add("auto-merge", cmd_auto_merge, "let Lead merge finished pull requests, or not")
    auto_merge.add_argument("state", choices=["on", "off"])

    task = add("task", cmd_task, "begin or finish a task, or count a bug found after its merge")
    task.add_argument("action", choices=["start", "finish", "bug"])
    task.add_argument("task", metavar="ID")
    task.add_argument("--title")
    task.add_argument("--goal", help="number from GOALS.md, for example G1")
    task.add_argument("--level", choices=["S", "M", "L"], default="M")
    gate = add("gate", cmd_gate, "run build and tests, look for changes that only please the tests")
    gate.add_argument("--task")
    gate.add_argument("--expect-fail", action="store_true", help="before the change: the new tests must fail")
    accept = add("accept-flag", cmd_accept_flag, "document why a flag is right")
    accept.add_argument("flag")
    accept.add_argument("--task")
    accept.add_argument("--reason", required=True)
    review = add("review", cmd_review, "submit the review")
    review.add_argument("verdict", choices=["approve", "block"])
    review.add_argument("--task")
    review.add_argument("--file", required=True)
    merge = add("merge", cmd_merge, "merge a pull request if every condition is met")
    merge.add_argument("number", type=int)
    merge.add_argument("--task")
    description = add("cl-description", cmd_cl_description, "text for the human's Perforce submit")
    description.add_argument("task")
    worktree = add("worktree", cmd_worktree, "own working folder for a parallel writer")
    worktree.add_argument("action", choices=["add", "remove"])
    worktree.add_argument("name")
    run_role = add("run-role", cmd_run_role, "run a headless role and print its report")
    run_role.add_argument("role")
    run_role.add_argument("--brief", required=True, help="the task, or @file")
    run_role.add_argument("--task", help="task id")
    run_role.add_argument("--cwd", help="folder to work in, for example a worktree")
    handoff = add("handoff", cmd_handoff, "check and store a handoff")
    handoff.add_argument("file")
    context = add("context", cmd_context, "report how much of the context is used")
    context.add_argument("used", type=int, metavar="PERCENT")
    add("refresh", cmd_refresh, "continue in a fresh session")
    add("leave", cmd_leave, "close this session after the handoff")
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
        if ctx.role and args.command not in ("hook", "session"):
            ctx.team().check_still_ours(ctx.run_id)
        code = args.function(args, ctx) or 0
        if ctx.role and args.command not in ("hook", "session", "leave", "refresh", "wait"):
            signal_text = ctx.team().signal(ctx.role)
            if signal_text:
                ctx.out(signal_text)
        return code
    except Refused as refusal:
        ctx.out(str(refusal))
        return EXIT_REFUSED
