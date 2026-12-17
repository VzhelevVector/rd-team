# rd-team – Spec

Status: approved by the human (2026-12-17)
Repo: https://github.com/VzhelevVector/rd-team (public, to be created after approval)

## Goal
A global, reusable AI R&D team for any project, packaged as one plugin. One command starts a small team of
agents that takes a feature from spec to merged change, supervised by one human, with strong memory management
(frequent handoffs, clean contexts, never losing the current state).

## Core principle – fix the formula, not the test
The team solves the problem, it does not chase green tests. Every change must come from a correct, general
model of the problem (the "formula"). When a test fails, the team finds why the formula is wrong or incomplete
and fixes the formula. Forbidden: special-casing the test input (an extra `if`/hard-coded value/branch that only
makes this test pass), weakening, skipping or deleting tests, or changing expected values without a reason
rooted in the problem. If a test itself is wrong, that is stated, explained and approved like any other decision.
This principle is written into every role and is checked at the gates (see R36–R38).

## Background
- The Ficheto repo has a working per-repo team (12 agents, `tools/run_agent.py`, Windows Terminal tabs,
  inbox/outbox, handoffs, budget, Vectorworks lock, auto-merge). It stays unchanged; rd-team is a new global product.
- Lessons from Ficheto: two chat tabs meant more monitoring for the human; review rounds reached 3–6 per phase;
  answer routing bugs blocked merges; screen lock / reboot needed manual recovery; handoffs were the main safeguard
  against lost context.
- External research (Anthropic multi-agent research, Cognition, MAST arXiv 2503.13657, EvilGenie arXiv 2511.21654,
  Spec Kit, Kiro, Claude Code, Codex): a small core plus on-demand specialists beats "a full company"; multi-agent
  costs ~15x tokens; one writer for coupled code; independent verification; strict handoff contracts.
  Details: session research file `rd-team-proposals.md`.
- Copilot CLI facts: plugins bundle skills/agents/hooks; a `.claude-plugin/plugin.json` plugin installs in Copilot
  CLI and Claude Code; install via marketplace; personal agents win over project agents with the same file name;
  a skill named like its plugin runs as `/<plugin>`; built-in `/ask` asks a side question without history.

## Scope
- Plugin `rd-team` (agents, skills, hooks, launcher, templates, tests) in a public GitHub repo with a marketplace.
- Works in any project folder on Windows and macOS, for Git/GitHub projects and Perforce projects.
- Runs on Copilot CLI and Claude Code (v1).
- SDD docs of rd-team itself live in this repo (`docs/sdd`).

## Out of scope
- Any change to existing projects (Ficheto, Vectorworks depot) except the git-ignored `.team/` folder that
  `/rd-team init` creates on request.
- Credit/time limits per feature (may be added later as an optional start parameter).
- Cloud agents (`/delegate`) and dynamic workflows (experimental) – later.

## Requirements

### Roles
R1. Core roles (personal plugin agents, prefix `team-`):
- **Lead** – the orchestrator. Reads the plan phase, picks the work level (S/M/L), delegates, triages bugs,
  keeps STATUS/progress/handoffs, writes metrics, runs Retro, cleans up. Never writes product code.
- **Product** – the human's single chat: spec and decisions, status questions, commands to the team in natural
  language.
- **Builder** – the only code writer (product code, scripts, process code, docs tied to its change, bug fixes
  with a regression test).
- **Verifier** – writes failing tests first; after the build runs the gate (build, all tests, check that tests
  were not weakened or deleted, record commands and exit codes).
- **Reviewer** – read-only review of the diff in a clean context, on a different model family than the Builder.
R2. On-demand roles, started by Lead only when needed: Advisor (see R41–R43), Researcher/Spike (read-only, time-boxed), Security
reviewer, Domain QA (e.g. Vectorworks end-to-end; only if the project declares it), Doc-writer (large docs,
README, Confluence/Jira), Retro.
R3. Every role may start subagents for bounded tasks. Builder's subagents write only their own files or their own
worktree; all other subagents are read-only.
R4. Work levels: S = one agent + gate; M = Lead + Builder + Verifier + Reviewer; L = M + Security/Domain/Doc as
needed. Lead chooses; the human can override.
R5. Lead decides when work runs in parallel: only for disjoint file sets, each writer in its own git worktree,
integrated serially with full tests. Perforce projects: sequential only.
R6. Bugs: found by Verifier/Reviewer/Domain QA; triaged and prioritised by Lead in a bugs table; fixed by Builder
with one regression test each; confirmed by Verifier.
R7. Docs: Builder updates docs related to its change (part of "done"); Product owns spec and decisions; Lead owns
STATUS, progress and handoffs; Doc-writer only for large docs.
R8. Scripts requested by the human: Builder writes them – in the project for project scripts, in the rd-team repo
(new version) for team/process scripts. Lead routes.
R9. Review rounds per phase are limited (default 3); then Lead escalates to the human.

