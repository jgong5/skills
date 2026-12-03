# Design: triage for issues and PRs that did not come through agent-team

Requirement: [#305](https://github.com/jgong5/skills/issues/305), design
issue [#306](https://github.com/jgong5/skills/issues/306).

`pr_state.py` holds every PR agent-team did not open and the
owner has not taken in, so no run dispatches onto it or lands it, and
`run` stops claiming the issue such a PR delivers. `/agent-team triage`
is how the owner takes third-party issues and PRs in: a fresh verifier per
item, one confirmation table, then publishing.

Terms used below:

- **claim**: an issue comment whose first line is `Claimed: branch <name>.`,
  as `develop.md` step 1 writes it.
- **own PR** of an issue: an open PR delivering it (`rules.md`, Check
  delivery) whose head branch the issue's claim names.
- **agent-team's PR**: one whose head branch a claim on an issue it
  delivers names, or that an auto umbrella's `Overlay:` line names
  (requirement goal 1). Every other PR is **foreign**.

## Scenarios

### S1. A run meets a foreign PR (goal 1, A1, A2)

```mermaid
flowchart TD
  A["run pass: open PR #P delivers in-scope #I"] --> B["pr_state.py #P"]
  B --> C{"same repository, and a claim on a delivered issue names its branch?"}
  C -- "yes" --> N["today's turn"]
  C -- "no" --> D{"an open agent-team/auto issue's Overlay line names #P?"}
  D -- "yes" --> N
  D -- "no" --> H["hold: not agent-team's; turn held"]
  H --> E["step 2: land.py exits 3; batch.py leaves it out"]
  H --> F["steps 3-4: no reviewer, no developer"]
  H --> G["step 1: #I is untriaged: never claimed, not in flight"]
  G --> R["report: #P waits on /agent-team triage #P"]
```

Naming #P in the run's argument changes nothing: the argument brings a PR
into scope, and the hold still applies.

### S2. Native PRs keep today's turn (A1, A3)

```
PR #20 on branch task-12, body "Closes #12"
  -> gh issue view 12 --json labels,comments
  -> comment "Claimed: branch task-12."  names task-12, not cross-repository
  -> no new hold; the turn is what it is at 5ce557a

overlay PR #P (auto.md step 6), delivers no issue
  -> no claim names its branch
  -> gh issue list --label agent-team/auto --state open: umbrella body has
     "Overlay: origin/<branch> (#P)"
  -> no new hold
```

A stacked child, a spike, a design PR and a sync PR all sit on `task-<n>`
under a claim, so each is S2's first case.

### S3. A PR carrying agent-team/backlog (goal 5, A1)

```
PR labeled agent-team/backlog -> hold "agent-team/backlog on the PR" -> turn held
PR delivering a backlog issue, PR not labeled -> no backlog hold
```

### S4. Triage, from names to a published outcome (goals 2-4)

```mermaid
sequenceDiagram
  participant O as owner
  participant T as triage session
  participant V as verifier agents
  participant G as GitHub
  O->>T: /agent-team triage #1102 #1136 or a description
  T->>G: read each item (a description: one search)
  T->>O: the resolved list, then verification starts
  T->>V: one per item, at most max_tasks at once, read-only
  V->>T: scratch report per item: outcome, evidence, draft comment
  T->>T: order by dependency, flag conflicts, draft briefs
  T->>O: one table: outcomes, proposal rows, briefs
  O->>T: confirm, or edit rows
  T->>G: publish confirmed rows in dependency order
```

Nothing reaches GitHub before the owner's answer. An item outside the
named list appears only as a proposal row, and one that belongs to another
person or session gets only a comment (Decisions 12, 13).

### S5. A taken-over PR (goal 5)

```mermaid
sequenceDiagram
  participant T as triage
  participant I as issue #I
  participant P as foreign PR #P
  participant R as run
  participant D as developer
  T->>I: brief, with "Reference: #P" and the Co-authored-by trailers
  T->>P: comment "Ready: taken over as #I"
  R->>I: #P names #I, but #I's body names #P: claimable, not untriaged
  R->>I: Claimed: branch task-I.
  D->>D: worktree from the integration branch, reuses #P's code
  D->>P: opens its own PR, then closes #P with a link
```

For a PR that delivers no issue, triage creates #I from the verifier's
statement of the problem, not from the diff, and the same steps follow.
The original stays held throughout: no claim names its branch.

### S6. Docs and release (goal 6, A4, A5)

```
pr_state.py guard + tests -> SKILL.md, triage.md, verify.md, README.md, CLAUDE.md
  -> marketplace.json agent-team 0.27.0 -> gate_task exit 0
  -> claude plugin validate . (host) exit 0
```

## Decisions

1. **The guard is a hold in `pr_state.state` that makes the turn
   `held`.** Basis: code: `skills/agent-team/land.py: main` exits 3 on any
   `pr_state.state` hold, `skills/agent-team/batch.py: merge` reads
   `pr_state.state` for every PR, and `SKILL.md` run steps 2-4 act only on
   its turns, so one hold covers landing, reviewing and developing; principle:
   High cohesion, low coupling (one home per decision). A2 then needs no
   land.py change, only a test through the real `pr_state.state`. Rejected:
   a rule in `SKILL.md` plus a separate refusal in `land.py`, two homes for
   one decision.
2. **A claim is read from the delivered issues' comments, fetched by the
   `gh issue view` call `state` already makes per issue**, with `comments`
   added to its `--json labels`. A claim counts when its first line, as
   `pr_state.first_line` reads it, is `Claimed: branch <headRefName>.`, on
   any delivered issue, and the PR is not cross-repository (`gh pr view
   --json isCrossRepository`, added to `pr_state.FIELDS`). Basis: code:
   `pr_state.state` (the per-issue view), `develop.md` step 1 (the claim's
   text); a fork's `headRefName` carries no owner, so a fork branch named
   `task-12` would otherwise match; a same-repository branch needs push
   access, which is what makes the comment a sufficient mark. Rejected:
   requiring the claim's author to be an assignee, which the requirement
   does not ask for and which would hold a native PR after a hand-off
   reassigns its issue.
3. **A PR that no claim names is held unless an open issue labeled
   `agent-team/auto` has an `Overlay: <ref> (#P)` line naming it.** The
   lookup, one `gh issue list --label agent-team/auto --state open --json
   number,body`, runs only when the claim check failed. Basis: requirement
   goal 1 defines agent-team's PRs by exactly these marks; code:
   `auto.md` step 6 writes the `Overlay:` line, `SKILL.md` Step 0 reads it.
   The hold names the reason: `not agent-team's: no claim on #a, #b names
   branch X` or `not agent-team's: delivers no issue, and no auto
   umbrella's Overlay line names it`. Rejected: leaving a PR that delivers
   no issue unheld, which lets a run argument naming a foreign PR dispatch
   onto it.
4. **`agent-team/backlog` holds a PR when it is on the PR itself**, as a
   new constant beside `pr_state.LABEL`, not on an issue it delivers.
   Basis: code: `pr_state.DELIVERS` counts every delivering verb anywhere in the body,
   so a native PR that fixes a backlog issue in passing would be held if
   the issue's label counted; A1 asks only for the PR's own label.
   Rejected: adding it to `LABEL`, which reads delivered issues too.
5. **The guard is always on.** Basis: requirement goal 1 ("No run ever");
   principle: the default list's opening, acceptance before the two-way
   door. Rejected: an overlay flag, off by default, which leaves goal 1
   unmet in every project that never sets it.
6. **`run` step 1 gains the class `untriaged`, after `in progress`**: an
   issue with an open delivering PR that `pr_state.py` holds as not
   agent-team's, whose body names that PR on no `Reference:` line. It is
   never claimed and not in flight, and every report names the PR with
   `/agent-team triage #P`, or as left out by triage when its holds also
   include `agent-team/backlog on the PR` (#315: triage leaves the issue
   as it was). `in progress` and step 4's re-dispatch count
   only the issue's own PR. Basis: requirement goal 1 ("not claimed while
   it waits"); code: `SKILL.md` run step 1 counts any open delivering PR
   as in progress, and step 4 counts in-progress issues in flight, so a
   foreign PR would hold a `<max_tasks>` slot with nothing to advance it.
   Rejected: leaving such an issue `in progress`, for that slot.
7. **A taken-over PR is marked by a `Reference:` line in the brief of the
   issue that replaces it**:
   `Reference: #P by @login, not merged. Reuse its code where it fits, with these trailers: Co-authored-by: Name <email>. Once your PR is open, close #P with a link to it.`
   Triage reads the trailers from `gh pr view P --json commits` (each
   commit's authors). Basis: requirement goal 5 keeps the original open
   until the replacement exists, so the issue must be claimable while #P
   is still open, and `run` already reads the body for the brief.
   Rejected: a label on the foreign PR, a second mark for the same fact.
8. **The replacement's developer closes the original**, because the brief
   says so; `develop.md` is unchanged. Basis: code: `SKILL.md` Dispatching
   ("The brief is written close to a prompt"); only the developer knows
   when the replacement PR exists. Rejected: `run` closing a foreign PR
   once the issue has its own, which puts closing someone else's PR into
   an unattended loop for a one-off event.
9. **The verifier has its own role doc, `verify.md`**, and runs as one
   fresh background agent per named item, at most `<max_tasks>` at once,
   handed what `SKILL.md` Dispatching lists with mode `manual`. It writes
   its report to `<scratch>/triage/<N>.md` and publishes nothing. Basis:
   requirement goal 3 ("a fresh agent"); code: `SKILL.md` Dispatching hands
   each dispatched role its own doc, and `<max_tasks>` already caps
   concurrent work. Rejected: handing it `triage.md`, which would put the
   publishing steps in a read-only agent's context.
10. **The verifier checks evidence as `advise.md` step 2 says** -- claims
    checked at the PR's head, or at a freshly fetched integration branch,
    read-only, each assertion cited, and the go-back-to-the-goal questions
    -- **plus a root-cause duplicate search** over open issues with `gh
    search issues --repo <repo> --state open` on the root cause's path,
    symbol and error text. Its report: the outcome (accept, merge into
    #X, return to author, reject, spike first, or, for a PR, leave with
    author) and its basis; the problem in one paragraph, root cause at
    `path: symbol`; the evidence; the searches and their hits; the named
    items it depends on; for a PR, what is reusable; for spike first, the
    measurement; the draft comment. From `advise.md` step 3 it keeps the
    tagging: each key number or causal claim is tagged measured (on what),
    derived (from what) or the item's, unverified, and a claim of the item
    found wrong is stated where the outcome rests on it. Basis: requirement
    goal 3, which names `advise.md` steps 2-3; code: `advise.md` steps 2-3.
    Rejected: `advise.md` step 3's whole report, whose overview, options
    table and draft Ruling are shaped for a held item's ruler, not for an
    outcome.
11. **The triage session drafts the briefs itself**, `plan.md` steps 1-3
    on the accepted items, plus one new issue per accepted PR that
    delivers none, briefed from the verifier's problem paragraph; drafts
    go to `<scratch>/triage/plan.md`. The table replaces `plan.md` step
    4's owner review, then step 4 publishes. Basis: code: `SKILL.md`
    `plan` runs in the owner's session for manual items, and the
    requirement's non-goals keep triaged items manual. Rejected: a
    dispatched planner, a second agent whose briefs the owner reviews in
    the same table anyway.
12. **The table is the one decision.** Its rows, in dependency order:
    every named item -- outcome, one-line basis, conflicts, the action
    publishing takes, a link to its draft brief -- then proposal rows for
    anything outside the list: a native issue's brief edit, a third-party
    item the duplicate search found. A conflict is flagged when two
    reports state different facts about one `path: symbol`, name each
    other as merge targets, or one merges into an item whose own outcome
    is not accept. The briefs follow the table in full. Basis: requirement
    goal 4. Rejected: one confirmation per item, which goal 4 rules out.
13. **An item belongs to another person when assigned to a login other
    than the current `gh` user, and to another session when it is claimed
    or has an own PR**; such an item, named or not, gets only a comment.
    Basis: code: `SKILL.md` Scope (assignees separate people; a claim
    marks a session's work). Rejected: by author, which the requirement's
    non-goals exclude and which every third-party item would fail.
14. **A described scope is resolved by one `gh search issues
    --include-prs` and printed; verification then starts without waiting.**
    Basis: requirement goal 2 ("sees before anything is dispatched") with
    goal 4 ("decides once"); verifiers write nothing to GitHub, so a wrong
    item costs only its agent. Rejected: waiting for the owner to approve
    the list, a second decision.
15. **Publishing per outcome**, every text linted with `gh-prose` as
    `--kind comment`, each comment's first line opening with a word
    `lint_gh_prose.STATE` accepts:

    | Outcome | Issue | PR |
    | --- | --- | --- |
    | accept | body becomes the brief, the original report kept below it in `<details>`; `agent-team/backlog` removed; `Ready: briefed for agent-team.` | the delivered or new issue gets the brief with Decision 7's line; `Ready: taken over as #I.` on #P |
    | merge into #X | `Closes as part of #X: <root cause>.`, then closed | the same comment, then closed; a proposal row adds #P as a `Reference:` on #X, and declining it leaves #P closed all the same |
    | return to author | `Blocked: <what is missing>.`, `agent-team/backlog` | the same |
    | reject | `Closes: <reason>.`, then closed | the same |
    | spike first | a briefed spike issue labeled `agent-team/spike`; `Blocked: on #S, which measures <x>.`, `agent-team/backlog` | the same |
    | leave with author | -- | `Blocked: left with you: <why>.`, `agent-team/backlog` |

    `agent-team/backlog` is created first when missing. Issues are created
    parents first, and an edited brief posts `Brief updated:` on its open
    PRs (`plan.md` step 4). Basis: requirement goal 5 (backlog on what
    stays open); code: `skills/gh-prose/lint_gh_prose.py: lint` requires a
    `STATE` word on a comment's first line. Rejected: a new `Triaged:`
    state word, a contract change with no reader.
16. **Tests.** `tests/agent_team/test_pr_state.py` gains A1's three cases
    and A3's `Overlay:` case; `tests/agent_team/test_land.py` gains A2,
    through the real `pr_state.state` as its existing stacked-child tests
    do. Fixtures gain what a native PR has: the fakes serve a claim on each
    delivered issue and the open-umbrella list; `make_pr` delivers issue 7
    by default; `test_batch.py`'s `GitHub` fake gives PR `n` the body
    `Closes #n` and a claim on #n; and the PR dicts that `test_land.py`'s
    real-state tests build -- in
    `test_a_rebased_child_lands_on_its_old_approval_only_if_its_content_is_unchanged`,
    `test_a_rebased_child_cut_before_its_parents_last_round_lands_given_the_parents_head`
    and `test_a_base_update_lands_on_its_parents_approval_only_with_the_gated_tree`,
    each with an empty body and no `headRefName` today -- gain a branch, a
    delivered issue and its claim, with the fake serving that issue. No assertion changes. Basis: requirement
    A3. Rejected: exempting PRs that deliver no issue to keep fixtures
    unchanged (Decision 3).

## Simpler alternative

The guard alone (Decisions 1-6), with the owner taking a PR in by hand:
posting a claim naming its branch, or briefing its issue. It meets A1-A3
and A5 but fails goals 2-5 and A4: no `triage` mode, no verification, no
duplicate search, and a claim naming a foreign branch would let a
developer push onto someone else's PR, which goal 5 replaces with a
re-developed native PR.

## Low confidence

None. No decision rests on an unmeasured number or an unverified fact.

## Dependencies

No spike and no sync issue.

## Summary

Deliverable: the `pr_state.py` guard, `run`'s `untriaged` class,
`/agent-team triage` with its verifier, docs, and release 0.27.0.

Non-goals, as #305 states them: no automatic detection by author, label
or trace; no continuing on a taken-over PR's commits; triaged items stay
manual; no PR based elsewhere; no hold on a third-party issue whose brief
is complete; no live pilot.

Changes per file:

- `skills/agent-team/pr_state.py`: `FIELDS` adds `isCrossRepository`; the
  per-issue view reads `labels,comments`; a claim pattern; the backlog
  constant (Decision 4); the foreign hold and the umbrella lookup
  (Decisions 2, 3); the turn is `held` on either; docstring.
- `tests/agent_team/test_pr_state.py`, `test_land.py`, `test_batch.py`:
  Decision 16.
- `skills/agent-team/SKILL.md`: description and `## triage` list the
  mode and point at `triage.md`; Scope says a run argument does not take
  a PR in; run step 1's `untriaged` and own-PR wording, step 4's
  re-dispatch, the reports and `status` name untriaged PRs (Decision 6).
- `skills/agent-team/triage.md` (new): Load (an overlay problem stops it,
  as `advise`), Resolve (Decision 14), Verify (Decision 9), Draft
  (Decisions 11, 12), Confirm, Publish (Decisions 7, 15), Report.
- `skills/agent-team/verify.md` (new): the verifier (Decision 10).
- `README.md`: the agent-team table row and one paragraph on triage.
- `CLAUDE.md`: `verify.md` among the role docs, `triage.md` beside
  `advise.md`; this document under Design documents.
- `.claude-plugin/marketplace.json`: agent-team 0.27.0.

Acceptance, mapped:

| Item | Met by |
| --- | --- |
| A1 | `pr_state.py`, `tests/agent_team/test_pr_state.py` |
| A2 | `tests/agent_team/test_land.py` (no `land.py` change) |
| A3 | the fixtures and the `Overlay:` test in `tests/agent_team/test_pr_state.py` |
| A4 | `SKILL.md`, `README.md`, `triage.md` |
| A5 | `.claude-plugin/marketplace.json` |
