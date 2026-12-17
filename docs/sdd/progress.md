# rd-team – Progress

## Log

- 2026-12-17: spec.md written and approved (R1-R48, A1-A17, D1-D6). Repo created. Next: /sdd-research rd-team.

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
