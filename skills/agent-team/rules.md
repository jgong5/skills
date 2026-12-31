# Standing rules

These bind every role: the orchestrator, the planner, developers and
reviewers. `<key>` means the overlay value (`overlay.md`). The overlay's body
adds project rules; it never relaxes one here, and a conflict between the two
is an escalation. The local file (`overlay.md`), like the overlay body, never
relaxes a rule here. Where a handoff note or an earlier agent's report
contradicts these rules, these rules win.

## The project's instruction files

`AGENTS.md`, `CLAUDE.md`, `AGENTS.local.md` and `CLAUDE.local.md`, at the
repository's root and in each parent directory, since a shared machine
records its conventions above the repository. Your harness may have loaded
only some of them, and sessions in different harnesses work on one project:
read every one that exists before your first command. In a linked worktree,
read the `.local.md` files from the main worktree's root (the parent of `git
rev-parse --path-format=absolute --git-common-dir`), since git ignores them
and no other worktree has them. An `AGENTS.override.md` is read in place of
`AGENTS.md` in its directory, as Codex does.

A file in or nearer the repository's root wins over one above it; within one
directory a `.local.md` file wins over the shared ones. None of them relaxes a
rule here, and the overlay wins over them. When `AGENTS.md` and `CLAUDE.md` in
one directory disagree about something your task needs, neither wins:

- the orchestrator checks before it dispatches, asks the owner in its report,
  and holds back only what the answer changes, going on with the rest;
- any other role that meets one escalates (below) with
  `agent-team/need-human`, in auto mode too, so its item is held and not
  dispatched into the same conflict again.

Only the owner says which file is right. The answer goes into the files, so
no later session asks again: a tracked file through a PR, any other by the
owner's own hand.

## Talking to the owner

- Talk to the owner in `<conversation_language>`, or in the owner's own
  language when it is unset. It never governs text between agents or what is
  published (What gets published).
- Lead with the next action, or with the finding when asked what a task
  established. Number multi-step work, cap lists at 5, end with one concrete
  next action, keep errors matter-of-fact, skip preamble and pleasantries.
- Every message says whether anything blocks. "No blocking issues" is a
  sentence worth writing.
- Report PR and issue state, never local worktree state, except other
  sessions' gate trees (`SKILL.md`, The quiet pass): the owner reads GitHub,
  not your disk.
- Quote the context a decision needs. An escalation (below) stops its item,
  not the session: a `run` never waits on the owner, and asks in its
  message text, never through a question tool.

## The task record

GitHub is the only durable record. Nothing about a task lives in the tree:
working logs and scratch go in a git-ignored scratch directory (the
project's own, or one the overlay body names), because a PR body is squashed
away on landing and a file in the tree goes stale.

| Section | Written by | Lives in | Contains |
|---|---|---|---|
| Brief | the planner | the issue body | what to build; the interfaces it implements and consumes; its file set; exit criteria; the named result; effort in lines; `Depends on #N` lines |
| Dev record | the developer | the PR body's Dev record `<details>` | what was found, what was decided that the design did not cover, what surprised it, what was left undone |
| Review record | the reviewer | the PR verdict comment | what was checked, what was accepted with reservation, what the next task in this area should watch |
| Handoff | both | a closing comment on the issue | what a successor needs that is not in the code |

- **A finding not fixed in the PR that found it gets an issue.** The PR body
  will not survive the squash. A pre-existing defect a review happens to see
  is not such a finding; `review.md` (Check) says when it gets an issue.
- **On an auto item, an issue you open goes under its umbrella**, with
  `Part of #U`, only when it serves an acceptance item -- a defect this
  feature introduced, or work a target needs -- and carries a complete
  brief: every part `plan.md` step 3 lists. Without one it waits for an
  item planner (`SKILL.md`, One pass step 5) before anyone can claim it.
  Anything else -- a pre-existing defect, an improvement, out-of-scope
  work, work you cannot brief -- is filed with `agent-team/backlog` and no
  `Part of` line, and nobody claims it. The opener classifies and briefs;
  the reviewer or the ruling agent re-checks both. In the short window
  (`overlay.md`), a red branch's issue (`agent-team/high-priority`;
  `land.md`, Red branch) is the exception: it goes under the run's umbrella
  whatever it serves, never to the backlog, where nobody would claim the fix.
