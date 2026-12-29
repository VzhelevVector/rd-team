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
