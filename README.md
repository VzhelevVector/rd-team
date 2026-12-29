# rd-team

A small AI development team for any project, with one human in charge. One command starts it. The team takes a feature
from the spec to a merged change, writes everything important into files, and starts fresh sessions before the context gets
full, so it does not lose its place.

New here? [QUICKSTART.md](QUICKSTART.md) is one page.

| | Copilot CLI | Claude Code |
|---|---|---|
| Windows | works, tested live | built with automated tests, **not verified live** |
| macOS | built with automated tests, **not verified live** | built with automated tests, **not verified live** |

## The core principle: fix the formula, not the test

The team solves the problem; it does not chase green tests. When a test fails, it looks for the wrong part of the general
rule. An extra `if` for the tested value, a weakened or skipped test, or a changed expected value without a reason is
blocked: by the quality gate, by Verifier and by Reviewer.

## Requirements

- GitHub Copilot CLI or Claude Code
- Python 3.10 or newer on the PATH, as `python` on Windows and `python3` on macOS. No packages are needed.
- For Git projects: `git`, and the GitHub CLI `gh`, signed in, for pull requests and for the credit budget
- Windows: Windows Terminal (without it the team opens ordinary console windows)
- macOS: iTerm2 (a new tab) or Terminal (a new window)

## Install

    copilot plugin marketplace add VzhelevVector/rd-team
    copilot plugin install rd-team@rd-team

Recommended once, inside Copilot: `/settings contextManagementTools on`. It lets the sessions measure their context and
restart with a clean one. Without it, you paste one `/clear` line at the start.

Update with `copilot plugin update rd-team`, remove with `copilot plugin uninstall rd-team`.

### Claude Code

> Not verified live yet. The steps for a check are in `tests/live/README.md`.

    claude plugin marketplace add VzhelevVector/rd-team
    claude plugin install rd-team@rd-team

What is different there:

- The command is `/rd-team:rd-team`, for example `/rd-team:rd-team start`.
- At the start you paste two lines, `/clear` and `/rd-team:product`; then the chat is Product.
- Reviewer and Advisor need a model of another maker. If the Copilot CLI is installed, they run there. Otherwise they use
  another Claude model and the team warns you.
- Credits are not tracked: there is no budget check, and the metrics show "unknown".
- The team sessions use the permission mode `bypassPermissions`. Claude Code asks once whether you accept that mode: start
  `claude --permission-mode bypassPermissions` yourself before the first `start`.
- The sessions cannot measure their context, so Lead changes to a fresh session after every task.
- On Windows, Git for Windows has to be installed: Claude Code runs the start hook of the plugin in Git Bash.

### macOS

> Not verified live yet. The steps for a check are in `tests/live/README.md`.

- The first `start` makes macOS ask whether your terminal application may control iTerm or Terminal. Allow it. If you
  declined: System Settings > Privacy & Security > Automation, switch it on, and start again.
- If you start from iTerm2, Lead opens in a new tab there; from any other terminal it opens in a new Terminal window.
- Notifications come from "Script Editor" (`osascript`). Allow them in System Settings > Notifications if you miss them.
- While a role works, `caffeinate` keeps the Mac awake.

### What the team is allowed to do

The team sessions run with `--allow-all`: they change files and run commands without asking. Use the team only in projects
you trust, and look at the pull requests. `rdteam` itself refuses what only you may decide: raising the budget,
answering its own questions, switching auto-merge, adding rules.

## Start

1. Open Copilot in the project folder.
2. `/rd-team init` (once per project). It creates the folder `.team`, which version control ignores.
3. `/rd-team start`. A second tab with **Lead** opens. Your chat becomes **Product**: talk to it in your own language.
4. If the project has no goals yet, Product asks you a few questions and writes `GOALS.md`. Nothing starts before you
   approve it.
5. Tell Product what you want. It writes the spec with you and passes the work to Lead.

Product tells you when the team has a question; you also get a system notification if the question blocks the work.

## Commands

Type them as `/rd-team <command>`. In the Product chat you can simply say what you want, for example "stop the team".
Free text works too: `/rd-team how do I pause?`.

| Command | What it does |
|---|---|
| `start` | opens Lead and makes this chat Product; does nothing if the team already runs |
| `status` | who works, what waits for you, goals, credits |
| `stop` | every role finishes its step and writes a handoff; `stop --now` ends all team sessions at once |
| `pause` | the team rests after the current step |
| `resume` | the team goes on |
| `send lead "<text>"` | a message to Lead |
| `inbox` | new messages from the team |
| `questions` | open questions of the team |
| `answer <number> "<text>"` | answers one of them, for example `answer O-3 "yes"` |
| `advise "<text>"` | Advisor names other approaches to a problem |
| `ask` | opens a separate chat for side questions; for one question the built-in `/ask` is enough |
| `init` | prepares the project |
| `auto-merge on` or `off` | whether Lead may merge finished pull requests |
| `budget` | AI credits used this month; `budget --stop-at <credits>` changes the limit |
| `metrics` | time, credits, review rounds and bugs per task |
| `add-rule <role or all> "<text>"` | adds an improvement for this project, for example one that Retro proposed |
| `cleanup` | removes files of sessions older than 7 days, archives old handoffs, removes merged worktrees |
| `help` | all commands and roles |

The roles use these commands themselves; you rarely need them:

