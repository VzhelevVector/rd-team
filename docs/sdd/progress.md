# rd-team – Progress

## Log

- 2026-12-17: spec.md written and approved (R1-R48, A1-A17, D1-D6). Repo created. Next: /sdd-research rd-team.
- 2026-12-17: research.md written: D1 = new_context via /clear-handoff pattern (paste /clear fallback on Claude
  Code); D2 = docs/sdd (Git), ~/SDD/<project> (Perforce); D6 = copy/adapt/rewrite table for Ficheto launcher;
  stdlib-only Python; open Q1-Q3. Next: human reviews research, then /sdd-plan rd-team.
- 2026-12-29: Q1-Q3 answered (all proposed defaults accepted). plan.md (12 phases) and tests.md written.
  Next: human approves the plan.
- 2026-12-29: plan approved for all 12 phases, including Claude Code and macOS without live checks (human tests later).
- 2026-12-29: phase 1 implemented (commit 5bf4159): 4 tests pass locally, CI green on Windows 3.10/3.12; macOS jobs
  still queued. Spike (a)-(c) = yes, see research.md section 14. The hook tests were not run against a version
  without the hook.
- 2026-12-29: phase 2 implemented on branch `phase-2-launcher-core`: `system.py` (+ `os_windows.py`, `os_posix.py`),
  `process.py`, `records.py`, `locks.py`, `files.py`, `errors.py`. 21 tests pass on Windows. Before the code existed
  the new tests failed; 10 deliberate breaks of the logic were each caught by their test. macOS CI pending.
  Decisions: a process is identified by PID + creation time only (a program can change its name); macOS uses `ps`;
  survivors of a failed kill stay in the record, so the session counts as live and can be killed again.
- From phase 2 on every phase has its own branch and pull request, stacked on the previous one; the human merges.
- 2026-12-29: phase 3 implemented on branch `phase-3-setup-and-budget`: `config.py`, `setup.py`, `budget.py`,
  `notify.py`, commands `init` and `budget`, `templates/team.json`, `templates/GOALS.md`. 51 tests pass on Windows;
  11 deliberate breaks were each caught. Real run: `init` in an empty Git folder leaves `git status` clean; real
  credits read once: 55,421 of 100,000.
  Decisions: `.team/` ignores itself with its own `.gitignore`/`.p4ignore`, no project file changes; `GOALS.md` lives in
  the SDD folder and counts only with the line "Status: approved ..."; the stop level starts 30 credits before the limit
  because the CLI accepts no smaller session limit; team sessions (`RDTEAM_ROLE` set) cannot raise the budget.
- 2026-12-29: phase 4 implemented on branch `phase-4-roles-and-models`: 11 agents, `roles.json`, `models.json`,
  `roles.py`, templates (core principle, handoff, state, bugs), skill `product`. 86 tests pass on Windows; 6 deliberate
  breaks were each caught. Live smoke (Copilot CLI 1.0.129): all five core roles answered in character. The first run
  failed for three agents with "No such agent": their descriptions were invalid YAML (`: ` in plain text). The header
  test now uses a real YAML parser (PyYAML, development dependency) for all agents and skills.
  Decisions: the Product persona has one source (`agents/team-product.md`), the skill points to it; projects can change
  models with "models" in team.json; a session costs about 20 credits just to start (`totalNanoAiu` / 1e9 in the usage
  file = credits), so roles are started only when needed.
- 2026-12-29: phases 1 and 2 ticked: CI of PR #1 (it contains both) is green on Windows and macOS, Python 3.10 and 3.12.
- 2026-12-29: phase 5 implemented on branch `phase-5-start-status-stop`: `lifecycle.py`, `copilot_cli.py`, `terminal.py`,
  `memory.py`, commands `start`, `status`, `stop [--now]`, `pause`, `resume`, `run-role`, `handoff`, `leave`, the start
  flow in the skill. 111 tests pass on Windows; 10 deliberate breaks were each caught. Real Windows Terminal tab with a
  fake CLI: second start opens nothing, `stop --now` leaves no process and other Copilot sessions stay open.
  Open: live A2 and A7 with real sessions. They run together with phases 6 and 7, because Lead needs the mailbox.
  Decisions: the wrapper in the tab closes its own CLI after `rdteam leave`, so no session has to kill itself; `leave`
  needs a handoff newer than the state; the human's chat is recorded as Product but never closed; the brief goes
  through a file, the prompt stays short; `handoff` and the session rules moved here from phase 7.
