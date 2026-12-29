# rd-team – Plan

Status: all 12 phases implemented and merged (2026-12-29); open: live checks of A1 (Claude Code) and A10 (macOS) by the human
Inputs: spec.md (R1–R48, A1–A17), research.md. Test details: tests.md.

## Order and rules
- Copilot CLI on Windows first (the only host available on this machine); the code is behind adapters from the
  start. Claude Code is added in phase 11, macOS in phase 12.
- Phases run in order without waiting for approval between them; handoff and fresh context between phases. A phase is done only when its tests pass, they fail without the change, and `plan.md`
  and `progress.md` are updated.
- Launcher: Python 3.10+, standard library only. pytest is a development dependency only.
- Ficheto is read, never changed. "F:" = `C:\Users\Vladislav Zhelev\Ficheto`.
- First usable team: after phase 7. Full Copilot/Windows version: after phase 10.

## Phases

### [x] Phase 1 – Plugin skeleton and host spike
Goal: an installable plugin, and proof of the three uncertain mechanisms before anything is built on them.
Serves: R33, R34, R19; risks R-2, R-3.
Tasks:
- `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`, `skills/rd-team/SKILL.md` (stub menu),
  `hooks/hooks.json`, `tools/rdteam.py` (`hook session-start` only), `requirements-dev.txt`, `.gitignore`,
  `CHANGELOG.md`, `.github/workflows/ci.yml` (Windows + macOS).
- Spike on Copilot CLI: (a) the `SessionStart` hook injects text only when `RDTEAM_ROLE` is set;
  (b) `/rd-team` triggers the skill, and the skill can reset the tab with `new_context`; (c) context % is readable
  from a status line or from the agent itself, without changing global settings.
- Record results in research.md ("Spike results"). If a mechanism fails, change this plan before phase 2.
Tests: `test_manifest_and_marketplace_names_match`, `test_hook_injects_only_for_team_session`,
`test_hook_silent_without_role`.
Done when: plugin loads with `--plugin-dir`; (a)–(c) each have a recorded yes/no with evidence; CI is green.

### [x] Phase 2 – Launcher core: records, processes, locks
Goal: reliable knowledge of which sessions are ours and alive. Serves: R13, R27, R29, R35.
Tasks:
- `tools/rdteam/` package: `system.py` (injectable OS layer), `records.py` (atomic JSON in `.team/run/`),
  `process.py` (PID + creation time, tree, kill; Windows and macOS code), `locks.py` (file lock, global VW lock
  in `~/.rd-team/`). `tools/rdteam.py` stays the thin entry point.
Tests: `test_reused_pid_is_not_alive`, `test_kill_refuses_record_without_creation_time`,
`test_kill_only_touches_own_tree`, `test_interrupted_write_keeps_old_record`,
`test_vw_lock_blocks_second_project`, `test_stale_vw_lock_is_released`.
Done when: tests pass in CI on both OS, including a real spawned child process that is started and killed.

### [x] Phase 3 – Project setup and budget
Goal: `init` and the start guards. Serves: R25, R26, R28; A8.
Tasks:
- `config.py` (`team.json` load, validate, defaults), `init` command (detects Git/Perforce, SDD folder default per
  D2, Python >= 3.10 check, git-ignores `.team/`), `budget.py` (warn 80 000 / 90 000, stop 100 000, "unknown"
  blocks unless overridden), `templates/team.json`, `templates/GOALS.md`.
Tests: `test_init_git_defaults`, `test_init_perforce_defaults`, `test_init_keeps_existing_config`,
`test_invalid_config_names_the_field`, `test_budget_thresholds` (below, 80k, 90k, 100k),
`test_unknown_budget_blocks_without_override`, `test_alarm_once_per_level_per_month`.
Done when: `init` works in an empty Git folder and in a simulated Perforce folder; real credits are read once.

### [x] Phase 4 – Roles, templates and models
Goal: all agents exist with consistent rules. Serves: R1–R9, R17, R36–R38, R41–R48; A13.
Tasks:
- `agents/team-*.md`: lead, product, builder, verifier, reviewer, advisor, researcher, security, domain-qa,
  doc-writer, retro. `templates/roles.json`, `templates/models.json` (Reviewer and Advisor on a different model
  family than Builder), `templates/handoff.md`, `templates/state.md`, `templates/bugs.md`.
- `skills/product/SKILL.md` (Product persona for the current tab).
Tests: `test_every_agent_contains_core_principle`, `test_file_name_equals_agent_name`,
`test_roles_and_agents_match`, `test_reviewer_and_advisor_use_other_family`,
`test_handoff_template_has_all_fields`.
Done when: tests pass and each core role answers one headless smoke prompt in character.

### [x] Phase 5 – Start, status, stop
Goal: the team opens and closes safely. Serves: R10, R11, R13, R14; A2, A7.
Tasks:
- `terminal.py` (Terminal adapter: Windows Terminal; stub for macOS), `copilot_cli.py` (argument builder),
  commands `start`, `status`, `stop`, `stop --now`, `pause`, `resume`, `run-role` (headless), wrapper that records
  its own PID.
- `skills/rd-team/SKILL.md`: start flow (checks → Lead tab → current tab becomes Product).
Tests: `test_start_twice_opens_nothing`, `test_start_checks_run_before_any_tab`,
`test_stop_waits_for_handoff`, `test_stop_now_kills_only_team`, `test_copilot_argv_for_each_role`.
Done when: A2 and A7 pass live with an unrelated Copilot session that stays open.