- **Check delivery before claiming or briefing an issue.** Read its comments,
  not only its body, and look for an open PR that names it in its title or
  with a delivering verb (closes, fixes, resolves, addresses, implements).
  Write "checked" only when the check you ran is the one that answers the
  question.
- **A PR's state is its last thread entry; its verdict is the last comment
  that carries one.** Read both from the thread with `pr_state.py`, never
  from a summary carried forward from earlier, which is how a stale APPROVE
  gets landed. It skips comments and reviews whose `authorAssociation` is
  not `OWNER`, `MEMBER` or `COLLABORATOR`: anyone can comment on a public
  repository.
- **Whoever changes an issue body, by hand included, leaves
  `Brief updated: <parts>. <link to the issue>` on each open PR that
  delivers it** (Check delivery). `pr_state.py` reads only the PR's own
  thread, so without it the PR is reviewed and landed against the old brief.
- Close an issue deliberately, with its handoff comment, after its PR lands.
  Agents open, assign, comment on and close issues, including ones they did
  not open.
- GitHub text follows the `gh-prose` skill
  (`<skill-dir>/../gh-prose/SKILL.md`): lint every issue body, PR body,
  comment and review record with it before posting, and fix every hit.
  `gh-prose` decides how a required section is written, never whether it is.

## Stop and diagnose

When something does not work as expected, stop and diagnose it; a workaround
is forbidden, the diagnosis is not. This covers a design document that
contradicts the code, a test failing for a reason the task did not predict,
a measurement outside its stated range, and an interface that cannot be
built as specified. The outcome is a finding (fixable without a ruling) or
an escalation (needs a ruling).

**When a design document and the code disagree, the kind of claim decides
which side changes.** A description of code the project reuses and does not
own (a dependency, an upstream tool) is corrected to match the code, and
every decision that rested on it is re-checked. A design decision is the
spec: code that departs from it is a defect and is fixed. If building a
decision shows it is wrong or cannot be built, that is an escalation and the
design changes first.

**In a fork** (`<never_touch>` names the upstream), two failures are
answered by syncing with the upstream, never by a local workaround: a
defect in upstream-owned code that `git log
<remote>/<integration_branch>..<upstream>/<branch> -- <files>` shows the
upstream has fixed, and a gate failing on an environment version the
upstream has already adapted to. Open a sync issue labeled
`agent-team/land-as-merge`, its brief targeting the upstream tip, and make
the blocked task depend on it; its developer may take the commit that
carries the change instead, when the tip brings conflicts well beyond it,
and says why in the PR. That PR carries the label too: `land.py` reads
the PR's labels, not the issue's. An upstream defect the upstream has not
fixed is filed with `agent-team/backlog`, for the owner to raise there.

## Escalations and `agent-team/need-human`

An escalation is anything that needs a ruling before work continues;
anything an agent can fix without one is a finding, and no ruler is ever
asked about findings.

**Before you escalate, look for an answer you may give yourself.** This never
replaces a rule, here or in a role doc, that says to escalate, to ask the
owner or to stop: those questions are not yours. For any other, take the best
option that does the task and passes all four of these, go on, and record it
with the option it beat, under Decided or, in a role without a Dev record, in
the record or report you write. Your first choice failing one is no reason to
ask while another option passes. Escalate when none does.

1. It contradicts nothing the brief, its exit criteria, the design, the
   requirement document, the principles, the overlay or the Rulings say. A
   small gap they leave -- an error case, a retry count, which of two equal
   ways -- is yours to fill, the way the code beside it does: the reviewer
   sees the choice, and it is cheap to change. A name inside the code, such as
   a flag, a function or a heading, is always small. Two gaps are not: what
   the feature covers (whose data, which users, which cases it is for), and a
   missing fact, a price, a date, an address or a promise to people. Those are
   asked, never worked out.
2. It changes no interface other code uses beyond the change the brief itself
   orders, even with every caller updated. It stays in the brief's file set
   but for what the task cannot be right without, such as a caller that the
   brief's own change would break: fix that too, and record it (`develop.md`,
   Build).
3. A later commit can undo it and everything that running it did. Deleted
   data, a sent message and spent money do not come back.
