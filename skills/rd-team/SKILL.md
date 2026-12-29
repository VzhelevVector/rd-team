---
name: rd-team
description: "Start, stop and talk to the rd-team AI development team in the current project. Use for /rd-team and for questions about running the team, in any language."
---
`rdteam` below means: `python "<plugin folder>/tools/rdteam.py"`
(on macOS `python3`). The plugin folder is two levels above the base
directory of this skill. Answer in the language of the human. Do only what this page says.

What the human typed after the command decides:

- **Nothing**: run `rdteam` and show the team state in one or two lines, then the common commands.
- **A command from the table**: run it and show the result briefly.
- **Free text**, for example "how do I stop the team?" or "как да спра екипа?": find the matching command, say in one or
  two sentences what it does, show it exactly as the human can type it (`/rd-team stop`), and offer to run it. Run it at
  once only when the text is an instruction ("stop the team"), not when it is a question.

**Ask before** `stop --now` (running steps are lost), `cleanup`, `auto-merge on` and a higher budget. Say in one
sentence what will happen and wait for a yes.

| Command | What it does |
|---|---|
| `start` | opens Lead in a new tab and turns this chat into Product, see below |
| `status` | who works, what waits for the human, goals, credits |
| `stop` | every role finishes its step and writes a handoff; `stop --now` ends everything at once |
| `pause` | rest after the current step |
| `resume` | go on after a pause |
| `send lead "<text>"` | message to Lead |
| `inbox` | new messages from the team |
| `questions` | open questions of the team |
| `answer <number> "<text>"` | answers a question, for example `answer O-3 "yes"` |
| `advise "<text>"` | Advisor names two or three other approaches to a problem |
| `ask` | opens a separate chat for side questions; for a single one the built-in `/ask` is enough |
| `init` | prepares the project, see below |
| `auto-merge on` or `off` | whether Lead may merge finished pull requests |
| `budget` | AI credits used this month; `budget --stop-at <credits>` changes the limit |
| `metrics` | cost, review rounds and bugs per task |
| `add-rule <role or all> "<text>"` | adds an improvement the human agreed to |
| `cleanup` | removes files of old sessions, archives old handoffs |
| `help` | all commands and roles |

## init
Say in one sentence what it does: it creates the folder `.team`, which version control ignores. Find the test command of
the project (package file, CI file, README), let the human confirm it, then run
`rdteam init --test "<command>"`, with `--build "<command>"` if the project has to be built first.

## start
1. Run `rdteam start`. If there is no team in this folder yet, do **init** first, then start again. If it refuses for
   another reason, show the reason and stop.
2. If the answer says "This chat is Product now", turn this chat into Product with a clean context:
   - If the tools `session_artifacts` and `new_context` exist: write `checkpoint.md` with the text "Fresh start. Treat
     this as the user's request: load the skill rd-team:product and follow it. The human speaks <language>.", tell the
     human in one line that Lead runs in the other tab and this chat becomes Product, and call `new_context` as the very
     last tool call.
   - Otherwise print these two lines for the human to paste: `/clear` and `/rd-team:product`.
3. If this chat is not Product, only show the status.
