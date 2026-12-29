---
name: rd-team
description: "Start, stop and talk to the rd-team AI development team in the current project. Use for /rd-team and for questions about running the team."
---
`rdteam` below means: `python "<plugin folder>/tools/rdteam.py"`. The plugin folder is two levels above the base
directory of this skill.

## No arguments
Run `rdteam status` and show it in one or two lines, then this menu:
start | stop | pause | resume | status | ask | advise | init | cleanup | help

## start
1. Run `rdteam start`. If it says that there is no team in this folder, explain in one sentence what `init` does (it
   creates a git-ignored `.team` folder), ask for the test command of the project, run `rdteam init --test "<command>"`,
   then start again. If it refuses for another reason, show the reason and stop.
2. If the answer says "This chat is Product now", turn this chat into Product with a clean context:
   - If the tools `session_artifacts` and `new_context` exist: write `checkpoint.md` with the text "Fresh start. Treat
     this as the user's request: load the skill rd-team:product and follow it. The human speaks <language>.", tell the
     human in one line that Lead runs in the other tab and this chat becomes Product, and call `new_context` as the very
     last tool call.
   - Otherwise print these two lines for the human to paste: `/clear` and `/rd-team:product`.
3. If this chat is not Product, only show the status.

## Other commands
Run the `rdteam` command of the same name and show the result briefly. Before `stop --now` say that running steps are
lost, and ask first.
