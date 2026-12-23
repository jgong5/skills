# Design: full gates outside the landing lock, a short check inside it

Requirement: [#343](https://github.com/jgong5/skills/issues/343), design
issue [#344](https://github.com/jgong5/skills/issues/344), whose nine
decisions the owner confirmed on 2026-12-23. Decisions 1-9 below are those
nine, checked against the code; decision 5 marks where it goes beyond the
confirmed text. Decisions 10-18 fill what they leave open.

The full gate runs inside the landing lock today, so landing goes at the
gate's speed. Measured 2026-12-19 to 12-22:

| | jgong5/ATOM | project B |
|---|---|---|
| Landing lock held | 98% of 45.8 h | 99% of 64.6 h |
| Lock window p50 / p90 | 47 / 116 min | 97 / 135 min |
| PRs landed per window over 5 min | 1.65 | 1.41 |
| Merges per hour | 1.6 | 0.9 |

Narrowing by `gate_base_update` did not shorten the window: on project B
narrowed windows have p50 88 min against 97 min for full ones, because the
targeted command is nearly the full gate, and on ATOM 23 of 55 recorded
targeted commands are the full gate script itself.

The **short window** is the mode this design adds: on when the overlay sets
both `landing_lock` and `gate_base_update: true`. In it every PR passes the
full gate before it meets the lock, the lock covers only the merge and the
PRs' own tests, and a gate on the landed tip finds what those tests miss.
The cost the owner accepted: the integration branch can be red between a
landing and the post-land gate that finds it.

## Scenarios

### S1. The ordinary landing (goals 1, 2)

```mermaid
sequenceDiagram
  participant O as orchestrator
  participant T as PR thread
  participant L as landing lock
  participant B as integration branch
  O->>O: full gate at the PR's head, in a gate slot
  O->>T: "Full gate passed @ head."
  Note over T: reviewer posts APPROVE @ head
  O->>L: batch.py merge: take the lock
  O->>O: merge onto the tip, own change == the gated change
  O->>O: run the record's gate, the PRs' own tests, on the batch commit
  O->>B: batch.py land: land each PR
  O->>L: release
  O->>B: post_land.py start: pending on the tip
  O->>O: post-land gate, in a gate slot
  O->>B: post_land.py finish: success or failure on that commit
```

### S2. A PR that cannot take the short path (goal 1; A1)

```
batch.py merge P1 P2 P3 --record R      P2 has no full pass
  -> exit 3 "#2: no full pass"; no record; the lock it took is released
batch.py merge P1 P3 --record R         -> the others land without P2,
                                           and without a PR stacked on P2
P2's reason decides what the run does, outside the lock:
  no full pass                            -> full gate at P2's head
  own change differs from the full pass   -> full gate at P2's head
  the full pass conflicts with the tip    -> full gate at P2's head, which
    (the head resolved a conflict)           holds the resolution
  no targeted command an APPROVE covers   -> REQUEST CHANGES: record one
  the targeted command contains gate_task -> REQUEST CHANGES: name its tests
  (exit 4) P2 conflicts with the batch    -> REQUEST CHANGES: merge the tip
later pass: batch.py merge P2 --record R  -> lands
land.py P2 on its own                     -> exit 3: land it through batch.py
```

### S3. Full gates and their results (goal 1)

```mermaid
flowchart TD
  A["each pass, for each PR whose turn is land, then reviewer: batch.py gate PR"] --> B{"why names a missing full pass?"}
  B -- "no" --> Z["no full gate needed"]
  B -- "yes" --> C{"the head's last gate comment, not answered since?"}
  C -- "Full gate failed" --> Y["approved head: REQUEST CHANGES; else wait for the developer"]
  C -- "Blocked: the branch is red" --> W{"its tests, on the current tip"}
  W -- "any red" --> N["next pass"]
  W -- "all pass, or are not there" --> V{"and at the head"}
  V -- "any red" --> M["REQUEST CHANGES: merge the tip"]
  V -- "all pass" --> D
  C -- "none" --> D{"a free gate slot, of gate_jobs?"}
  D -- "no" --> N
  D -- "yes" --> E["gate_task at the head, in the background"]
  E -- "green" --> P["comment: Full gate passed @ head."]
  E -- "red" --> F{"each failing test, on the tip"}
  F -- "some pass or are not there, or this head was Blocked before" --> G["comment: Full gate failed @ head: tests."]
  G --> Y
  F -- "all fail" --> H["comment: Blocked: the branch is red @ tip: tests."]
```

### S4. The short check is red (goal 2)

```
R.gate red on the batch commit
  -> batch.py failed --record R      "Narrowed gate failed @ ..." on each PR
  -> batch.py unlock <R.lock>        the lock goes first
  -> outside the lock, each PR whose own command failed, alone: scratch
     worktree at R.tip, git merge <the PR's approved sha>, its command;
     then each test that failed, on its own:
       red alone, red at R.tip     -> the branch's: "Blocked: the branch is
                                      red @ R.tip: ..." and wait (decision 13)
       red alone, green at R.tip
         or not there              -> REQUEST CHANGES @ head: 1 blocking.
       green alone                 -> the PRs collide: run it on each commit
                                      of git rev-list --first-parent
                                      R.tip..R.commit, oldest first; the PR
                                      whose commit first turns red gets
                                      REQUEST CHANGES: collides with #<PRs
                                      below it>, which this pass lands first
       green on each of those too  -> a flake: finding issue, batch again
```

A PR's new test is not at `R.tip`, so its red is the PR's own (decision 15).
A PR with both kinds of red gets the REQUEST CHANGES. A `Blocked:` PR joins
no batch until its wait ends (decision 13); `batch.py merge` does not check
that, since a batch that takes one only meets the same red. When the PRs
below a colliding one do not land after all, its developer finds nothing to
fix on the tip and answers with the unchanged head, and the next batch
judges it again. A session that ends before the verdicts loses nothing: the
next pass meets the same red.

### S5. The post-land gate is red (goal 3; A2, A3)

```mermaid
flowchart TD
  A["gate red at T: post_land.py renew T, still pending"] --> B{"each failing test, again at T"}
  B -- "green" --> F["flaky: finding issue"]
  B -- "red" --> C{"at the current tip"}
  C -- "green or not there" --> X["already repaired: drop it"]
  C -- "red" --> D{"at post_land.py last-green"}
  D -- "red" --> F2["environment: finding issue"]
  D -- "green or not there" --> E["git bisect --first-parent with all that are left; those red at the culprit are its own; again with the rest"]
  E -- "culprit is PR P" --> G["batch.py revert P --tests ... --record F: lock, revert commit, PR #R"]
  E -- "none, a revert, or no PR" --> S["pause: S8"]
  G -- "exit 0, no PR: another run reverted P" --> X
  G -- "exit 6: another run is landing" --> K["next pass: renew T"]
  K --> C
  G -- "conflict, exit 4" --> S
  G -- "ok" --> H{"P's failing tests on the revert commit"}
  H -- "red" --> U["close #R, unlock"]
  U --> S
  H -- "green or not there" --> L["batch.py land --record F: lands #R, releases the lock"]
  L -- "exit 0" --> I["follow-up: S6"]
  L -- "exit 4 or 6: the tip moved or the lock is lost" --> K
  L -- "exit 3 or 5: held, or GitHub refuses it" --> U
  F --> Z["every test has its outcome on GitHub: post_land.py finish T failure"]
  F2 --> Z
  X --> Z
  S --> Z
  I --> Z
```

With several culprits, the newest is reverted first. The wait for another
run's window ends: a window is minutes, and a dead one's lock goes stale.
When the session ends part-way:

```
ended                       a later pass of any run reads        and does
before finish T             pending on T, older than             start on the tip:
                            landing_lock_hours                   red again -> S5 anew
with #R open, not landed    the same                             S5 anew; batch.py revert P
                                                                 closes the old #R
with #R landed              batch.py reverts: #P by #R,          the follow-up's missing
                            follow-up missing                    steps (S6)
```

### S6. The follow-up of a revert, and the reland (goal 3)

```
follow-up, after #R lands, or when batch.py reverts lists it; each step is
skipped when it is already there:
  1. "Brief updated: ..." on each carrier (S9)
  2. "Reverted: #P by #R." + #R's list of failing tests, on P's issue
     a comment there naming another #R -> also agent-team/need-human and a
     request to its ruler
     P delivers no issue -> open a finding issue first, then comment on P
  3. reopen its umbrella when that is closed
  4. reopen P's issue: last, so a closed issue shows the follow-up is not done
P's issue: open again, assigned, still "Claimed: branch task-<n>.", no PR open
  -> run step 4 dispatches its developer, ahead of new claims
developer, on task-<n> (from refs/pull/<P>/head when the branch is gone):
  P landed squashed  -> merge the tip: the change is kept
  P landed as merge  -> merge the tip, then git revert <#R's commit>:
                        the merge alone drops the change
  -> fix; targeted command = the PR's tests + the tests the comment names
  -> new PR: a new thread, no full pass, so S3 gates it on a tree that
     holds what it collided with
```

### S7. Two machines after a landing (A2)

```mermaid
sequenceDiagram
  participant A as run A
  participant S as statuses on the branch
  participant B as run B, other machine
  A->>S: start: tip T1 has no result, none pending
  A->>S: pending on T1
  B->>S: B lands, tip is T2, start
  S-->>B: pending on T1, younger than landing_lock_hours
  Note over B: exit 6, the next pass of any run tries again
  A->>S: finish T1 success
  B->>S: start: pending on T2
  Note over B: had A died, T1's pending is stale after landing_lock_hours and B takes over
```

### S8. Landing is paused (goal 3; A3)

```
S5 finds no culprit, a revert, or a commit of no PR; or the revert conflicts,
leaves its tests red, or cannot land
  -> open an issue labeled agent-team/stop-landing and agent-team/need-human,
     "Needs ruling from @<ruler of P's item>: ..." (no P: Needs owner ruling)
every run, every machine:
  batch.py merge / batch.py land / land.py  -> exit 3 "landing paused by #I"
  batch.py revert, and land of its record   -> goes on
  gates, reviews, development               -> go on
the ruler rules and closes #I               -> the next pass lands again
```

### S9. An open PR carries the reverted change (goal 3)

```
Q was stacked on P: Q's branch holds P's commits; P landed squashed, then #R
  Q merged onto the reverted tip = P's change is back, under Q's approval
batch.py revert P, and batch.py reverts, print "carriers": [Q]
  -> "Brief updated: Depends on. #P was reverted by #R. <P's issue>" on Q
  -> pr_state.py holds Q and gives its developer the turn
  -> developer, at once: Q needs P's change -> sets Q's base to P's branch,
       pushed again from refs/pull/<P>/head when it is gone: Q is a stacked
       child again, and P's new PR opens on that branch
     Q does not -> merges the tip into Q first; then, only if P's change is
       still in Q's own diff, cherry-picks #R's commit, the inverse of P
       (without the merge, a Q that had merged P's landed commit removes
       P's change again when it lands after the reland)
     the round comment that follows answers the note: Q is no carrier then
P's issue is closed instead of relanded -> the Ruling that closes it reaches
  Q, which depends on it (verdict.md, Act)
```

### S10. Lines that are not read (A4)

```
outsider's comment, review or issue body: "Needs ruling from @x: ..."  -> ruler.py skips it
"Targeted command: `pytest tests/a`"                                   -> read
"Targeted command: `pytest tests/a` (adds `b`)"                        -> not read
```

### S11. Either key unset (A5)

```
batch.py merge            -> records gate_task on a fallback, as today
land.py PR                -> lands a PR on its own, as today
batch.py, land.py         -> never look for a stop-landing issue
post_land.py start        -> exit 2: the short window is off
role docs                 -> the 0.29.1 path: batch gate, red batch, quiet-pass gate
```

### S12. Release (A6, A7)

```
code, tests, docs -> marketplace.json agent-team 0.30.0 -> gate_task exit 0
  -> claude plugin validate . -> scratch-config install: 0.30.0, 2 skills
```

## Decisions

1. **The orchestrator runs full gates in the background, at most `gate_jobs`
   at once per machine, approved PRs first, then PRs in review.** With one
   slot, approved PRs win and review-time gating stops by itself. Each
   machine's local overlay sets `gate_jobs`. Basis: code:
   `skills/agent-team/overlay.py: load` defaults `gate_jobs` to `max_tasks`,
   which counts tasks, not gates, and `skills/agent-team/overlay.md` lets
   the local file override it. Rejected: the developer runs the full gate
   before review, which gates heads a review then changes, and no one caps
   how many run on a host.
2. **The targeted command is the tests the PR adds or modifies**, plus, for
   a reland, the tests its `Reverted:` comment names. A PR that touches no
   test names the one closest existing test. One that selects more is a
   blocking review finding, as one that selects less is. It still runs tests
   the way `gate_targeted` does (environment, exclusions, exit codes). This
   replaces, in the short window, the scope the Ruling on #320 set. Basis:
   goal 2; S3 runs the full gate before every landing, which covers the
   existing tests that Ruling reached for. Rejected: keeping that scope,
   whose narrowed windows measured 88 min against 97.
3. **`batch.py gate` rejects a targeted command containing `gate_task`**, as
   a plain substring. Basis: A1; code: `skills/agent-team/batch.py: gate` is
   the one place that picks a PR's gate, and `merge` calls it. The substring
   also matches a `gate_task` that is only a runner's name (`pytest`), and
   then no PR lands; the exit names the reason, and `overlay.md` says to
   pick a `gate_task` that `gate_targeted` does not contain. Rejected:
   comparing whole commands, which misses the same gate behind an
   environment prefix or with a flag added.
4. **No new overlay key: both keys together turn the short window on**, and
   everything here except decisions 9, 11 and 12 depends on it, decision 2's
   scope included. An older agent-team stops on a key it does not know;
   without one, old sessions go on under the same lock, still gate inside
   it, and do not see a pause. Basis: goals 1 and 4, A5; code:
   `skills/agent-team/overlay.py: parse` reports an unknown key as a
   problem. Rejected: a `short_window` key, which stops every session that
   has not upgraded.
5. **The post-land gate is `gate_post_land`, else `gate_task`, recorded as
   the commit status `agent-team/post-land` on the tip it ran at.**
   `post_land.py start` posts `pending` unless one younger than
   `landing_lock_hours` is on a recent commit (exit 6) or the tip already
   has a result (exit 3); an older `pending` is a dead machine's.
   `last-green` is the newest commit with `success`. "Recent" is the last
   100 first-parent commits, one GraphQL query (measured: 1.8 s, cost 1).
   Two runs that start at once waste one gate and break nothing. A run that
   landed calls `start` at the end of that pass. **Beyond the confirmed
   text**, which has only a session that landed start the gate, so does
   every other pass of any run: when `start` was refused, or the run that
   landed is gone, nothing on GitHub says whose turn it is, so the uncovered
   tip itself has to be the trigger. It costs an idle run a gate slot, and
   its machine a gate, spent on another session's landing; one gate is live
   at a time, whoever runs it. A run is not quiet while its own post-land
   gate or S5 is under way. In this mode `gate_post_land` replaces
   `gate_task` on the tip, so it must cover it; `overlay.md` says so, since
   today that key often holds only the slow tests. `landing_lock_hours` must
   exceed this gate's length too. Basis: goal 4 and A2; code:
   `skills/agent-team/SKILL.md` (run): `run` keeps no state of its own;
   reference: [commit
   statuses](https://docs.github.com/en/rest/commits/statuses) take push
   access to create, so no outsider writes one. Rejected: a comment on an
   issue, which needs a thread to host it and a parser, and which anyone can
   write.
6. **`batch.py revert PR --tests TESTS --record FILE` builds the revert with
   `git revert` on the tip**, in a detached scratch worktree, so it is a
   pure inverse and needs no review. It takes the lock, pushes
   `revert-<PR>-<sha>`, opens a PR titled `Revert #<PR>: <title>` whose body
   lists TESTS, closes an open PR an earlier try left on a `revert-<PR>-`
   branch, and writes a record whose row carries `"revert": PR`. `batch.py
   land` passes that to `land.py` as `--revert`, which replaces the verdict
   and claim holds with: the PR is open, its head is the recorded commit,
   and no hold label is on it. A commit with two parents is reverted with
   `-m 1`. Exit 4 on a conflict, with nothing pushed; exit 3 when PR is
   itself a revert; exit 6 when another run is landing. When the branch has
   a `Revert #<PR>:` commit since PR landed, or `git revert` finds nothing
   to undo, it opens and records nothing and exits 0, saying so, as `unlock`
   does with no lock there. Basis: A3; code: `skills/agent-team/pr_state.py:
   state` holds a PR with no verdict and one no claim names, so today's
   `land.py` refuses any revert; measured on git 2.43: the revert's tree is
   the pre-landing tree, a second revert exits 1 with `nothing to commit`,
   but once PR's work has landed again it succeeds and removes the reland,
   so the commit title is read first, and a merge commit without `-m` is
   refused. Rejected: GitHub's revert button or API, whose head nothing ties
   to the tested commit; and `git merge-tree`, which gives the same tree
   with no worktree but leaves the inverse and its message to this script's
   code.
7. **A `land-as-merge` reland first reverts the revert.** Basis: measured on
   git 2.43: after a squash and its revert, merging the tip into the old
   branch keeps the change; after a merge landing and its revert it drops
   all of it, and reverting the revert brings it back. Rejected: one recipe
   for both, which after a squash has nothing to restore.
8. **Pausing is an open issue labeled `agent-team/stop-landing`.** Every
   landing but a revert exits 3 while one is open; closing it resumes.
   `land.py` holds the check, before it takes the lock and after the spike
   close, and `batch.py merge` calls it. Basis: goal 4; reference:
   [labels](https://docs.github.com/en/issues/using-labels-and-milestones-to-track-work/managing-labels)
   take triage access to apply, so no outsider pauses landing; measured: `gh
   issue list --label` prints `[]` for a label the repository lacks.
   Rejected: a held lock branch, which goes stale and is taken over
   (`skills/agent-team/land.py: lock_take`).
9. **Two trust and parsing fixes ship along, in both modes.** `ruler.py`
   reads a request line only from an `OWNER`, `MEMBER` or `COLLABORATOR`,
   through `pr_state.TRUSTED`. A comment and a review carry the association
   already; an issue or PR body does not (`gh issue view --json` has no such
   field), so a body with a request line costs one REST read of
   `author_association`. A `Targeted command:` line is read only when
   nothing but whitespace follows its closing backtick, and the command
   holds no backtick. A malformed line leaves the one before it in force, so
   `review.md` blocks on it. Basis: A4; code: `skills/agent-team/ruler.py:
   entries` reads every author; `skills/agent-team/pr_state.py: TARGETED` is
   greedy, so prose holding a second code span is read into the command, and
   an existing test asserts that reading: its assert changes. Rejected:
   checking comments only, which lets the author of an outside issue name
   the ruler of it.
10. **In the short window `land.py` without `--expect-tree` refuses a PR
    that is not a spike (exit 3).** Every landing then passes `batch.py
    merge`, the one place that checks the full pass. Basis: A1 ("never opens
    a window"); code: `skills/agent-team/land.py: main` takes the lock
    itself and lands a PR whose tip has not moved with no gate at all.
    Rejected: the same checks in `land.py`, a second copy of `batch.py:
    gate`, which `land.py` cannot import without a circle.
11. **A gate line never names the head to `pr_state.py`.** A comment whose
    first line opens `Full gate` or `Narrowed gate` is left out of `named`.
    Basis: measured through `pr_state.py: state`: after `REQUEST CHANGES @
    H`, a comment `Full gate passed @ H.` moves the turn from the developer
    to the reviewer, with nothing answered. A gate that ends after the
    review does this in every such round. Rejected: posting the line only
    under an APPROVE, which loses the run when the session ends first.
12. **`batch.py gate` checks the full pass first**: on record, then own
    change, then the targeted command, then the APPROVE. Its `why` then says
    whether a full gate would help, for a PR in review too, and S2 maps each
    reason to a step. Basis: code: `batch.py: gate` tests for the targeted
    command before it compares the change, so a PR in review with a stale
    full pass reads `no targeted command an APPROVE covers`; the order
    changes no gate, only which of two reasons is named, and every existing
    `test_batch.py` test passes with it. Rejected: the orchestrator
    comparing `full_pass` with the head, which gates again after every clean
    base update.
13. **A red full gate is a line, `Full gate failed @ <sha>: <tests>.`**, on
    the PR when it ends; the head runs again only after a later round
    comment names it. A reviewer blocks on it; on a head already approved,
    the orchestrator adds `REQUEST CHANGES @ <head>: 1 blocking.`, as it
    does for a red batch today. When every failing test fails on the tip
    too, the line is `Blocked: the branch is red @ <tip>: <tests>.` instead.
    Each pass runs those tests on the current tip, and the wait ends when
    all pass there or are not there; the head then gates again (S3) or joins
    the next batch (S4), or, red at the head itself, goes to its developer
    to merge the tip. A head blocked once since its last round comment is
    not blocked again: the next red is `Full gate failed`, or in S4 a
    REQUEST CHANGES, so a test that comes and goes reaches a developer.
    While the wait lasts the run's report names it with its tests. A
    developer's base-update round runs the targeted command when `batch.py
    gate` prints `gate_task`, and leaves the full gate to the orchestrator,
    so decision 1's cap holds. Basis: code: `skills/agent-team/rules.md`
    (The task record): GitHub is the only durable record, so a new session
    must see the red run and what it waits for; `lint_gh_prose.py`'s `STATE`
    accepts `Blocked` already. Rejected: a REQUEST CHANGES for every red
    run, which adds a second verdict to a round and trips `review.md`'s
    fourth-verdict stop early; and ending the wait at a newer `success`,
    which never comes while the tip already has a result and nothing can
    land.
14. **A gate slot is a lock file**: each full or post-land gate runs under
    `flock -n -E 75 <git common dir>/agent-team-gate.<i>`, for the first
    free `i` up to `gate_jobs`. A post-land gate takes a slot before any PR:
    at most one is live across machines, and queued last it would starve
    whenever PRs wait. Each runs under a timeout, so a hung gate frees its
    slot. Basis: decision 1's "per machine", which a count kept in one
    session cannot hold for two sessions; measured: a busy slot exits 75, a
    free one passes the gate's own exit on, and killing the gate frees it.
    Two checkouts on one machine have separate slots, as they have separate
    local overlays, so the owner splits the number. Rejected: counting
    processes by name, which containers hide from each other.
15. **Red is judged per test, and a test that does not exist at a commit
    counts as passing there**, in S3, S4 and S5. So a PR's own new test is
    its own red, not the branch's, and a PR that adds a test does not hide
    who broke it. The absent ones are left out of a run before it starts:
    measured, `pytest` given one missing file exits 4 and runs none of the
    others. S5 takes each test through the gated commit again (a flake), the
    current tip (repaired since) and the last green one (the environment),
    each dropping only that test, and bisects those left with
    `--first-parent`: once per culprit, not per test. A red that names no
    test, such as a build error, is judged by rerunning the step that
    failed. A gate its timeout stopped is red too, `timed out` in place of
    the tests, and is not judged further: it goes to the PR's developer, or
    after a landing to a finding issue, since running it again would only
    time out again. With no green commit on record, file a finding and
    revert nothing. A test that has an open finding or pause gets no second
    one. Basis: goal 3; code: a `land-as-merge` landing brings commits
    nobody gated alone, which `--first-parent` skips; measured: a bisect
    with an absent test, and one with two culprits, name each. Rejected:
    judging the failing tests as one set, where one environment failure
    hides a regression beside it.
16. **The run reverts any PR the bisect finds, another session's included,
    and reopens its issue**; that is the one act outside its scope. A
    project that forbids it says so in its overlay body, and the run pauses
    instead. A culprit that is itself a revert, or belongs to no PR, pauses
    too: reverting a revert brings back the regression it removed, and the
    next gate would revert that again, with no issue whose second
    `Reverted:` ends it. A closed umbrella above the issue is reopened as
    well, since its accepted feature is no longer whole, and the report
    names it: only a run on that umbrella picks the issue up. A P that
    delivers no issue gets a finding issue, and then its `Reverted:` comment
    on P itself: that comment marks the follow-up done, so it comes after. A
    carrier is an open PR whose commits missing from the integration branch
    include one that P's head has and the tip P landed on lacks. Basis: goal
    3; code: `skills/agent-team/pr_state.py: state` gives a brief update to
    the developer; measured: a child cut before the landing puts the
    reverted change back when it merges, and one still based on P's branch
    shows none of P's commits as its own there, but does against the
    integration branch. Rejected: extending `pr_state.py`'s closed-parent
    hold to a reverted parent, which only a Ruling lifts.
17. **`lint_gh_prose.py`'s `STATE` accepts `Reverted:` and `Full gate
    failed`; the release is agent-team 0.30.0.** Basis: goal 5; code:
    `CLAUDE.md` (agent-team) has `STATE` accept every state line the docs
    prescribe. Rejected: opening the reopened issue's comment with an
    existing word, `Blocked`, which says something else.
18. **A red tip stays `pending` until its follow-up is on GitHub, and a
    landed revert is found from the branch.** `failure` means red and dealt
    with: S5 runs under the gate's own `pending`, which `post_land.py renew`
    posts afresh when S5 starts and before each revert, so a long S5 is not
    taken for a dead one. Should another run take over all the same, two S5s
    do no harm: each revert takes the lock, and the second finds P reverted
    (decision 6). A session that ends in S5 leaves a `pending` that goes
    stale, and the next `start` gates the tip and finds the red again. The
    failing tests are recorded in #R's body before #R lands. Every pass
    begins with `batch.py reverts`: of the last 100 first-parent commits,
    those titled `Revert #P: ... (#R)` with no `Reverted: #P by #R.` comment
    by a trusted commenter (decision 9's associations), or, when P delivers
    an issue, whose issue is closed and was closed before that comment; it
    prints each with its carriers. Basis: code: `skills/agent-team/SKILL.md`
    (run): the next `run` resumes from GitHub alone; `gh issue view --json
    closedAt` is null once reopened. Its cost is one more full gate after a
    session dies. Rejected: posting `failure` at once with an issue per red
    tip, a second record that needs its own claim and staleness limit.

## Simpler alternative

Keep every script as it is and only shrink the targeted command (decision 2)
in the role docs. It fails goal 1 and A1: `batch.py merge` still records
`gate_task` for a PR with no full pass, and today a full pass comes mostly
from the batch gate, inside the lock. It fails goal 3 too: a smaller command
misses more, and nothing finds or reverts what it missed.

## Low confidence

None. Accepted costs, each stated in #344 and changing no decision:

- Gate capacity becomes the limit: at about 1.6 h a gate, project B needs
  about 1.6 slots across all machines for each PR per hour.
- Landings during a post-land gate are covered only by the next one.
- How often a revert conflicts is not measured; each one pauses landing.
- A full pass counts however far the tip has moved since.

## Dependencies

None: no spike and no sync issue. The measurements above were made during
the design, and this repository is not a fork.

## Summary

- **Deliverable**: the short window, on with `landing_lock` and
  `gate_base_update: true`: full gates outside the lock, the PRs' own tests
  inside it, a post-land gate shared through a commit status, a scripted
  revert, a pause, and the reland path; released as agent-team 0.30.0.
- **Scope / non-goals**: as #343.
- **Changes**:
  - `skills/agent-team/pr_state.py`: `TARGETED` (decision 9); gate lines
    left out of `named` (11); docstring.
  - `skills/agent-team/ruler.py`: trusted request lines (9); docstring.
  - `skills/agent-team/land.py`: the pause check (8); the refusal without
    `--expect-tree` (10); `--revert` (6); docstring.
  - `skills/agent-team/batch.py`: `gate`'s order and the `gate_task` check
    (3, 12); `merge` collects every fallback and exits 3 (S2), and checks
    the pause (8); `revert`, printing the PR, the commit and the carriers
    (6, 16); `reverts`, listing landed reverts with a follow-up missing
    (18); `land` passes `--revert`; docstring.
  - `skills/agent-team/post_land.py`, new: `start`, `renew SHA`, `finish SHA
    success|failure`, `last-green` (5, 18).
  - `skills/gh-prose/lint_gh_prose.py`: `STATE` (17).
  - `skills/agent-team/SKILL.md`: Step 0 creates `agent-team/stop-landing`;
    Scope, the revert exception (16); step 2 opens with `batch.py reverts`
    (18), lands through `batch.py`, starts the post-land and full gates in
    slots (1, 5, 14), each background command with the longest timeout the
    tool takes, and names a pause in the report; a pass with a gate or S5
    running is not quiet; the quiet-pass gate stays for the other mode.
  - `skills/agent-team/land.md`: a Short window section (S2, S4), After
    landing's post-land gate, revert, follow-up and pause (S5, S6, S8, S9);
    the present text stays for the other mode.
  - `skills/agent-team/develop.md`: the short window's targeted command (2),
    the base-update round (13), the reland steps (S6).
  - `skills/agent-team/review.md`: a command that selects more, or a
    malformed line, blocks (2, 9); `Full gate failed @ <head>` blocks (13);
    a base update needs the targeted command's report, not a full gate (13).
  - `skills/agent-team/overlay.md`: what the two keys do together;
    `gate_task` not inside `gate_targeted` (3); `gate_jobs` per machine (1);
    `gate_post_land` covers `gate_task`, and `landing_lock_hours` the
    post-land gate (5).
  - `README.md`, `CLAUDE.md`: the mode, the `agent-team/post-land` status,
    the `agent-team/stop-landing` label and the new state lines as
    contracts; `.claude-plugin/marketplace.json`: 0.30.0.
  - `tests/agent_team/`, `tests/gh_prose/`: as the acceptance names them.
- **Acceptance**:
  - A1: `batch.py`, `land.py`; `short_window` tests: one per S2 reason and
    one for `land.py` alone.
  - A2: `post_land.py`; `post_land` tests, among them `renew` keeping an old
    `pending` live.
  - A3: `batch.py`, `land.py`; `revert` and `stop_landing` tests, among them
    a revert of a revert refused, a PR already reverted opening nothing, an
    earlier try's PR closed, `reverts` listing a landed revert until its
    issue is reopened and past an outsider's `Reverted:` comment, and a
    carrier still based on the reverted PR's branch.
  - A4: `ruler.py`, `pr_state.py`; `outsider` tests, a body among them, and
    `trailing` tests, one ending in a second code span.
  - A5: every script. One existing assert changes, in
    `test_base_update_the_latest_targeted_command_before_the_approve_wins`:
    it expects the trailing prose decision 9 stops reading (goal 2).
  - A6: `SKILL.md` and `land.md` name `agent-team/stop-landing`; `land.md`
    and `CLAUDE.md` name `agent-team/post-land`.
  - A7: `marketplace.json`.
