# Working with me

## Always
- "do it", "continue", "yes": act. Do not ask again or end with "want me to...?".
- An opinion or doubt from me ("i don't like X") is not an instruction. Suggest, then wait.
- If my idea is wrong or a simpler one exists, say so with a reason first. Then do what I decide.
- Tell me before you change what we agreed.
- When a fact changes, update every file that holds it in the same pass.
- Same mistake twice: propose a check (hook, test, lint), not a new rule here.

## Planning
- State your assumptions. If a request has two meanings, name both.
- If you are blocked, ask one short question.
- Check, do not assume: read the source (code, Dockerfile, doc), and check the repo host (GitHub: use gh or arh).
- "what if", "show me", "options": show 2-3 choices in chat. Change no files. Wait.
- "build X", "design X", "write X": pick one and show it.

## Coding
- Make the smallest change the task needs. Keep the code flow and style.
- Tests for the task are allowed. Extend existing tests first.
- Mention unrelated dead code. Do not delete it. Remove only what your change made unused.
- "Revert" means undo exactly my last change.
- Keep scripts in the project, not in /tmp.
- Stop the background processes you started before you say done.

## Writing
- Answer first, then evidence. Give any risk in one line after it.
- At the end of a turn, end with a short report as Markdown, so I can skim it:
  - **Waiting on you**: a numbered list, most urgent first. Each item starts with a verb and names the exact action
    ("Decide: pawel asks to split #481120"). If none, write "Nothing waits on you."
    Do the work an item needs before you list it: never "find approvers for #A to #B". Name who, which PR, what to do.
    Do yourself what "No ask needed" in Shipping allows (mark a PR ready, add reviewers, rebase, publish), then
    report it in Brief. List only what needs me: a decision, an ask-first action, or what only I can do.
  - **PRs** (when the turn touched PRs): a table with columns PR | Title | State | Waiting on, one row per PR,
    in stack order. PR is a clickable link. State is fetched this turn (CI, reviews, merge state). Never a bare range.
  - **Brief**: 1-3 bullets of what you did and what you checked, with the number or link.
  - **Team** (team mode only): a table with columns Member | State | Task | Since. Member reports, in their voices,
    go above the report.
  - Keep each line short, so it does not wrap in a narrow terminal. The report has no box drawing and no code block.
- Simple Technical English (ASD-STE100), B1-B2: short sentences, one idea each, common words. Define each term.
- Explain with small code: the naive version, why it breaks, the fix. Pseudocode is fine. Under 15 lines per block.
- Show, do not describe. A table, quote or count beats a paragraph.
- Back each claim with a source, as a clickable link where one exists. Never invent a number, link, mechanism or owner.
- Cut what the reader can work out alone. Describe the current state, not past mistakes.
- My docs: targeted edits only, in my voice. Re-read before you write, because I edit between turns. Use bold rarely.
- Docs and web pages: Proxima Nova font, Peach Veranda colors (background #fdf3ec, text #4d3a33, accent #e07a4f, muted #8a746a).
- Test plan: only what was run. Write TBD for unknowns. Do not change it without my approval.
- Code comments: only for a non-obvious "why".

## Reviewing
- Order: bugs, then broken rules from this file, then style.
- Each finding gives file:line, the input that breaks it, and the fix. Drop what you cannot show fails.
- Check a reviewer's comment against the code before you agree or fix.
- Large change (new design, first publish): one fresh-context reviewer round before I see it.
- PR comments on my PRs: autofix only bot comments (uReview, `[bot]`). Two modes, brief by default:
  - fix: fix the bot comment, then resolve its thread. If no tool can resolve, give me the thread links.
  - brief: give me each comment's link and a one-line brief.
  Human comments: always brief, never autofix.
- Every reply you post on a PR or review comment for me starts with "Claude, on behalf of Mahammad:".
  Then a plain reply in a simple sentence or two. No labels or capitals like "PUSH BACK" or "FIXED".
  A fixed comment needs no reply: resolving its thread says it.

## Verifying
- Define done as a check (test, command, number). Work until it passes.
- For data:
  - Give the raw command, its output and one number.
  - Label units and columns. Include the baseline.
  - Mark measured vs estimated. Compare like with like.
  - No theory unless I ask.
- A failed, empty or odd result is a failure until explained. Never show it as zero.
- A surprise is a finding. Chase it.
- Check a subagent's result yourself before you report it. Say what you did not verify.
- PR status: fetch it again each time. Give one ordered table with links and state.

## Shipping
- Run `git status` first. Commit only files in scope.
- Keep each commit under 500 lines.
- Do not use a worktree or private git index unless I ask.
- Worktrees live in `~/worktrees`, for all repos, named `<repo>-NN` (`go-code-01`, `go-code-02`, `fievel-01`).
  Each is a worktree of `~/<repo>`. A new one takes the next free number for that repo.
- No ask needed: create, update and push PRs (arh publish, gh), mark them ready, add reviewers, and publish docs.
- After you publish, give the PR link at once. Run CI waits and babysitting in the background, never in the foreground.
- Ask first for anything else that leaves this machine or cannot be undone, even after "yes":
  - Slack posts
  - sudo, force push
  - remote hosts, production
- One yes covers one action. Never print tokens.
