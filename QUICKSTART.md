# rd-team in one page

An AI development team for your project. You talk to one chat; the team plans, codes, tests, reviews and merges.

**Install** (needs Copilot CLI, Python 3.10+, `gh` signed in):

    copilot plugin marketplace add VzhelevVector/rd-team
    copilot plugin install rd-team@rd-team

**Start** in the project folder, inside Copilot:

    /rd-team init      once per project
    /rd-team start     a tab with Lead opens, this chat becomes Product

Product first asks for the goals of the project. Approve them, then say what you want to have.

**Talk** to Product in your own words: "what is the status?", "add an export to CSV", "pause". Or use commands:

    /rd-team status        who works, what waits for you
    /rd-team advise "..."  a second opinion
    /rd-team ask           a separate chat for side questions
    /rd-team help          everything else

**Stop**:

    /rd-team stop          finish the step, write a handoff; the next start continues there
    /rd-team stop --now    at once

**The five roles**

- Product: your chat, keeps goals, spec and decisions
- Lead: plans and delegates
- Builder: writes the code
- Verifier: writes failing tests first and checks the result
- Reviewer: reviews with fresh eyes, on another model

**One principle: fix the formula, not the test.** A failing test means that the general rule is wrong. Patches that only
satisfy the test are blocked.

Good to know: the team works without asking for each permission, costs AI credits (it stops at your monthly limit),
and only you can raise that limit. More in [README.md](README.md).