### [x] Phase 6 – Mailbox and human questions
Goal: Product, Lead and workers exchange tasks and answers without losing any. Serves: R23, R24, R27.
Tasks:
- `mailbox.py` (inbox/outbox, `I-n`/`O-n`, an answer must reference its question), blocking/non-blocking questions
  with a default, `notify.py` (Windows toast; macOS notification code), CLI commands `ask-human`, `answer`, `send`.
Tests: `test_concurrent_writers_lose_no_message`, `test_answer_without_reference_is_rejected`,
`test_blocking_question_blocks_merge_until_answered`, `test_nonblocking_question_uses_default`.
Done when: a question from Lead shows in Product with a notification, and the answer reaches Lead.

### [x] Phase 7 – Memory: state, handoff, refresh, recovery
Goal: no session loses its place. Serves: R15, R16, R18–R20, R46; A5, A6.
Tasks:
- `memory.py` (state, handoff validation, latest handoff), session-start hook loads `GOALS.md` + `state.md` +
  latest handoff, `refresh` (handoff → new session → close old; trigger from the phase 1 result, limit
  `refresh_at` in team.json), heartbeat, reconcile on `start` after a crash or reboot, `keep_awake`, `cleanup`.
Tests: `test_incomplete_handoff_is_rejected`, `test_hook_loads_goals_state_and_latest_handoff`,
`test_refresh_closes_old_only_after_new_is_alive`, `test_start_recovers_dead_lead`,
`test_cleanup_never_deletes_decisions_or_progress`.
Done when: A5 and A6 pass live.

### [x] Phase 8 – Quality gates and Git delivery
Goal: only general, reviewed solutions are merged. Serves: R5, R6, R9, R30, R36–R38, R42, R43; A9, A12, A16.
Tasks:
- `gate.py` (runs build/tests, records commands and exit codes, reports weakened/skipped/deleted tests and changed
  expected values), `delivery.py` (auto-merge conditions; Perforce: CL description only), `worktrees.py`, counters
  for review rounds and Advisor calls, `auto-merge on|off`.
Tests: `test_gate_flags_deleted_or_skipped_test`, `test_gate_flags_changed_expected_value`,
`test_gate_fails_on_nonzero_exit`, `test_merge_blocked_by_each_condition`, `test_perforce_never_submits`,
`test_third_attempt_requires_advisor`, `test_review_round_limit_escalates`.
Done when: A12 passes live: the seeded special-case patch is blocked and the general fix is accepted.

### [x] Phase 9 – Menu, natural language, metrics, Retro
Goal: one simple entry point and measured results. Serves: R12, R21–R23, R31, R32; A3.
Tasks:
- Final `skills/rd-team/SKILL.md` (menu, help, free text in Bulgarian/English, confirmation of dangerous actions,
  `ask`, `advise`), `metrics.py`, Retro flow (proposals only, applied after approval).
Tests: `test_every_cli_command_is_in_help_and_skill`, `test_metrics_record_has_all_fields`; live prompt checks for
A3 in both languages.
Done when: A3 passes live.

### [x] Phase 10 – End-to-end demo, docs, first release
Goal: v0.1.0 for Copilot CLI on Windows. Serves: R39, R40, R45, R47; A1 (Copilot), A4, A14, A15, A17.
Tasks:
- Demo project under `tests/demo/`, full run at level M, fixes for what it reveals, `README.md`, `QUICKSTART.md`,
  version bump, install from the marketplace.
Tests: `test_quickstart_is_one_page`, `test_readme_lists_every_command`; live A4, A15, A17.
Done when: A4, A14, A15, A17 pass and a marketplace install makes `/rd-team` available.

### [x] Phase 11 – Claude Code support
Goal: the same team on Claude Code. Serves: R34, R35; A1 (Claude). Built without Claude Code on this machine; the human checks it live later.
Tasks:
- `claude_cli.py` adapter, hook output format, `/clear` paste fallback for Product, Reviewer/Advisor through headless
  Copilot when available, otherwise another Claude model with a visible warning; budget shown as "not tracked".
- README: `/rd-team:rd-team` as the entry command.
Tests: `test_claude_argv_for_each_role`, `test_reviewer_falls_back_with_warning`,
`test_hook_output_per_host`.
Done when: automated tests pass, `tests/live/README.md` has exact steps for A1–A3 on Claude Code, and README marks
Claude Code as "not verified live".

### [x] Phase 12 – macOS support
Goal: A2–A3 on macOS. Serves: R35; A10. Built without a Mac; the human checks it live later.
Tasks:
- iTerm2 and Terminal.app adapters, `caffeinate`, notification check, Automation permission help in README.
Tests: `test_terminal_chosen_from_term_program`, `test_applescript_escapes_paths_and_prompts`.
Done when: automated tests pass on macOS in CI, `tests/live/README.md` has exact steps for A2–A3 on macOS, and README
marks macOS as "not verified live".

## Acceptance coverage
A1: 10, 11 | A2: 5 | A3: 9 | A4: 10 | A5, A6: 7 | A7: 5 | A8: 2, 3 | A9: 8 | A10: 12 | A11: every phase |
A12: 8 | A13: 4 | A14, A15, A17: 10 | A16: 8

## Needed from the human
- After phase 12: live checks on Claude Code (A1–A3) and on a Mac (A10). These stay open until then.
- Live runs use AI credits; each live check is started only when its phase needs it.