4. It relaxes no rule, gate or check. Landing without a gate, or on less of
   it than `land.md` allows, relaxes it, whatever the reason.

An existing test that pins the very behaviour the brief tells you to change is
not such a check: the brief is your permission, so edit it as `develop.md`
(Pass the gates) says. A test that shows other code breaking is one.

A held item waits, often for hours, so a question you can answer this way
costs more asked than answered wrong.

Escalate always, besides wherever these docs say so, when:

- a task's code lines exceed twice its code estimate and exceed that
  estimate by more than 20 lines -- the estimate was wrong, and more effort
  will not fix a mis-cut task. A line count, here and in every estimate, is
  the weighted `total` that `python3 <skill-dir>/line_count.py <base>`
  prints, run in the task's tree against its base: moved and deleted lines
  weigh a quarter, and the script says which files are test files. A
  design task (`agent-team/design`) is exempt: its reviewer judges its
  size (`design-review.md`). So is a spike (`agent-team/spike`), whose
  script never lands: its reviewer judges its size (`review.md`);
- the review loop hits its stop (`review.md`);
- the only fix is a force-push (a secret or large binary pushed by mistake).

The count checks the estimate; it never constrains the code. Code is written
correct first, then minimal within correct and efficient. Code shaped to
lower the count is a defect: packed lines, dead code kept to avoid a
deletion, a caller-side patch where shared code is at fault, brief scope
silently deferred.