- 2026-12-29: phase 6 implemented on branch `phase-6-mailbox-and-questions`: `mailbox.py`, commands `send`, `ask-human`,
  `questions`, `answer`, `inbox`, `wait`. 125 tests pass on Windows; 9 deliberate breaks were each caught.
  Open: the live question check, together with phase 7.
  Decisions: only Lead and the human receive messages (other roles do not live long enough); an answer needs the number
  of an open question and goes to Lead; a message counts as settled only when a later handoff covers it, until then a new
  Lead session gets it again; team sessions cannot answer questions themselves; one `wait` command for all events.
- CI note: one macOS job of PR #2 was cancelled by GitHub ("not acquired by Runner"), it has to be started again.
- 2026-12-29: phase 7 implemented on branch `phase-7-memory-and-recovery`: commands `context`, `refresh`, `cleanup`,
  recovery in `start`, keep-awake, handoff per task. 147 tests pass on Windows; 16 deliberate breaks were each caught.
- 2026-12-29: live checks with real sessions (Copilot CLI 1.0.129, Windows, headless Product chat):
  A2 passed (Lead tab, chat becomes Product after `new_context`, second start opens nothing); question and answer passed;
  A5, A6 and A7 passed. Not checked live: `new_context` in an interactive Product tab, the look of the notification.
  The first A5 run looked fine but was wrong: the Copilot CLI is an outer process that starts an inner one, only the
  outer one was recorded, so after the crash the old Lead went on next to the new one. Fixed in general: a session is the
  whole tree of its CLI processes; a session without its launcher counts as crashed and its leftovers are ended before a
  new Lead starts; a session that was replaced can no longer use `rdteam`. The repeated run passed.
  Decisions: the limit is `refresh_at` in team.json instead of an environment variable (a new tab does not inherit it);
  a refreshed session may refresh again only after 10 % more context, because sessions start with about 25 % used;
  headless roles have a state per session and get only the handoff of their own task; only working roles keep the
  machine awake, Lead does not; machine and screen stay awake only for roles that use Vectorworks.
- 2026-12-29: phase 8 implemented on branch `phase-8-gate-and-delivery`: `gate.py`, `tasks.py`, `delivery.py`, `vcs.py`,
  `worktrees.py`; commands `task`, `gate`, `accept-flag`, `review`, `merge`, `cl-description`, `auto-merge`, `worktree`.
  208 tests pass on Windows; 16 deliberate breaks were each caught.
- 2026-12-29: live A12 passed (Copilot CLI 1.0.129): with a seeded `if grams == 3000` and green tests, Verifier failed the
  gate and Reviewer (GPT) blocked; Builder then changed the general rule and Reviewer approved.
  Decisions: every event of a task is kept in order, limits are derived from it; running the same code again is no new
  attempt; gate and review count only for the committed revision that is merged; a flag is accepted only with a reason
  and never by Builder; an answer of the human to a question of the task allows new attempts; without CI in the project
  the gate is the proof; level S needs a review too before Lead may merge.
  Open: the output format of real `p4` commands was not checked against a server (no client on this machine).
- 2026-12-29: phase 9 implemented on branch `phase-9-menu-metrics-retro`: final skill, commands `help`, `advise`, `ask`,
  `metrics`, `add-rule`, `task finish|bug`; `metrics.py`. 238 tests pass on Windows; 7 deliberate breaks were each caught.
- 2026-12-29: live A3 passed in Bulgarian and English (Copilot CLI 1.0.129, headless).
  Decisions: metrics are derived from the task record, so bugs found later still count; credits are given twice: of the
  task's roles (exact, without Lead) and of the whole account meanwhile; Retro's proposals become project rules in
  `.team/rules/` and only the human adds them; the Ask tab is an ordinary chat of the human outside the team.
