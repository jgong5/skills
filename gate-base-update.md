# Design: a per-PR targeted command, and a narrowed rerun after a base move

Requirement: [#319](https://github.com/jgong5/skills/issues/319), design
issue [#320](https://github.com/jgong5/skills/issues/320) and its
[Ruling (b)](https://github.com/jgong5/skills/issues/320#issuecomment-7546702069).

Since 0.34.0 `gate_base_update` is `true` by default when `gate_targeted` is
set and does not contain `gate_task`; where this document says "unset", read
`false`.

Each PR gets a **targeted command**: the developer builds it from
`gate_targeted`, records it on the PR, and runs it as the task gate every
round; the reviewer checks it every review. With `gate_base_update: true`, a
PR that already passed `<gate_task>` and is gated again only because its
base moved runs its targeted command instead, and a batch of such PRs runs
theirs. `batch.py` decides which gate runs, from lines that trusted
commenters wrote in each PR's thread. Both keys unset, every gate runs as
today.

Since superseded in part: reviewers no longer run any gate; they read
the developer's report of each run (`review.md`, Check), and the
scenarios below that show a reviewer running one are history.

[`parallel-gate.md`](parallel-gate.md) supersedes more of it where
`landing_lock` is set beside `gate_base_update: true`: the targeted command
is the tests the PR adds or modifies, not those its change reaches
(decision 2 there, in place of #320's Ruling (b)); a batch with a PR
that falls back is refused, not gated with `<gate_task>` as S3 and S4
below show; and the orchestrator, not the developer, runs the `<gate_task>`
that S2 below falls back to. With either key unset this document stands.

## Scenarios

### S1. A round with `gate_targeted` set (goals 2, 3)

```
developer: starts from <gate_targeted>; runs it as it is, or adds the tests the
           change reaches without changing how it runs them -> command C
           runs C at H1 (the task gate)
           comment: Round k pushed H1. / Targeted command: `C`
reviewer:  checks C leaves out nothing the change plainly reaches; runs C at H1
           APPROVE @ H1.
```

With `gate_targeted` unset, the task gate is `<gate_task>` and no targeted
command is recorded, as today.

### S2. A base update under `gate_base_update` (goals 1, 5, 6)

```
tip moves; the PR needs code landed since: developer merges the tip -> H2
  batch.py gate PR --head H2
    no full pass on record   -> {"gate": "<gate_task>", "full_pass": null, "why": "no full pass"}
                                runs gate_task at H2
                                comment: Round k+1 pushed H2. / Full gate passed @ H2.
    later, tip moves again   -> H3; batch.py gate PR --head H3
                             -> {"gate": "C", "full_pass": "H2", "why": null}
                                runs C at H3
                                comment: Round k+2 pushed H3. / Narrowed gate passed @ H3: full pass @ H2, ran `C`.
                             or, C red at H3 (not pushed) -> a fix commit on top -> H4, its task gate C
                                comment: Round k+2 pushed H4. / Narrowed gate failed @ H3: full pass @ H2, ran `C`.
delta reviewer: the delta is the merge alone; runs what batch.py gate prints, and
                its verdict carries the run's line, passed or failed:
                REQUEST CHANGES @ H3: 1 blocking. / Narrowed gate failed @ H3: full pass @ H2, ran `C`.
```

The fallback is `<gate_task>`, as goal 5 and A3 fix. So under the key a
PR's first base update with no full pass on record runs `<gate_task>`
where it would run its targeted command, and that pass is the record later
reruns narrow against (the scope's "already passed ... as the task gate").

### S3. A batch (goals 1, 5, 6; A3)

```mermaid
flowchart TD
  A["batch.py merge P1 P2 --record R"] --> B{"gate_base_update: true?"}
  B -- "no" --> F0["record as today: orchestrator runs gate_task"]
  B -- "yes" --> C["per PR: full_pass S, targeted command C, APPROVE sha A from pr_state"]
  C --> D{"S and C on record, and S and A each merge onto the batch below as the PR's batch tree?"}
  D -- "every PR" --> E["R.gate = the distinct C joined by &&; each row full_pass = S"]
  D -- "any PR not" --> G["R.gate = gate_task; stderr names the PR and why"]
  E --> H["orchestrator runs R.gate on the batch commit"]
  G --> H
  H -- "green" --> L["batch.py land: posts the passed line on each open PR, then lands"]
  H -- "red, narrowed" --> Y["batch.py failed --record R: posts the failed line on each open PR"]
  H -- "red, gate_task" --> X["per-PR gates and bisection run gate_task (land.md)"]
  Y --> X
```

The per-PR and bisection gates after a red batch run `<gate_task>` and
record nothing: the requirement's non-goals leave them as they are.

### S4. Falling back (goal 5; A3)

```
batch.py gate PR --head H, or a row of batch.py merge
  no "Full gate passed @" line from a trusted commenter   -> gate_task: no full pass
  last verdict not APPROVE, or no trusted
    "Targeted command:" line before it                     -> gate_task: no targeted command an APPROVE covers
  S onto the tip conflicts (H resolved a conflict)         -> gate_task: S conflicts with the tip
  S onto the tip != H onto the tip                         -> gate_task: own change differs from S
  A onto the tip != H onto the tip                         -> gate_task: the APPROVE covers another change
batch: any row falls back                                  -> R.gate = gate_task
```

A trusted commenter is one whose `authorAssociation` is `OWNER`, `MEMBER` or
`COLLABORATOR` (decision 4); a line from anyone else is not read.

### S5. Overlay and off (goal 4; A1, A2)

```
gate_base_update unset or false  -> batch.py merge writes the record as today;
                                    batch.py land posts nothing new;
                                    a base update runs the task gate
gate_base_update: true, gate_targeted set    -> loads
gate_base_update: true, no gate_targeted     -> problem naming gate_base_update
gate_base_update: anything else              -> problem
```

## Decisions

1. **The targeted command is recorded as a line opening ``Targeted
   command: `<command>` `` in the round comment of each round that sets or
   changes it**, whenever `gate_targeted` is set; the latest such line is
   the command in force (decision 5). Basis: code:
   `skills/agent-team/pr_state.py` reads a PR's state from its thread;
   `rules.md` (The task record): the PR body is rewritten each round and
   squashed away. Rejected: a PR body section, which has no order against
   the APPROVE that must cover the command.
2. **The command is self-contained: it runs from any worktree's root**,
   the reviewer's tree and the batch's detached worktree included, so it
   names no file outside the tree. Basis: `overlay.md` (`gate_task`):
   gates run from a worktree's root; the batch gate runs in a scratch
   worktree (`land.md`, Land a batch). jgong5/ATOM's
   [`scripts/compass/gate_targeted.sh`](https://github.com/jgong5/ATOM/blob/feature/atomcompass_new/scripts/compass/gate_targeted.sh)
   is the case to keep: as it is, it selects the test files the tree's
   diff adds or edits. To add tests, a command hands it a file list
   through `COMPASS_CHANGED_FILES`, written inline, so the script's
   container, exclusions and exit codes stay its own. That list replaces
   the diff rather than extending it (code: its `_lib.sh:
   compass_changed`), so it carries the change's own files as well as the
   added tests. Rejected: a pytest argument list appended to the script,
   which it deselects (code: `gate_targeted.sh: run_tests`).
3. **The gate runs are lines too**: `Full gate passed @ <sha>.` from
   whoever ran `<gate_task>` green at that sha, and `Narrowed gate passed
   @ <sha>: full pass @ <sha>, ran `<command>`.` or `Narrowed gate failed
   @ ...` with the same fields from whoever ran a narrowed gate, so every
   narrowed run is on GitHub (goal 6). A developer's go in the round
   comment, naming each narrowed run made since the last round, at
   whatever sha it ran: a red run at a merge the developer then fixed
   never ran at the pushed head. A reviewer's go in the verdict; a batch's
   on each PR (decision 10). Basis: as decision 1. A
   targeted command's run records nothing: the scope says it does not
   count as a full pass. Rejected: recording passes only, which leaves a
   red narrowed run unnamed.
4. **Only trusted commenters' lines are read**: a comment or review whose
   `authorAssociation` is `OWNER`, `MEMBER` or `COLLABORATOR`. Basis: a
   `Targeted command:` line becomes a command the orchestrator runs, and
   a `Full gate passed` line narrows a rerun, while anyone can comment on
   a public repository; principle: High cohesion, low coupling (input is
   cleaned once, at the trust boundary); code: `gh pr view --json
   comments,reviews` returns `authorAssociation` on each entry. Rejected:
   a login list in the overlay, a second source of the permissions GitHub
   already holds.
5. **An APPROVE covers the targeted command when it is the last verdict,
   the command is the latest trusted `Targeted command:` line before it,
   and its sha passes decision 6's check against the head.** Basis:
   requirement goal 5; `review.md` (Post): a verdict names the sha it
   covers. Rejected: any recorded command, which, approved for an older
   change, misses tests the change reaches since.
6. **"Own change equals" and "no resolved conflict" are one check**: the
   full-passed sha and the head, each merged onto the same tip, give the
   same tree: `land.py: tree_check(tip, sha, expect=<head onto tip>)`.
   Basis: code: `skills/agent-team/land.py: main.same` accepts a GitHub
   rebase by the same equivalence; measured on git 2.43 in a scratch
   repository: after one and after two clean base updates the check
   passes; a head that resolved a conflict fails (the full-passed sha
   conflicts with the tip); a head with one more commit fails (the trees
   differ). Rejected: a patch-id of each sha's diff from its merge base
   plus a scan of the head's merges for conflicts, two new mechanisms
   where one exists (principle: High cohesion, low coupling).
7. **Only the latest trusted `Full gate passed` line is checked.** Basis:
   principle: KISS and YAGNI; an older pass qualifies only when the change
   went back to it. Rejected: every recorded pass, newest first.
8. **Code homes.** `pr_state.py: state` gains `full_pass` (the latest
   trusted sha) and `targeted` (decision 5's command, or null): thread
   readings. `batch.py` gains `gate(keys, s, tip, head, tree)`, returning
   the command, the full pass it rests on, and why it fell back;
   `batch.py gate PR [--head SHA] [--ref REV]` prints that as JSON;
   `merge` writes the record's `gate` and each row's `full_pass` when the
   key is on. Basis: code: `batch.py` already imports `land`, `overlay`
   and `pr_state`, and `land.py` imports `pr_state`, so git checks in
   `pr_state.py` would import in a circle; principle: High cohesion, low
   coupling. Rejected: a new `gate.py`, a file and an import for one
   function whose caller is `batch.py` (`landing-lock.md` decision 10).
9. **A narrowed batch runs each distinct targeted command once, joined by
   `&&`.** Basis: requirement goal 1; `overlay.md` (`gate_task`): join
   commands with `&&`; ATOM's script run as it is selects from the batch
   tree's whole diff, so two PRs recording it would run the same tests
   twice. Rejected: every row's command, duplicates included.
10. **`batch.py` posts the batch's run lines.** `land` posts, on each open
    PR of a record that has `gate`, before landing any, `Full gate passed
    @ <sha> in batch <commit>.`, or `Narrowed gate passed @ <sha> in batch
    <commit>: full pass @ <S>, ran `<gate>`.` A new `failed --record R`
    posts `Narrowed gate failed @ ...` the same way; `land.md` has the
    orchestrator run it when a narrowed batch gate is red, before the
    per-PR gates. Each skips a PR whose thread already has its line (a
    rerun). Posting before landing leaves a full pass on record for PRs a
    stopped landing leaves open. Basis: goal 6 and the scope's "in a batch
    gate"; code: `batch.py: base_update` already posts from code; `land.md`
    runs `land` only after a green gate. Rejected: the orchestrator writing
    the lines in prose, which nothing checks for form.
11. **The developer and the delta reviewer use `batch.py gate` only for a
    round, or a delta, whose only new commits merge the base in.** Basis:
    requirement scope ("after a base update"); any other round runs the
    task gate, so the `<gate_task>` fallback (S2) never replaces a
    targeted command on a round that changed code. Rejected: every head.
12. **`gate_base_update` takes `true` or `false`; any other value, and
    `true` without `gate_targeted`, is an overlay problem; unset is off.**
    Basis: requirement goal 4 and A2; principle: Make illegal states
    unrepresentable (a setting that would take no effect is refused when
    validated); code: `overlay.py: load` checks `INTEGER` keys the same
    way. Rejected: any non-empty value turning it on, which reads `false`
    as on.
13. **The role docs that name the task gate say "the task gate"**, defined
    once in `develop.md` (Pass the gates): the PR's targeted command when
    `gate_targeted` is set, else `<gate_task>`. Basis: code: `design.md`,
    `design-review.md`, `spike.md`, `review.md` and `develop.md` each spell
    out `<gate_targeted>` (`<gate_task>` when unset); principle: High
    cohesion, low coupling (one home for the definition). Rejected:
    rewording each copy, which keeps five definitions to drift.
14. **agent-team 0.28.0.** Basis: code: `.claude-plugin/marketplace.json`
    at 0.27.1; a minor bump for a feature (`landing-lock.md` decision 14).
    Rejected: 0.27.2, a correction's bump.

## Simpler alternative

Let the orchestrator and the developer judge "only the base moved" by
reading the diff, with no code: run the targeted command instead of the
gate when they think so. It fails A3, which asks for the choice in code
with tests, and goal 5, since nothing would refuse a narrowed rerun after a
resolved conflict an agent missed.

## Low confidence

None: every decision rests on the requirement, the code, the measurement in
decision 6, or a principle.

## Dependencies

None: no spike and no sync issue. Decision 6's equivalence was measured
during the design; this repository is not a fork.

## Summary

- **Deliverable**: a per-PR targeted command, built from `gate_targeted`,
  recorded and reviewed on the PR and run as its task gate; and an opt-in
  `gate_base_update` key under which a base update's task gate and a batch
  of PRs that already passed the full gate run targeted commands, chosen
  by `batch.py` from trusted thread lines, every narrowed run recorded on
  each PR's thread.
- **Scope / non-goals**: as #319.
- **Changes**:
  - `skills/agent-team/overlay.py`: `gate_base_update` in `OPTIONAL`;
    `true` or `false` only, `true` only with `gate_targeted` (decision 12).
    Goal 4.
  - `skills/agent-team/pr_state.py`: `state` returns `full_pass` and
    `targeted`, read from trusted entries only; docstring (decisions 1, 3,
    4, 5, 7). Goals 2, 5.
  - `skills/agent-team/batch.py`: `gate()`; the `gate` and `failed`
    subcommands; `merge` writes `gate` and rows' `full_pass` and names each
    fallback on stderr; `land` posts the passed line; docstring (decisions
    6, 8, 9, 10). Goals 1, 5, 6.
  - `skills/gh-prose/lint_gh_prose.py`: `STATE` accepts `Full gate passed`
    and `Narrowed gate passed` or `failed`, the first lines `batch.py`
    posts, as `CLAUDE.md` (agent-team) requires of every prescribed state
    line.
  - `skills/agent-team/overlay.md`: `gate_targeted`'s row reads it as the
    starting point of each PR's targeted command; a `gate_base_update` row
    recommending `gate_post_land` beside it. Goals 3, 4.
  - `skills/agent-team/develop.md`: Pass the gates defines the task gate
    and the targeted command; the round comment records the command when
    it is set or changed, and the full-pass and narrowed lines; a base
    update gates with `batch.py gate` (decisions 1-3, 11, 13). Goals 2, 3,
    6.
  - `skills/agent-team/review.md`: Check verifies the targeted command
    leaves out nothing the change plainly reaches and passes at the head,
    at every review; a delta that is a base update gates with `batch.py
    gate`; the verdict records its run's line, passed or failed (decisions
    3, 5, 11). Goals 2, 6.
  - `skills/agent-team/design.md`, `design-review.md`, `spike.md`: "the
    task gate" (decision 13). Goal 3.
  - `skills/agent-team/land.md`: Land a batch runs the record's `gate`;
    a red narrowed gate runs `batch.py failed` first; red per-PR and
    bisection gates run `<gate_task>`; `batch.py land` posts the passed
    line (decisions 9, 10). Goals 1, 6.
  - `README.md`: the overlay paragraph on `gate_targeted` and
    `gate_base_update`. Goals 3, 4.
  - `.claude-plugin/marketplace.json`: agent-team 0.28.0 (decision 14).
  - `tests/agent_team/`: tests whose names contain `base_update`, on real
    git repositories with GitHub simulated as in `test_batch.py`.
- **Acceptance**:
  - A1: every file above; the new tests add asserts and remove none.
  - A2: `overlay.py`.
  - A3: `batch.py`, `pr_state.py`; one test each: a clean base update
    narrows to the recorded targeted command; no full pass, an own change
    that differs, a resolved conflict, and no targeted command an APPROVE
    covers each give `gate_task`; a batch with one falling-back PR records
    `gate_task`, and otherwise the PRs' targeted commands joined by `&&`.
    A further test: an untrusted commenter's lines are not read.
  - A4: `overlay.md`, `land.md`, `develop.md`, `review.md`, `README.md`;
    `targeted command` in `overlay.md`, `develop.md`, `review.md`.
  - A5: `marketplace.json`.
