# rd-team – Progress

## Log

- 2026-12-17: spec.md written and approved (R1-R48, A1-A17, D1-D6). Repo created. Next: /sdd-research rd-team.
- 2026-12-17: research.md written: D1 = new_context via /clear-handoff pattern (paste /clear fallback on Claude
  Code); D2 = docs/sdd (Git), ~/SDD/<project> (Perforce); D6 = copy/adapt/rewrite table for Ficheto launcher;
  stdlib-only Python; open Q1-Q3. Next: human reviews research, then /sdd-plan rd-team.
- 2026-12-29: Q1-Q3 answered (all proposed defaults accepted). plan.md (12 phases) and tests.md written.
  Next: human approves the plan.
- 2026-12-29: plan approved for all 12 phases, including Claude Code and macOS without live checks (human tests later).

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