- 2026-12-29: phase 10 implemented on branch `phase-10-demo-docs-release`: README, QUICKSTART, demo project, version 0.1.0.
- 2026-12-29: live checks in the private repository `rd-team-demo` (Copilot CLI 1.0.129, headless Product chat):
  A15 passed (draft, approval, no task before it). A4 passed: 18 minutes, level M, failing tests first, 3 review rounds
  (Reviewer found slow matching and the digit limit of Python), pull request merged by Lead with green CI, metrics, Retro;
  214 credits for the roles, 745 for the whole account in that time. A17 passed: Lead refused a web page, a non-goal, with a
  blocking question. A7 again passed. Marketplace install from the working copy works.
  Found by the demo and fixed with tests: Lead's record contained the processes of its workers, so a crash of Lead would
  have ended healthy workers; a question that was settled by a message stayed open and blocked the merge; the gate did not
  say that uncommitted changes do not count for the merge.
- 2026-12-29: CI of PR #8 failed on macOS for a real reason: Python used its compiled copy of the code from before a quick edit
  (same size, same second). The gate now runs without compiled copies; a deterministic test covers it.
- 2026-12-29: the human allowed merging. PR #1 to #6 are merged. Phases 3 to 9 ticked. Several macOS jobs were cancelled by
  GitHub because no runner was free; their code is contained in later pull requests that passed on macOS.
- 2026-12-29: phase 11 implemented on branch `phase-11-claude-code` (version 0.2.0): `claude_cli.py`, `hosts.py`, setting
  `host`. 274 tests pass on Windows; 8 deliberate breaks were each caught. **Not verified live**: there is no Claude Code on
  this machine; exact steps for A1 to A3 are in `tests/live/README.md`.
  Decisions: the team runs in the tool it was started from; Reviewer and Advisor run in the Copilot CLI when it is installed,
  otherwise on another Claude model with a warning; no budget check and "unknown" credits; the marks of a running Claude Code
  session are removed for new sessions, because it refuses to start inside itself; the start information is fitted into
  9,500 characters for both tools, because Claude Code cuts it at 10,000.
- 2026-12-29: phase 12 implemented on branch `phase-12-macos` (version 0.3.0): iTerm2 and Terminal in `terminal.py`. 285 tests
  pass on Windows, two more run only on macOS in CI (AppleScript compiler, `caffeinate`); 5 deliberate breaks were each
  caught. **Not verified live**: exact steps for A10 are in `tests/live/README.md`.
  Decisions: the command line reaches the AppleScript as an argument, never as a part of it; `exec` ends the tab together
  with the session; Terminal opens a window, because a tab would need the Accessibility permission.
- 2026-12-29: PR #7 to #11 merged. `main` equals the tested branch; every environment passed on PR #9 and #11. Version 0.3.0
  installs from GitHub (`copilot plugin marketplace add` + `install`, tried in a separate Copilot home) and `/rd-team` answers
  in a real session, so A1 is met for the Copilot CLI. All 12 phases are ticked.

## Handoff 2026-12-29 (all 12 phases merged)
- Goal: reached for the Copilot CLI on Windows. Claude Code and macOS are built and tested automatically, not live.
- State: `main`, version 0.3.0, no open pull requests except this record. Tests: `.venv\Scripts\python -m pytest`, 285 pass on
  Windows, two more run only on macOS.
- Live on Windows, Copilot CLI 1.0.129: A1 to A7, A12, A15, A17 passed. By automated tests only: A8 (budget, Vectorworks lock),
  A9 (Perforce), A16 (Advisor before the third attempt).
- Not checked: `/rd-team start` typed in an interactive chat (the Product chat always ran headless), how the notification looks,
  Perforce with a real server, Vectorworks roles, Claude Code, macOS.
- Next step: the human does the live checks in `tests/live/README.md`: "Claude Code (phase 11)" and "macOS (phase 12)", and
  writes the results here. Problems become tasks of their own, with a failing test first.
