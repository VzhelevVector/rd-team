# rd-team – Tests

## Strategy
1. **Unit** – launcher logic with an injected `System` (fake clock, processes, terminal, `gh`). No real tabs, no
   network, no credits.
2. **Process** – few tests with real child processes and real file locks, on Windows and macOS in CI.
3. **Consistency** – agents, skills, templates, manifests and docs agree with each other.
4. **Live** – acceptance scenarios with real CLI sessions. Run by hand, use AI credits, never in CI.

Rules:
- Each new test must fail without its change; the phase log in `progress.md` records that failing run.
- A failing test means finding the wrong part of the general logic. Tests are not weakened to pass.
- Unit tests use temporary folders only and never touch the real `~/.rd-team/` or another project.
- Process tests kill only processes they started.

## Files
| File | Covers | Phase |
|---|---|---|
| `tests/test_plugin.py` | manifests, hook output | 1, 11 |
| `tests/test_records.py`, `test_process.py`, `test_locks.py` | launcher core | 2 |
| `tests/test_config.py`, `test_budget.py` | init, team.json, budget | 3 |
| `tests/test_agents.py` | roles, core principle, models, templates | 4 |
| `tests/test_lifecycle.py` | start, status, stop, arguments | 5, 11 |
| `tests/test_mailbox.py` | messages, questions | 6 |
| `tests/test_memory.py` | state, handoff, refresh, recovery, cleanup | 7 |
| `tests/test_gate.py`, `test_delivery.py` | quality gate, merge, Perforce | 8 |
| `tests/test_docs.py` | help, README, QUICKSTART, commands named in agents and skills, metrics | 9, 10 |
| `tests/test_hosts.py` | Claude Code, choice of the tool, size of the start information | 11 |
| `tests/fakes.py` | replacements for processes, tabs, clock, credits; a real Git project | all |
| `tests/test_terminal.py` | terminal adapters | 5, 12 |
| `tests/live/README.md` | steps and expected results per A-item | 5–12 |

## Run
Setup (once, from the repo root; pytest is not in the global Python):

    python -m venv .venv
    .venv\Scripts\python -m pip install -r requirements-dev.txt

All automated tests:

    .venv\Scripts\python -m pytest

One file:

    .venv\Scripts\python -m pytest tests\test_locks.py

Live checks: start Copilot with `copilot --plugin-dir "C:\Users\Vladislav Zhelev\rd-team"` in a throwaway project
and follow `tests/live/README.md`. Record date, CLI version and result in `progress.md`.

## CI
GitHub Actions, `windows-latest` and `macos-latest`, Python 3.10 (minimum) and 3.12, on every push and PR.