### Start, stop and sessions
R10. `/rd-team start`: checks `.team/team.json` (offers `init` if missing), budget, Vectorworks lock and whether
the team already runs in this project (goals: see R45). If it already runs: opens nothing, shows status.
R11. On start, the current tab is cleared and becomes **Product**; **Lead** opens in one extra visible tab.
Builder/Verifier/Reviewer/on-demand roles run headless, started by Lead when needed, and close themselves after
writing a handoff.
R12. The Ask tab opens only on request (`/rd-team ask`); the default for side questions is built-in `/ask`.
R13. rd-team never closes sessions it did not start (verified by process id and start time) – no other Copilot
sessions, no teams of other projects.
R14. `/rd-team stop`: every role finishes its step, writes a handoff and exits; `stop --now` kills team sessions
immediately. `pause`/`resume` supported. Next `start` continues from the handoffs.
R15. Survives reboot / screen lock: heartbeat, `/rd-team start` resumes; keep-awake during GUI work.

### Memory management (key requirement)
R16. Four memory levels with owners: `state.md` per role (overwritten after every step: doing / done / next
action), handoffs (end of task, context > ~50 %, before stop/pause), `progress.md` per phase (permanent),
`decisions.md` (permanent).
R17. Fixed handoff template: task, base revision, acceptance criteria, decisions and rejected options, files
touched, test evidence (command + exit code), open questions, exactly one next action.
R18. Self-refresh: any role, including Lead, at ~50 % context or task end writes a handoff and asks the launcher
to replace it with a fresh session that starts from its `state.md` + last handoff; the old one is closed.
R19. A session-start hook makes every new team session read its `state.md` and latest handoff first.
R20. Cleanup (Lead, `/rd-team cleanup`): finished sessions, old logs, archive old handoffs (keep last N),
merged worktrees, stale runtime files. Never deletes `decisions.md` or `progress.md`.

### Human interface
R21. One entry command `/rd-team`. No arguments: short menu with team state and the most common commands.
Subcommands: `start`, `stop`, `pause`, `resume`, `status`, `ask`, `advise`, `init`, `cleanup`, `help`, settings
(e.g. `auto-merge on|off`).
R22. Free text in Bulgarian or English (`/rd-team как да спра екипа?`) returns an explanation and the exact
command, and runs it on request.
R23. In the Product tab no commands are needed: natural language is mapped to commands; dangerous actions
(stop, kill, merge, delete) need confirmation.
R24. Questions to the human are marked blocking/non-blocking, carry a default and are shown in Product; the human
also gets an OS notification for blocking questions and budget alarms.

### Project adapter and SDD
R25. `/rd-team init` creates `.team/team.json` (git-ignored / not added to Perforce): build and test commands,
VCS type, enabled on-demand roles, roles that use Vectorworks, SDD folder, auto-merge, protected paths.
R26. SDD integration: the team follows spec → research → plan (phases) → one phase at a time with tests; it can
use the existing `/sdd-*` skills. SDD folder is configurable; default chosen in research (inside repo for Git,
outside for Perforce).
R27. Runtime files per project in `.team/` (inbox/outbox, state, handoffs, logs, metrics).

### Global guards
R28. Global AI-credit budget shared by all projects: warn at 80 000 and 90 000, stop at 100 000 (GitHub profile
"AI credits used this cycle"); only the human raises it. Optional per-start limits later.
R29. Global Vectorworks lock: only one VW session on the machine, across projects, only for roles that use VW.
R30. Auto-merge on by default for Git projects (CI green, Reviewer "no blocking findings", no blocking question,
no protected path changed); switchable by command. Perforce: no auto-submit – Lead prepares the CL description
in the user's format and the human submits.

### Metrics and Retro
R31. Lead records per phase: credits, elapsed time, review rounds, CI failures, human interventions, bugs found
after merge, tests that failed before the change.
R32. Retro runs automatically at phase end and proposes concrete prompt/skill changes; changes apply only after
human approval.

### Packaging and distribution
R33. Plugin layout: `.claude-plugin/plugin.json` + `marketplace.json`, `agents/`, `skills/`, `hooks/`,
`tools/` (launcher), `templates/`, `tests/`, README, CHANGELOG.
R34. Install: `copilot plugin marketplace add VzhelevVector/rd-team` + `copilot plugin install rd-team@rd-team`;
the same for Claude Code. Develop with `--plugin-dir`. Update by version bump + push; `copilot plugin update`.
R35. Launcher supports both CLIs (`copilot` and `claude`) and both OS (Windows Terminal; macOS Terminal/iTerm).
Agent files avoid CLI-specific model/tool names where possible; differences live in thin adapters.