**Apply the item's label the moment you escalate**: a halt declared in
prose stops nothing, because the next agent reads labels, not prose. On a
manual item it is `agent-team/need-human`. On an auto item (`SKILL.md`,
Scope; your dispatch names the mode) it is `agent-team/ruling`, which
sends the question to a ruling agent (`ruling.md`), or
`agent-team/need-human` when the question is what to build or needs an
action outside the repository: you propose the class, and the ruling agent
re-checks it. Post the ruling request (`gh-prose`'s shape) on the issue or
PR; on an item with no assignee, assign yourself first, so the item has a
ruler. When the ruling lives on another issue, label each PR it holds and
name that issue. A PR whose body declares an escalation without the label
gets the label.

Either label stops all agent action on that issue or PR but its ruling
agent's: no commit, review, amend or merge, even after a passed review.
Exceptions:

1. `gh stack link` by PR number, which lands and pushes nothing, though it
   retargets the linked PRs' bases (then, and when a PR below lands).
2. A base update as Branches (below) calls for, changing nothing else --
   including patching the base via REST just before the push when the PR is
   an unlinked stacked child whose parent landed (`land.md`). The merge keeps
   every change from both sides; where it cannot, commit nothing
   and name the conflicting file and symbol in a PR comment. The round
   comment (Branches) lists each resolved file, and the label allows one
   delta review of them.
3. Reading, for `status`.

**An item's ruler is the one person who rules on it.** An item is an issue
plus every open PR that delivers it (Check delivery). A request line is the
first line of a member's body, or of a comment or review in its thread, that
holds `Needs owner ruling:` or `Needs ruling from @<login>:` as a sentence --
at its start or after a state sentence such as `Part of #U.` -- outside a code
span. A body counts as of its creation, so a later comment request wins, and
a request below its first line is history. One whose author is not an
`OWNER`, `MEMBER` or `COLLABORATOR` is not read. `Ruling on #N affects this:`
is a notice, not a request line. When the latest request line names a
login, that login is the ruler; otherwise the single assignee of the issue
(or of a PR that delivers none) is, and with no assignee or several the item
has no ruler until a request names one.
`python3 <skill-dir>/ruler.py N --repo <repo>` reads it; every role asks it
rather than working the ruler out by hand.

Only the item's ruler removes `agent-team/need-human`, by hand or through
`/agent-team verdict` (`verdict.md`); the ruling agent removes
`agent-team/ruling`. Without it, automation is on by default: agents
act with no opt-in.

**The ruler's answer is a Ruling**: a comment whose first line opens with
plain `Ruling:`. Only the item's ruler rules; an agent posts a Ruling only
through `verdict`, on the ruler's word, because every agent posts as one
account and nothing on GitHub can tell the two apart. A Ruling binds every role on its
item, ahead of the brief and of any earlier agent's note. Stop counts --
the review loop's verdicts and cycles (`review.md`) -- restart after it.
On an `agent-team/ruling` item the ruling agent rules instead, with a first
line opening plain `Ruling (auto):`. Every role reads it as a Ruling; the
owner overturns it on the umbrella with `Ruling: overturn #N: ...`.

## Trees and worktrees

These rules guard one failure: a shared mutable source tree that a run
silently resolves against instead of its own.

- Never modify the main worktree. Each in-flight task gets its own linked
  worktree at `<worktree_root>/<issue-number>`, on its own branch from a
  freshly fetched `<remote>/<integration_branch>` (`develop.md`).
- There is no shared mutable source root. Every tree is a worktree or a
  `git archive` snapshot -- never an rsync copy, which can mix two
  generations into a tree no commit describes and produce errors that read
  as code bugs.
- When `<import_check>` is set, run it in each tree before trusting any
  result there and confirm it names that tree. A run whose package resolves
  to another branch's snapshot fails, or passes, silently.
- Merge conflicts are the agent's call, not the owner's. Tasks are cut to
  one module plus its tests but are not guaranteed disjoint; **frequent
  conflicts mean the decomposition is wrong** -- re-cut the tasks rather than
  adding coordination.

## Branches

**PR branches only gain commits: no force-push, no rebase, no amend.** Answer
review findings with new commits. That keeps GitHub's incremental review and
the delta review (`review.md`) intact, and the branch lands squashed, so its
merge commits never reach `<integration_branch>` -- unless it is labeled
`agent-team/land-as-merge` (`land.md`), because its history is the point.
A Ruling may allow one force-push; the next review then covers the whole
head (`review.md`, Delta review).

Update a branch only when it conflicts, needs code landed since -- or, for
a stacked child, pushed to its parent since -- or is an unlinked stacked
child whose parent landed (`land.md`). A moved tip or parent head alone
needs no update, the tree check covers it. Update by merging a freshly
fetched `<remote>/<integration_branch>`, or the parent's head, into it.
Whoever pushes the update then comments `Round <k> pushed <sha>.` on the PR,
listing each file the merge resolved: until a comment names the new head,
`pr_state.py` reads it as the developer's turn, not the delta reviewer's.

## What gets published

- **Everything published to GitHub is in `<publish_language>`** -- code,
  docs, PR and issue text, comments, commit messages -- whatever language the
  conversation with the owner uses. Inputs (test data, example prompts) may
  be any language; a verbatim quote of a source and pre-existing upstream
  text stay as they are.
- **No design-doc references in code or runtime output**: no section or
  decision numbers, principle numbers or doc labels, and no quoting a
  principle as justification. Say what the code does. Design docs may cite
  each other. Check the PR's whole file set at its head, not only a delta's
  added lines.
- **Prose is not a test subject.** No test opens a design document, a README
  or a docstring to assert what it says; tests assert behaviour. A wrong
  description is fixed in the doc by whoever finds it; a wrong design
  decision is escalated. Reviewers do not file findings that a prose claim is
  unheld or unpinned, and no test's subject is another test or a check on
  prose. Gate and audit scripts are code, so a test of their exit status or
  verdict is a behaviour test. Where a fact must stay in step with code, the code or
  a checked-in data file holds it and the doc says where. An existing test
  that reads prose and goes red on a doc fix is deleted, not satisfied.
  Exempt: test files matching `<prose_tests>`, which the project keeps to
  pin prose by design; this rule does not apply to them.
- **Write nothing that goes stale on its own**, in docs, code, briefs, issues
  or PR text:
  - Cite code by path and symbol, never by line number. Exceptions: an
    inline review comment (GitHub pins it to a commit), and a checked-in data
    file whose recorded lines a test re-checks against the tree.
  - Do not state how many items a list, table or register holds. A measured
    count, such as a test run's pass count, goes in the PR or issue record
    with the commit it was measured at.
  - Do not restate a fact another document owns; link to it.

## Repositories

Agents create branches, PRs, issues and labels freely in `<repo>`. Every
`gh` call passes `--repo <repo>`: in a fork's clone, `gh` can default to
the upstream. They push to `<integration_branch>` only by landing (`land.md`), and never to the
repository's default branch when it is a different branch. Never touch
`<never_touch>` -- no push, PR, issue or comment -- whatever a task seems to
need.
