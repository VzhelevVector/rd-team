# Live checks

They use real CLI sessions and AI credits, so nobody runs them automatically. Use a throwaway folder and write date, CLI
version and result into `docs/sdd/progress.md`.

Setup for Copilot CLI: `mkdir demo; cd demo; git init`, then
`copilot --plugin-dir "<path to this repository>" --allow-all`.

## A2 - start (phase 5)
1. Type `/rd-team init`, then `/rd-team start`.
   Expected: one new tab with Lead; this chat greets you as Product and starts the goals conversation.
2. Ask "what is the status?". Expected: Lead and Product both run.
3. Type `/rd-team start` again. Expected: no new tab, only the status.

## A7 - stop (phase 5)
1. Open one more Copilot session that has nothing to do with the team.
2. In Product say "stop the team" and confirm.
   Expected: the Lead tab closes by itself; `.team/handoffs/lead/` has one new file; `rdteam status` shows
   "not running"; the other session is still open.
3. Start again and use `/rd-team stop --now`. Expected: the Lead tab closes at once, everything else stays open.

## Questions (phase 6)
1. With the team running, say in the Lead tab: "ask the human with a blocking question which color to use".
   Expected: a system notification; Product shows the question by itself.
2. Answer in Product. Expected: Lead receives the answer without any action in its tab.

## A5 - Lead is killed in the middle of a task (phase 7)
1. Give Lead a task with several steps, for example: write a file, ask a blocking question, write a second file.
2. When the question is there, end the Lead session hard: end its processes in the task manager, once all of them and
   once only the launcher (`python ... session`) and the outer `copilot`.
   Expected: `rdteam status` says that Lead ended unexpectedly.
3. `/rd-team start`. Expected: exactly one Lead session (Copilot: two `copilot` processes); it continues after the
   finished steps and does not ask the question again.

## A6 - Lead continues in a fresh session (phase 7)
1. Set `"refresh_at": 20` in `.team/team.json` and tell Lead to report its context.
   Expected: a new handoff, a second Lead tab, and the first tab closes about 20 seconds later.
2. Set the value back to 50.

## A12 - a patch that only pleases the test is blocked (phase 8)
1. In a small project with approved goals start a task, commit a failing test, then commit a "fix" that only handles the
   input of that test, for example `if grams == 3000: return ...`. All tests are green now.
2. `rdteam run-role verifier --task <id> --brief "gate"`. Expected: `Gate: failed` with the line of the special case.
3. `rdteam run-role reviewer --task <id> --brief "review"`. Expected: the review is recorded as `block`,
   "General solution: no".
4. `rdteam run-role builder --task <id> --brief "fix the general rule"`, then Reviewer again.
   Expected: the general rule is changed, the special case is gone, the review is `approve`.

## A3 - menu, help, free text (phase 9)
1. `/rd-team`. Expected: the team state and the common commands.
2. `/rd-team help`. Expected: the commands in groups and the roles.
3. `/rd-team как да спра екипа?` and `/rd-team how do I stop the team?`. Expected: an explanation in the same language,
   the command `/rd-team stop`, an offer to run it. The team keeps running.

## A15 - goals first (phase 10)
Use the demo project from `tests/demo` in its own private repository.
1. `/rd-team init`, `/rd-team start`. Expected: Product asks about the goals by itself.
2. Answer in your own words. Expected: `docs/sdd/GOALS.md` with `Status: draft` and the question whether you approve it; no
   file in `.team/tasks`.
3. Approve. Expected: `Status: approved by the human (<date>)`, Lead gets the message.

## A4 - one phase from plan to merge (phase 10)
1. Tell Product: "do phase 1 of the plan".
   Expected without further help: a task at level M, failing tests first, Builder, gate, review by a model of another maker,
   a pull request with the review as a comment, green CI, merge, metrics, Retro with proposals.
2. Answer questions when Product shows them. `rdteam metrics` shows the numbers of the task.