| Command | What it does |
|---|---|
| `run-role <role>` | runs a role without a window and prints its report |
| `task start`, `task finish`, `task bug` | begins and ends a task, counts a bug found after its merge |
| `gate` | runs build and tests, looks for changes that only please the tests |
| `accept-flag` | documents why something the gate found is right |
| `review approve` or `block` | submits the review |
| `merge <number>` | merges a pull request if every condition is met |
| `cl-description <task>` | text for your Perforce submit |
| `worktree add` or `remove` | own folder for a writer that works in parallel |
| `ask-human "<text>"` | asks you, with a default, blocking or not |
| `wait` | sleeps until a message, a stop or a resume arrives |
| `handoff <file>` | checks and stores a handoff |
| `context <percent>` | reports the used context, says when a fresh session is due |
| `refresh` | replaces Lead by a fresh session |
| `leave` | closes the Lead session after its handoff |

## Roles

| Role | What it does | When |
|---|---|---|
| `lead` | plans the steps, delegates, keeps the records; writes no code | always |
| `product` | your chat: goals, spec, decisions, questions, commands | always |
| `builder` | the only one who writes code, scripts and the documents that belong to them | always |
| `verifier` | writes failing tests first, then checks the result with the quality gate | always |
| `reviewer` | reviews the change with fresh eyes, on a model of another maker | always |
| `advisor` | short second opinion when somebody is stuck | when needed |
| `researcher` | answers one question about code, documents or tools | when needed |
| `security` | looks for problems that somebody could exploit | when needed |
| `domain-qa` | checks the change in the real application | when needed |
| `doc-writer` | writes large documents | when needed |
| `retro` | looks back after a task and proposes improvements | when needed |

Lead and Product have a tab. All other roles run without a window, only while they are needed.

Lead picks the work level: **S** (Builder and gate), **M** (adds Verifier and Reviewer, the default), **L** (adds
Security, Domain QA or Doc-writer). You can choose another one.

## How a change gets done

1. Verifier writes tests that fail.
2. Builder makes the change. After two failed attempts at the same test it has to ask Advisor.
3. `gate` runs build and tests and lists removed, skipped or weakened tests, changed expected values, and new code that
   compares with a value only the tests know. Each finding needs a fix or a documented reason.
4. Reviewer answers: general solution, or a patch for the test? After three rounds without agreement you decide.
5. Git: Lead opens a pull request and merges it, if auto-merge is on and all of this is true: CI is green, gate and
   review belong to exactly this revision, no blocking question is open, no protected path is touched.
   Perforce: you get a description for the changelist and submit yourself.
6. The metrics are stored and Retro proposes improvements. You decide which ones apply.

## Memory

| What | Where | Who writes it |
|---|---|---|
| Goals | `GOALS.md` in the documents folder | Product, with your approval |
| State: doing, done, next | `.team/state/` | each role, after every step |
| Handoffs | `.team/handoffs/` | each role at the end of its work, checked for completeness |
| Progress and decisions | `progress.md`, `decisions.md` in the documents folder | Lead, Product |

A new session receives the rules, the goals, its last state and its last handoff. When about half of its context is used,
Lead writes a handoff, a fresh Lead opens in a new tab, and the old one closes. After a crash or a restart of the
computer run `/rd-team start`: it ends leftovers and tells the new Lead what was interrupted.

## Settings

`.team/team.json`:

| Field | Meaning |
|---|---|
| `project` | name in titles and messages |
| `vcs` | `git` or `perforce` |
| `host` | the tool that runs the team: `auto` (the one you start it from), `copilot` or `claude` |
| `sdd_dir` | documents folder; default `docs/sdd` for Git, `~/SDD/<project>` for Perforce |
| `build` | build commands, run before the tests |
| `test` | test commands; the gate needs at least one |
| `on_demand_roles` | which roles Lead may start when needed |
| `vectorworks_roles` | roles that use Vectorworks; only one of them runs at a time on this computer, across all projects |
| `models` | other models for single roles, for example `{"builder": "claude-opus-5.5"}` |
| `auto_merge` | whether Lead may merge |
| `protected_paths` | changes below these paths are always merged by you |
| `review_rounds` | review rounds before you are asked (3) |
| `advisor_calls` | Advisor calls per task before you are asked (3) |
| `keep_handoffs` | handoffs per role that stay outside the archive (5) |
| `refresh_at` | used context in percent at which Lead changes to a fresh session (50) |

Own text for Perforce changelists: `.team/cl-description.md` with the placeholders `{task}`, `{title}`, `{goal}`, `{tests}`.
Rules for the roles of this project: `.team/rules/<role>.md` or `all.md`.

### Credits

The budget counts all AI credits of your GitHub account this month, in all projects. You are warned at 80,000 and
90,000; at 100,000 no new session starts. Starting a role costs about 10 to 20 credits before it does anything; a small task
with all roles costs roughly 100 to 300.

## Troubleshooting

| Problem | What to do |
|---|---|
| "The AI credits used this month could not be read" | `gh auth status`; to start anyway: `rdteam start --budget-unknown-ok` |
| "The terminal did not open a tab" (macOS) | allow the control of the terminal, see macOS above |
| "The tab for Lead did not come up" | start again; check that `python` and `copilot` work in a new terminal |
| "ended unexpectedly" in the status | `/rd-team start` continues from the files |
| Still "stopping" after some minutes | `/rd-team stop --now`; the step in progress is lost, the last state is not |
| A role uses a model you do not have | set another one in `models` |
| `/rd-team` is unknown | `copilot plugin list`; start a new Copilot session after installing |

In a terminal the command is `python <plugin folder>/tools/rdteam.py <command>` (`python3` on macOS).

## Development

    python -m venv .venv
    .venv\Scripts\python -m pip install -r requirements-dev.txt
    .venv\Scripts\python -m pytest

On macOS: `python3 -m venv .venv`, then `.venv/bin/python` instead of `.venv\Scripts\python`.

Try a working copy without installing it: `copilot --plugin-dir <this folder>`. Spec, plan and progress are in
`docs/sdd`, the live checks in `tests/live`, a demo project in `tests/demo`.
