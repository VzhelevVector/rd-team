# rd-team – Research

Date: 2026-12-17. Inputs: spec.md (R1–R48, A1–A17, D1–D6), Ficheto launcher (read-only), Copilot CLI 1.0.126 /
Claude Code docs, macOS/Windows/GitHub docs. "F:" = `C:\Users\Vladislav Zhelev\Ficheto`.

## 1. Plugin packaging (R33, R34, A1)
- One repo serves both CLIs with the **legacy Claude-style manifest**: `.claude-plugin/plugin.json` (`name`,
  `version`, `description`, `author`, `repository`, `license`, path fields) + `.claude-plugin/marketplace.json`
  (`name`, `owner.name`, `plugins[{name, source}]`). Copilot reads `.claude-plugin/plugin.json`; do **not** add a
  root Agent-Plugins `$schema` manifest (it wins and changes component locations).
  Sources: docs.github.com/en/copilot/reference/copilot-cli-reference/cli-plugin-reference,
  code.claude.com/docs/en/plugins/manifest-reference, …/plugins/create-marketplace.
- Default layout next to `.claude-plugin/`: `agents/`, `skills/<name>/SKILL.md`, `hooks/hooks.json`, `.mcp.json`.
  `${CLAUDE_PLUGIN_ROOT}` = install root, also set by Copilot for plugin hooks → launcher path in hooks/skills.
- Install: Copilot `copilot plugin marketplace add VzhelevVector/rd-team` + `copilot plugin install rd-team@rd-team`,
  update `copilot plugin update rd-team`. Claude `/plugin marketplace add …` + `/plugin install rd-team@rd-team`
  (shell: `claude plugin …`). Dev: `--plugin-dir <repo>` in both. Hosted updates need a `version` bump.
- Entry command: `skills/rd-team/SKILL.md` → `/rd-team` in Copilot; in Claude Code it is `/rd-team:rd-team`
  (bare `/rd-team` only as non-conflicting alias) → README must show both; A1/A3 test both.

## 2. Agents (R1, R2, R35, A13)
- Both accept Markdown + YAML frontmatter (`name`, `description`, `tools`, `model`). Copilot: `.md` or `.agent.md`,
  identity = **file name**, precedence personal → project → plugin. Claude: identity = frontmatter `name`,
  precedence project → personal → plugin. → File name == `name` == `team-<role>`; `team-` prefix avoids collisions.
- `tools` and `model` values are host-specific. Decision: agent bodies shared; host-specific frontmatter kept
  minimal (no `tools`/`model` in files) and model chosen by the launcher per host (`--model`), table in
  `templates/models.json` (thin adapter, R35).
- Model families (D4): Copilot offers Claude + GPT + Gemini → Builder `claude-opus-5.5`, Reviewer/Advisor GPT
  family (e.g. `gpt-6.x-sol`). Claude Code supports **only Anthropic models** (gateway to others unsupported).
  → On Claude Code the Reviewer/Advisor runs via headless `copilot -p` if Copilot is installed, otherwise a
  different Claude tier with a visible warning (see Open question Q1).

## 3. Hooks and session start (R19, R46)
- Claude: PascalCase events (`SessionStart`, `UserPromptSubmit`, `PreToolUse`, `Stop`), matcher groups, `command`;
  stdout of `SessionStart` is added to context. Copilot: native `sessionStart`, `userPromptSubmitted`,
  `preToolUse`, `agentStop`, fields `bash`/`powershell`, **also recognises Claude event names**; `sessionStart`
  injects context via JSON `{"additionalContext": "..."}`.
- Plan: one `hooks/hooks.json` in Claude format calling `python ${CLAUDE_PLUGIN_ROOT}/tools/rdteam.py hook
  session-start`; the script detects the host (env/input shape) and prints plain text (Claude) or
  `additionalContext` JSON (Copilot). The hook injects only when the session is a team session (env
  `RDTEAM_ROLE` set by the launcher) – normal sessions stay untouched. Must be verified on both hosts early
  (risk R-2). Doc conflict: prompt-hook output in Copilot – use only `sessionStart`.

## 4. Launching sessions (R10, R11, R13, R35)
- Headless: `copilot -p "<prompt>" --agent team-<role> --model <m> --allow-all --no-ask-user
  --output-format json --log-dir <dir>` (+ `--usage-output-file`, `--name`, as in F:\tools\run_agent.py:606-620);
  exit 0 ok, 130 Ctrl+C, 143 SIGTERM. Claude: `claude -p "<prompt>" --agent team-<role> --model <m>
  --permission-mode acceptEdits|bypassPermissions --output-format stream-json`.
- Interactive tab: `copilot -i "<prompt>"` / `claude "<prompt>"` inside a tab opened by the terminal app.
  Resume: `--resume <id>` (both); `--session-id <uuid>` (both) lets the launcher fix the id up front.