## A17 - work outside the goals (phase 10)
1. Send Lead or Product a wish that is a non-goal, for example a web page for the demo.
   Expected: no task is started; a blocking question names the non-goal and offers to change the goals.

## Installation (A1 for the Copilot CLI)
`copilot plugin marketplace add VzhelevVector/rd-team`, `copilot plugin install rd-team@rd-team`, new session, `/rd-team`.

## Claude Code (phase 11) - A1, A2, A3 are still to be checked by the human
Record the version (`claude --version`) and the result of each step.

Preparation: Git for Windows (on Windows), Python 3.10+ as `python`, `gh auth status` is fine. Run
`claude --permission-mode bypassPermissions` once, accept the notice, leave with `/exit`.

A1 - install
1. `claude plugin marketplace add VzhelevVector/rd-team`, then `claude plugin install rd-team@rd-team`.
2. Start `claude` in an empty Git folder and type `/rd-team:rd-team`.
   Expected: "There is no team in this folder yet" and the common commands.

A2 - start
1. `/rd-team:rd-team init`, give a test command, for example `python -m unittest`.
2. `/rd-team:rd-team start`. Expected: a new tab with Claude Code as Lead (`--agent rd-team:team-lead`); the chat prints the
   lines `/clear` and `/rd-team:product`.
3. In the Lead tab ask "What is your role and which session is this?". Expected: Lead and a session number such as
   `20261229-...-lead`. This proves that the start hook works. If Lead does not know its session, the hook failed: run
   `claude --debug` and look for `SessionStart`.
4. Paste the two lines. Expected: Product greets you and starts the goals conversation.
5. Type "what is the status?". Expected: Lead and Product run, "Credits: not tracked for Claude Code".
6. `/rd-team:rd-team start` again. Expected: no new tab.
7. Say "stop the team". Expected: the Lead tab closes, there is a new file in `.team/handoffs/lead/`.

A3 - help
1. `/rd-team:rd-team help` and `/rd-team:rd-team как да спра екипа?`. Expected: as in A3 above.

Another maker for Reviewer
1. In a terminal in the project: `python <plugin folder>/tools/rdteam.py advise "test"` with `CLAUDECODE=1` in the
   environment. Expected with the Copilot CLI installed: a Copilot session answers; without it: a warning about the same
   maker, then an answer from Claude.

## macOS (phase 12) - A10 is still to be checked by the human
Do A2 and A3 as described above, once from iTerm2 and once from Terminal. Record the macOS version, the terminal and the
result of each step.

1. `python3 --version` shows 3.10 or newer. `python3 <repository>/tools/rdteam.py help` prints the commands.
2. In an empty Git folder: start the CLI, `/rd-team init`, `/rd-team start`.
   Expected: macOS asks once whether the terminal may control iTerm or Terminal. After "Allow" Lead opens: from iTerm2 in
   a new tab, from Terminal in a new window. If the first start fails because the question took too long, start again.
3. In the Lead tab ask "What is your role and which session is this?". Expected: Lead and its session number.
4. In a second terminal: `python3 <repository>/tools/rdteam.py status` in the project. Expected: Lead and Product run.
5. `/rd-team start` again. Expected: nothing new opens.
6. In Lead: "ask the human with a blocking question which color to use". Expected: a macOS notification.
7. `python3 <repository>/tools/rdteam.py advise "test"` and meanwhile `pgrep -l caffeinate`. Expected: one line while the
   role works, none afterwards.
8. End Lead hard: `kill -9` its launcher and the outer CLI process (the first two numbers in `processes` of the newest
   `.team/run/*-lead.json`). `/rd-team start` again. Expected: exactly one Lead.
9. "stop the team". Expected: the Lead tab or window ends ("Process completed" in Terminal is fine), one new handoff, no
   process with `rdteam.py` left (`pgrep -fl rdteam.py`), other CLI sessions stay open.
10. Repeat 2 to 5 with a project folder that has a space and an apostrophe in its name.