- Gotchas: the Copilot CLI is an outer process that starts an inner one; a session costs 10 to 20 credits just to start and
  begins with about 25 % of its context used; when pull requests are stacked, change the base of the next one before a branch
  is deleted, otherwise GitHub closes it; macOS runners are scarce, "not acquired by Runner" means that nothing ran.
- The private repository `rd-team-demo` holds the result of the demo and can be deleted.

### Start the next session
rd-team, project C:\Users\Vladislav Zhelev\rd-team. All 12 phases are merged. Read the latest handoff in
docs\sdd\progress.md and tests\live\README.md. I did the live checks, these are the results: <results>. Find the cause of each
problem, write a failing test first, then fix the general logic.

## Handoff 2026-12-29 (phase 1 code done, macOS CI pending)
- Goal: build all 12 phases one after another without asking for approval between them. Claude Code and macOS get
  code + automated tests + live steps in `tests/live/README.md`, marked "not verified live"; the human tests them later.
- State: plugin skeleton, `tools/rdteam.py` + package `tools/rdteam_lib/` (cli.py, hook.py), tests/test_plugin.py, CI.
  Phase 1 box is not ticked: macOS CI result is missing.
- Decisions: package is `rdteam_lib` (plan says `tools/rdteam/`, which would clash with rdteam.py); plugin agents
  are started as `rd-team:team-<role>`; context % comes from `get_context_remaining`, no status line;
  `init` checks the `contextManagementTools` setting.
- Tests: `.venv\Scripts\python -m pytest` -> 4 passed. Live: `copilot --plugin-dir <repo> --allow-all --no-ask-user -s -p ...`
  in a throwaway Git folder (`%TEMP%\rdteam-spike`, can be deleted).
- For phase 2 read F:\tools\run_agent.py lines 160-510 (records, processes, keep-awake); its POSIX code reads /proc,
  which macOS does not have -> use `ps`. Lines 513-590 = budget (phase 3), 593-1147 = launch/stop/tabs (phase 5).
- Next step: check CI of the latest commit; if macOS is green tick phase 1, otherwise fix it; then phase 2.

### Start the next session
rd-team, project C:\Users\Vladislav Zhelev\rd-team. The plan is approved for all 12 phases. Read the latest handoff in
docs\sdd\progress.md, then plan.md and tests.md. Check the CI, finish phase 1 and continue with phase 2 and every following
phase without waiting for approval between phases.

## Handoff 2026-12-29 (plan written)
- State: spec approved, research accepted, plan.md approved (all phases); no code yet.
- Decisions: Copilot CLI + Windows first; Claude Code = phase 11, macOS = phase 12; stdlib-only launcher.
- Environment: Copilot CLI 1.0.129, Python 3.12.10, no Claude Code, no pytest in global Python (use `.venv`).
- Open: live checks on Claude Code and macOS, done by the human after phase 12.
- Next step: phase 1, then continue through phase 12.

## Handoff 2026-12-17 (spec done)
- State: spec.md approved; public repo https://github.com/VzhelevVector/rd-team (main, 1 commit).
- Key decisions: 5 core roles (Lead=orchestrator, Product, Builder, Verifier, Reviewer) + on-demand (Advisor,
  Researcher, Security, Domain QA, Doc-writer, Retro); plugin with .claude-plugin (Copilot CLI + Claude Code v1),
  Windows + macOS, Git + Perforce; `/rd-team` single entry + natural language; current tab -> Product, Lead extra
  tab, workers headless; memory levels state/handoff/progress/decisions + self-refresh; GOALS.md via Product after
  start; "fix the formula, not the test"; auto-merge default on; no limits now.
- Background sources: Ficheto (C:\Users\Vladislav Zhelev\Ficheto: tools/run_agent.py, docs/process/*) - do not change it.
- Next step: /sdd-research rd-team -> research.md (resolve D1 tab switch, D2 SDD default, D6 reuse of Ficheto launcher,
  plugin manifest/hooks format for both CLIs, macOS terminal launch, budget API).