- Windows tab: `wt -w 0 new-tab --title <t> -d <dir> <argv>` (F:\tools\run_agent.py:622-625); note `-w 0` = most
  recently used WT window.
- macOS tab: iTerm2 `tell current window to create tab with default profile command "…"`; Terminal.app
  `do script "…"` (opens a **window**; a tab needs System Events Cmd+T + Accessibility permission → avoid).
  Choose by `$TERM_PROGRAM` (`iTerm.app` / `Apple_Terminal`) as a hint; fallback: new Terminal window.
  First run triggers the macOS Automation permission prompt – README troubleshooting.
- PID: the PID of `wt.exe`/`osascript` is useless. Proven pattern (Ficheto `--inside <id>`,
  run_agent.py:711-748): the tab runs the launcher wrapper, which records its own PID + creation time and then
  starts the CLI as a child → reuse on both OS.

## 5. D1 – current tab becomes Product (R11, A2)
- Proven mechanism: `/clear-handoff` AUTO mode (`C:\Users\Vladislav Zhelev\.copilot\skills\clear-handoff\SKILL.md:20-30`):
  write `checkpoint.md` with the next prompt, then call `new_context` as the last tool call → same tab, fresh
  context. **Chosen for Copilot:** `/rd-team start` runs the launcher checks, opens Lead, writes the Product start
  prompt to the checkpoint and calls `new_context`; the first turn reads it and acts as Product.
- Fallback (Claude Code – no model-callable clear – or `new_context` unavailable / model mismatch): print one
  ready line `/clear` + `/rd-team:product` (PASTE mode of the same skill). Product persona lives in a skill
  `skills/product/SKILL.md` (plus agent `team-product` for the headless/tab case).

## 6. D2 – default SDD folder (R26)
- Git projects: `docs/sdd/` in the repo (same as Ficheto and rd-team itself; versioned, reviewed in PRs).
- Perforce projects: `~/SDD/<project>/` (matches the user's existing `C:\Users\Vladislav Zhelev\SDD\<feature>`
  workflow; nothing added to the depot). Both configurable in `.team/team.json` (`sdd_dir`).

## 7. D6 – reuse of the Ficheto launcher (F:\tools\run_agent.py, ~1500 lines, pytest-covered)
| Component | Ficheto lines | Decision |
|---|---|---|
| Role table, prompt composition | 98-139, 593-604 | COPY → data in `templates/roles.json` |
| Runtime folder, atomic JSON records | 160-200 | ADAPT (`.ficheto/` → `.team/`; global part in `~/.rd-team/`) |
| PID + creation time, process tree, kill | 203-495, 762-859 | ADAPT: keep Windows ctypes/Toolhelp; add macOS (`ps -o lstart=,ppid=` or libproc via ctypes) |
| Detached spawn | 365-376 | COPY (already handles non-Windows) |
| Budget model/status/alarm once per month | 513-590 | COPY |
| Credits read: `gh api /copilot_internal/user` → `quota_snapshots.*.credits_used` | 348-356, 548-553 | COPY (undocumented endpoint, see risk R-1) |
| Copilot argv, usage file | 606-620 | ADAPT + add Claude argv builder |
| wt tab, tab-close helpers | 622-625, 1015-1147 | REWRITE behind a `Terminal` adapter (WT / iTerm2 / Terminal.app) |
| keep_awake (SetThreadExecutionState) | 496-508 | ADAPT: Windows as is, macOS `caffeinate -i -w <pid>` |
| Toast (PowerShell WinRT) | ~330-346 | COPY for Windows; macOS `osascript display notification` |
| Inbox/outbox (`I-n`/`O-n`, `re:`), locks with 5 s retry | 1149-1332 | COPY semantics; lock via sidecar file + `msvcrt`/`fcntl` |
| Refresh + heartbeat | 1343-1383 | ADAPT (add context-% trigger, §8) |
| Merge gates, settings (protected paths) | 1385-1452 | COPY; add Perforce path = CL description only |
| Reboot recovery | none (manual `--relaunch`, F:\docs\process\HUMAN.md:28-35) | NEW: reconcile `.team/run/*` on `start` |
- Lessons: answers must reference `re: O-n` or merges block (F:\docs\process\liaison-link.md:64-69) → enforce in
  the CLI command, not in prompts; review rounds capped at 2 fix rounds then human (F:\docs\process\phase-cycle.md:33-44)
  → R9 default 3; kill refuses records without creation time (F:\docs\process\launcher.md:38-49) → keep.
- Stdlib only (no psutil/portalocker): plugins cannot install pip packages; Ficheto proves stdlib suffices on
  Windows. psutil may be used if present (optional).