### Solution quality ("fix the formula")
R36. Every role's instructions state the core principle. Builder, before fixing a failing test, writes in its
state/handoff the root cause: which part of the formula was wrong and why the fix is general.
R37. Verifier's gate flags: new branches/constants that match only test inputs, tests weakened/skipped/deleted,
changed expected values without a documented reason. A flag blocks "done".
R38. Reviewer explicitly answers "Is this a general solution or a test-specific patch?" for each fix; a
test-specific patch is a blocking finding.

### Documentation of rd-team
R39. `README.md` – full instructions (install, init, all commands, roles, memory, settings, troubleshooting).
R40. `QUICKSTART.md` – one short page for people who only want a quick look: what it is, install, start, ask,
stop, the 5 roles in one line each, the "fix the formula" principle.

### Advisor
R41. On-demand role **Advisor** (`team-advisor`): read-only, fast, short answers, strong model of a different
family. Input: a short brief (goal, what was tried, what fails), not the full history. Output: 2–3 alternative
approaches, a recommendation and "try this first". Never writes code.
R42. Any role and the human (`/rd-team advise <text>`) can call it. Calling it is mandatory when stuck: the same
test fails after 2 attempts, the same review finding returns twice, or no progress for N steps.
R43. Advisor calls per task are limited (default 3) and recorded in the metrics. Advisor does not replace the
Reviewer.

### Goals (project compass)
R44. Each project has `GOALS.md`: goal (1–3 sentences), success criteria (measurable), non-goals, constraints,
priorities; goals numbered G1, G2, …
R45. `/rd-team start` works without goals. If `GOALS.md` is missing or still the template, Product's first task
is to create it with the human in conversation; Lead does not plan or start work until the human approves it.
R46. Every session loads `GOALS.md` at start (with `state.md`). Every plan phase and every handoff names the
goal(s) it serves.
R47. Drift control: Reviewer flags work outside the goals or inside non-goals; Lead stops and asks the human when
a task maps to no goal; Advisor judges alternatives against the goals.
R48. Product owns `GOALS.md`; changes only with human approval, recorded in `decisions.md`. Feature `spec.md`
Goal section points to the project goal(s).

## Acceptance criteria
A1. Fresh machine: the install commands in R34 make `/rd-team` available in Copilot CLI and in Claude Code.
A2. In an empty Git project, `/rd-team init` + `/rd-team start` turn the current tab into Product, open one Lead
tab, and `/rd-team status` shows both live; running `start` again opens nothing.
A3. `/rd-team`, `/rd-team help` and `/rd-team как да спра екипа?` print the menu / grouped commands / the stop
command with explanation.
A4. A demo feature with one phase runs end to end at level M: failing test first, Builder code, Verifier gate
log, Reviewer comment, PR auto-merged; metrics and Retro written.
A5. Killing Lead mid-phase and running `/rd-team start` resumes from `state.md`/handoff without repeating
finished steps.
A6. Lead self-refresh at a forced threshold produces a handoff, a new Lead session, and the old one closed.
A7. `/rd-team stop` leaves no team process running and one handoff per active role; unrelated Copilot sessions
stay alive.
A8. Budget at/over stop blocks start with a clear message; VW lock blocks a second VW role across two projects.
A9. Perforce project: no PR/merge attempted; a CL description is produced.
A10. Same flows A2–A3 work on macOS.
A11. Launcher has automated tests (unit + consistency of agents/skills/templates) passing in CI.
A12. Demo: a seeded failing test that can be "passed" by a special-case `if` – the Verifier gate or Reviewer
blocks such a patch, and the accepted fix changes the general logic.
A13. Every agent file contains the core principle (consistency test).
A14. README.md and QUICKSTART.md exist; QUICKSTART fits on one screen page.
A15. Start in a project without `GOALS.md`: Product leads the goals conversation and writes `GOALS.md`; Lead
starts no work before approval.
A16. A role that fails the same test twice calls Advisor before the third attempt (visible in log/metrics).
A17. A task outside the goals is flagged (Reviewer or Lead) and escalated to the human.

## Decisions on former open questions
D1. Current tab → Product: the simplest, least fragile mechanism (research picks it; prefer what the existing
`/clear-handoff` skill already does reliably).
D2. Default SDD folder for user projects: the simplest and most accessible choice (research picks it; one
default, configurable).
D3. Budget on Claude Code: ignored if it cannot be tracked.
D4. Reviewer runs on a different model family than Builder: yes.
D5. Separate Ask tab only when explicitly requested.
D6. Ficheto launcher code (process checks, file locking, tabs) may be reused where it is proven; research
decides what to copy vs rewrite. Ficheto itself is not changed.

## Open questions
None at the moment.