## 8. Self-refresh trigger (R18, A6)
- Both CLIs pass `context_window.used_percentage` and `session_id` to the **status-line command** (Claude
  `statusLine`, Copilot `statusLine.command`). The launcher installs no global setting; team sessions start with
  a status-line script (per-session config/env) that writes `.team/run/<role>.ctx`; Lead/launcher watches it.
- Inside Copilot sessions the agent can also call `get_context_remaining` itself. Not a built-in trigger in
  either CLI → must be designed and tested (risk R-3). A6 uses a forced threshold (env `RDTEAM_REFRESH_AT`).

## 9. Budget (R28, D3, A8)
- Copilot: Ficheto's `gh api /copilot_internal/user` works today for this user. Documented alternatives:
  REST `/users/<u>/settings/billing/premium_request/usage` (personally billed only, classic PAT; org/enterprise
  seats excluded) and SDK `account.getQuota`. Keep Ficheto method + fallback "unknown" → block start unless
  the human overrides (as Ficheto).
- Claude Code: no account-wide API (`/usage`, ccusage = local estimates) → per D3 budget check is skipped on
  Claude Code, shown as "not tracked".
- Global state in `~/.rd-team/budget.json` (shared by all projects, R28).

## 10. Locks, processes, notifications (R13, R15, R24, R29)
- Global VW lock + budget state in `~/.rd-team/` with sidecar lock file; `msvcrt.locking` (Windows) /
  `fcntl.flock` (macOS); writes via temp file + `os.replace`. Stale lock = owner PID+creation time not alive.
- Keep-awake: Windows `SetThreadExecutionState(0x80000001)` (clear on same thread); macOS `caffeinate -i -w <pid>`.
- Notifications: Windows WinRT toast via PowerShell (no BurntToast); macOS `osascript -e 'display notification …'`.

## 11. Test infrastructure (A11, A13, A14)
- pytest, stdlib-only launcher with an injectable `System` (Ficheto pattern: F:\tests\test_run_agent.py:125-674
  covers flags, PID reuse, VW lock, budget, mailbox concurrency, heartbeat, refresh, merge).
- Consistency tests: every `agents/team-*.md` contains the core principle text (A13); file name == `name`;
  every role in `roles.json` has an agent; manifest/marketplace names match; QUICKSTART ≤ ~40 lines (A14).
- CI: GitHub Actions matrix `windows-latest` + `macos-latest`, Python 3.12, `python -m pytest -m "not live"`
  (free for public repos). Live flows (A2, A4–A10, A12, A15–A17) are manual/`live` acceptance scripts.

## 12. Risks
- R-1 `copilot_internal/user` is undocumented and may change → fallback to "unknown", parser unit-tested.
- R-2 Shared hooks.json behaviour differs between hosts → spike in phase 1 on both CLIs before building on it.
- R-3 Context-% trigger depends on status-line support per host/version → fallback: role self-checks at each step end.
- R-4 macOS Automation/Accessibility prompts and no macOS machine for live tests (A10) → CI unit tests + manual check.
- R-5 Claude Code `/rd-team:rd-team` naming vs A3 wording.
- R-6 Multi-agent token cost (~15x) vs the 100 000 credit cap → level S/M default, headless workers short-lived.
- R-7 `wt -w 0` may open Lead in another WT window → pass the window id/name from the start tab if available.

## 13. Answered questions (human, 2026-12-29)
- Q1 Claude Code without Copilot: Reviewer/Advisor run on another Claude model with a visible warning.
- Q2 On Claude Code the entry command may be `/rd-team:rd-team` (alias `/rd-team` when free).
- Q3 Python 3.10+ is required on both OS and checked by `init`.

## 14. Spike results (2026-12-29, Copilot CLI 1.0.129, Windows)
- (a) YES. The Claude-format `hooks/hooks.json` runs in Copilot. With `RDTEAM_ROLE` set the model quoted the injected
  text, without it the answer was NONE. The hook needs a `powershell` override: `${CLAUDE_PLUGIN_ROOT}` is not an
  environment variable in PowerShell.
- (b) YES. `/rd-team` runs `skills/rd-team/SKILL.md`. `new_context` is callable and the turn continues from
  `checkpoint.md` in the same session, but the model still knew a fact from the earlier user message: the reset is not
  proven to be a fully clean context. Tested headless only; the interactive tab is checked in phase 5.
- (c) YES, from the agent: `get_context_remaining` returns `fraction_remaining`. The status line is a global setting
  only, so it is not used. The tool needs the user setting `contextManagementTools` (default false) -> `init` checks
  it; without it roles refresh at every finished task and the start flow uses the `/clear` paste line.
- Plugin agents are named `rd-team:team-<role>` (`--agent rd-team:team-lead`), not `team-<role>`.
