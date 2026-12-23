# Design: full gates outside the landing lock, a short check inside it

Requirement: [#343](https://github.com/jgong5/skills/issues/343), design
issue [#344](https://github.com/jgong5/skills/issues/344), whose nine
decisions the owner confirmed on 2026-12-23. Decisions 1-9 below are those
nine, checked against the code; decisions 10-18 fill what they leave open.
Two Rulings on #343 changed them since: [one full gate per batch, and an
optional post-land gate](https://github.com/jgong5/skills/issues/343#issuecomment-7978779978)
(decisions 1, 2, 5, 8, 10), and [a red batch gate covers its batch when only the
branch is red](https://github.com/jgong5/skills/issues/343#issuecomment-7980291449)
(decisions 13, 15, 16, 18). The scripted revert and the reland (S6, S9,
decisions 6 and 7) are deferred until a project shows how often its branch
turns red.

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
both `landing_lock` and `gate_base_update: true`. In it one full gate covers
a batch of approved PRs before any of them meets the lock, and the lock
covers only the merge and the PRs' own tests. What those tests miss, the
next batch gate finds, or a gate on the landed tip where the project sets
one. The cost the owner accepted: the integration branch can be red from a
landing until a fix lands, and other PRs go on landing meanwhile.

## Scenarios

### S1. The ordinary landing (goals 1, 2, 3; A8)

```mermaid
sequenceDiagram
  participant O as orchestrator
  participant T as PR threads
  participant L as landing lock
  participant B as integration branch
  Note over T: reviewers post APPROVE @ head
  O->>O: batch.py merge --full: the batch commit, no lock
  O->>O: gate_task on it, in a gate slot
  O->>T: batch.py passed: "Full gate passed @ head in batch commit."
  O->>L: batch.py merge: take the lock
  O->>O: merge onto the tip, own change == the gated change
  O->>O: run the record's gate, the PRs' own tests, on the batch commit
  O->>B: batch.py land: land each PR
  O->>L: release
  opt gate_post_land is set
    O->>B: post_land.py start: pending on the tip
    O->>O: gate_post_land, in a gate slot
    O->>B: post_land.py finish: success or failure on that commit
  end
```

Only approved PRs are gated: a PR in review gets no full gate. A batch gate
may hold another owner's approved PR and record its pass; the run lands
only its own PRs.

### S2. A PR that cannot take the short path (goal 1; A1)

```
batch.py merge P1 P2 P3 --record R      P2 has no full pass
  -> exit 3 "#2: no full pass"; no record; the lock it took is released
batch.py merge P1 P3 --record R         -> the others land without P2,
                                           and without a PR stacked on P2
P2's reason decides what the run does, outside the lock:
  no full pass                            -> the next batch gate (S3)
  own change differs from the full pass   -> the next batch gate
  the full pass conflicts with the tip    -> the next batch gate: the head,
    (the head resolved a conflict)           which it covers, holds the
                                             resolution
  no targeted command an APPROVE covers   -> REQUEST CHANGES: record one
  the targeted command contains gate_task -> REQUEST CHANGES: name its tests
  P2 conflicts with the batch (exit 4), and
    batch.py gate P2 exits 4: with the tip -> REQUEST CHANGES: merge the tip
    it does not: with a PR below it        -> leave P2 out of this batch
later pass: batch.py merge P2 --record R  -> lands
land.py P2 on its own                     -> exit 3: land it through batch.py
batch.py land of a merge --full record    -> exit 2: it lands nothing
```

### S3. The batch gate, and how a red gate is judged (goals 1, 3; A8)

```mermaid
flowchart TD
  A["each pass: the approved PRs whose batch.py gate names a missing full pass, with the PRs below them in a stack, less those an open issue holds (S5)"] --> B{"a free gate slot, and no batch gate of this run under way?"}
  B -- "no" --> N["next pass"]
  B -- "yes" --> M["batch.py merge --full --record R, fixes of a red branch first"]
  M --> G["gate_task on R.commit, in the background"]
  G -- "green" --> P["batch.py passed"]
  G -- "red" --> C{"each red, read on R.commit"}
  C -- "green" --> F["a flake: finding issue"]
  F -- "every other red is a test of the branch's" --> G
  C -- "red" --> I{"does a PR in R fix the open issue that names it?"}
  I -- "yes" --> Q["the batch's: S4"]
  I -- "no" --> T{"read on R.tip"}
  T -- "green or not there" --> Q
  T -- "red" --> H["the branch's: find or file its issue, S5"]
  H -- "every red of this gate is a test of the branch's" --> E["batch.py except, once per issue"]
  E --> P
  H -- "it is the command" --> U["nothing is covered: the PRs that run it leave the batch"]
```

What the reds of a gate are, and how one is read at a commit:

```
the gate ran to its end     each failing test; run it alone, and a test that
                            R.commit has and another commit lacks is green
                            there
  green alone, and the      that test; run the command whole, red where the
  gate was not R's first    test fails in it
the gate stopped before     the command, whatever tests it names; run it
its end                     whole, red where it stops early again
```

A gate runs to its end when, in an `&&` list too, the commands after a
failed one still run. A collection error or a timeout stops one early. A
whole run on the gated commit is itself the next gate of it: when it ends,
its own reds are judged in turn.

A red short check is judged the same way. Its command is the targeted
command that was red, and `batch.py land` takes the place of `passed`. The
lock is held only while tests run alone: before anything runs whole, and
before S4, `batch.py failed --record R` posts the red and `batch.py unlock
<R.lock>` lets the lock go; `land` then takes it afresh, and stops if the
tip moved. A targeted command that names a test `R.commit` lacks is read no
further: its PR leaves, with a verdict asking for a new one. A session that
ends part-way leaves no pass: a later pass gates again and meets the same
red.

### S4. A red is the batch's own (goals 2, 3; A8)

```
read each such red (S3) on the commits of
git rev-list --first-parent --reverse R.tip..R.commit, oldest first
(when a PR in R fixes the open issue that names it, from that PR's commit on)
  first red at P's commit  -> REQUEST CHANGES @ <P's head>: 1 blocking.
                              names the red tests, or the command and where
                              it stopped, and the PRs below P;
                              P leaves, with the PRs stacked on it
  red on none              -> a flake after all: S3
the PRs left, here or in S3, are a new batch:
  after a red full gate    -> batch.py merge --full, and its gate
  after a red short check  -> batch.py merge, and its short check
```

A PR sent back that has an earlier full pass keeps it while its own change
stays the same, so its answer adds the named tests to its targeted command
(decision 2). When the PRs below it do not land after all, its developer
finds nothing to fix on the tip and answers with the unchanged head.

### S5. The branch is red (goal 3; A2, A8, A9)

```mermaid
flowchart TD
  A["gate_post_land, when set, is red at T"] --> B{"each red (S3), read again at T"}
  B -- "green" --> F["a flake: finding issue"]
  B -- "red" --> C{"read on the current tip"}
  C -- "green or not there" --> X["already repaired: drop it"]
  C -- "red" --> I{"does an open issue name it?"}
  J["a red of a batch's gate, full or short, red on its tip too (S3)"] --> I
  I -- "yes" --> K["no second issue"]
  I -- "no" --> H["one agent-team/high-priority issue"]
  F --> Z["after a post-land gate, once every red has its outcome on GitHub: post_land.py finish T failure"]
  X --> Z
  K --> Z
  H --> Z
```

```
the issue: names the red tests, or the command that stopped, and the commit;
           a complete brief; file set = the files of those tests, or of
           what the command stopped on, and those of the PRs landed since
           post_land.py last-green when there is one
in scope:  of the run that found it, never the backlog:
             an umbrella's run          -> "Part of #U"
             <task_label> set           -> carries that label
             a run with an argument     -> adds the issue to it
claimed:   first, and one that names gate_task even with max_tasks in
           flight; then develop, review, gate and landing as any task
holds:     while it is open and names a command, a PR joins a batch that
           runs that command only when the batch has the issue's approved
           fix, whoever owns that and even with a full pass of its own;
           every report names it
```

A gate that stopped early on the tip too covers nothing, since what it never
ran is unknown. So an issue that names `gate_task` holds every batch gate
until its fix, the one wait in this design. One that names a PR's own
command holds that PR, which could not land anyway, and no other. No batch
runs `gate_post_land`, so one that names it holds nothing.

### S6. The follow-up of a revert, and the reland

Deferred, with [#352], [#355], [#356]; designed in [this file at f14297c].

### S7. Two machines after a landing (A2)

With `gate_post_land` set; without it `start` exits 3 and nothing is posted
(A9).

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

### S8. Landing is paused (A3)

```
a person opens an issue labeled agent-team/stop-landing; no run opens one
every run, every machine:
  batch.py merge / batch.py land / land.py  -> exit 3 "landing paused by #I"
  batch.py merge --full, passed             -> go on: they land nothing
  gates, reviews, development               -> go on
#I is closed                                -> the next pass lands again
```

### S9. An open PR carries the reverted change

Deferred, with [#352], [#355], [#356]; designed in [this file at f14297c].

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
batch.py merge --full, passed, except, and post_land.py start
                          -> exit 2: the short window is off
role docs                 -> the 0.29.1 path: batch gate, red batch, quiet-pass gate
```

### S12. Release (A6, A7)

```
code, tests, docs -> marketplace.json agent-team 0.30.0 -> gate_task exit 0
  -> claude plugin validate . -> scratch-config install: 0.30.0, 2 skills
```

## Decisions

1. **The orchestrator runs one full gate per batch of approved PRs, in the
   background, at most `gate_jobs` at once per machine.** `batch.py merge
   --full` builds the batch with no lock, fixes of a red branch first, and
   `batch.py passed` posts `Full gate passed @ <sha> in batch <commit>.` on
   each PR. A PR in review gets none. A run may gate another owner's
   approved PR and record its pass, but lands only its own. Each batch gate
   has a record file of its own, since `passed` posts whatever batch the
   file holds. Each machine's local overlay sets `gate_jobs`. Basis: goal 3
   and the first Ruling; code: `skills/agent-team/pr_state.py: FULL_PASS`
   reads that line back as each PR's full pass;
   `skills/agent-team/overlay.py: load` defaults `gate_jobs` to `max_tasks`,
   which counts tasks, not gates, and `skills/agent-team/overlay.md` lets
   the local file override it. Rejected: a full gate at each PR's head,
   which at about 1.6 h a gate asks about 1.6 slots of project B for each PR
   per hour; and the developer running it before review, which gates heads a
   review then changes.
2. **The targeted command is the tests the PR adds or modifies**, plus, when
   the PR already has a full pass, the tests a red gate's verdict names.
   Such a PR keeps its pass while its own change stays the same (S4), so
   without them its next short check would miss the same red. A PR that
   touches no test names the one closest existing test. One that selects
   more is a blocking review finding, as one that selects less is. It still
   runs tests the way `gate_targeted` does (environment, exclusions, exit
   codes). This replaces, in the short window, the scope the Ruling on #320
   set. Basis: goal 2; a full gate covers every PR before it lands, and with
   it the existing tests that Ruling reached for. Rejected: keeping that
   scope, whose narrowed windows measured 88 min against 97.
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
5. **The post-land gate is `gate_post_land`, recorded as the commit status
   `agent-team/post-land` on the tip it ran at; unset, there is none.** Then
   nothing runs after a landing: each batch gate runs on the current tip, so
   it also tests what landed before it, and that is what such a project
   relies on. Set, `post_land.py start` posts `pending` unless one younger
   than `landing_lock_hours` is on a recent commit (exit 6) or the tip
   already has a result (exit 3); an older `pending` is a dead machine's.
   `last-green` is the newest commit with `success`. "Recent" is the last
   100 first-parent commits, one GraphQL query (measured: 1.8 s, cost 1).
   Two runs that start at once waste one gate and break nothing. A run calls
   `start` after a landing, and on any pass that finds the tip without a
   result: when `start` was refused, or the run that landed is gone, nothing
   on GitHub says whose turn it is, so the uncovered tip itself has to be
   the trigger. One gate is live at a time, whoever runs it.
   `landing_lock_hours` must exceed this gate's length too. Basis: the first
   Ruling, goal 4 and A2; code: `skills/agent-team/SKILL.md` (run): `run`
   keeps no state of its own; reference: [commit
   statuses](https://docs.github.com/en/rest/commits/statuses) take push
   access to create, so no outsider writes one. Rejected: `gate_task` when
   the key is unset, a second full gate for each batch; and a comment on an
   issue, which needs a thread to host it and a parser, and which anyone can
   write.
6. Deferred, with [#352], [#355], [#356]; see [this file at f14297c].
7. Deferred, with [#352], [#355], [#356]; see [this file at f14297c].
8. **Pausing is an open issue labeled `agent-team/stop-landing`, which only
   a person opens.** Every landing exits 3 while one is open; closing it
   resumes. `land.py` holds the check, before it takes the lock and after
   the spike close, and `batch.py merge` calls it, except with `--full`,
   which lands nothing. Basis: goal 4; reference:
   [labels](https://docs.github.com/en/issues/using-labels-and-milestones-to-track-work/managing-labels)
   take triage access to apply, so no outsider pauses landing; measured: `gh
   issue list --label` prints `[]` for a label the repository lacks.
   Rejected: a run that pauses on a red branch, where one red test stops
   everyone; and a held lock branch, which goes stale and is taken over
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
    that is not a spike (exit 3), and `batch.py land` refuses a record whose
    `gate` is `gate_task` (exit 2).** Every landing then passes `batch.py
    merge` without `--full`, the one place that checks the full pass. Basis:
    A1 ("never opens a window"); code: `skills/agent-team/land.py: main`
    takes the lock itself and lands a PR whose tip has not moved with no
    gate at all, and `skills/agent-team/batch.py: land_all` posts the
    record's `gate` as passed. Rejected: the same checks in `land.py`, a
    second copy of `batch.py: gate`, which `land.py` cannot import without a
    circle.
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
13. **A red gate covers its batch when only the branch's tests are red.**
    `batch.py except`, once per issue, writes them to the record, and then
    `batch.py passed`, or `batch.py land` for a short check, posts its line
    with ``, except `<tests>`, red on the tip <tip> too: #N`` for each
    issue. No pass is posted while a red of the batch's is left, or when the
    gate stopped early on the tip too; `passed` takes the gate's exit status
    and refuses a red one until `except` has named a test. The verdict (S4)
    and the issue (S5) are the only record of a red gate: there is no line for
    a failed full gate and none for a blocked PR. A developer's base-update round runs the
    targeted command when `batch.py gate` prints `gate_task`, and leaves the
    full gate to the batch. Basis: the second Ruling; goal 3 lets the branch
    stay red until the fix; measured: `skills/agent-team/pr_state.py:
    FULL_PASS` reads a line with that ending as a full pass. Rejected:
    covering nothing while the tip is red, where one red test stops every PR
    without a full pass until its fix is approved.
14. **A gate slot is a lock file**: each run of `gate_task` or
    `gate_post_land` is under `flock -o -n -E 75 <git common
    dir>/agent-team-gate.<i>`, for the first free `i` up to `gate_jobs`. A
    post-land gate takes a slot before a batch gate, and `start` is called
    only with a slot free: at most one is live across machines, and queued
    last it would starve whenever PRs wait. Each runs under a timeout, so a
    hung gate frees its slot. Basis: decision 1's "per machine", which a
    count kept in one session cannot hold for two sessions; measured: a busy
    slot exits 75, a free one passes the gate's own exit on, and killing the
    gate frees it. Two checkouts on one machine have separate slots, as they
    have separate local overlays, so the owner splits the number. Rejected:
    counting processes by name, which containers hide from each other.
15. **Red is judged per red, and a gate that stopped before its end has one
    red: the command itself.** Each is read on the batch commit (green: a
    flake), then on the batch's own tip (red: the branch's), unless a PR in
    the batch fixes the open issue that names it. The rest are the batch's,
    read on the commits the batch already has, oldest first, to find the PR
    that first turns each red. Only how a red is read differs (S3): a test
    runs alone, and the command, or a test that is red only among the
    others, takes a whole run. So a PR that makes the gate hang is found
    beside a test already red on the tip, and a fix that does not work is
    sent back. A test that the batch commit has and another commit lacks
    counts as green there, so a PR's own new test is its own red; the absent
    ones are left out of a run before it starts, a whole one too: measured,
    `pytest` given one missing file exits 4 and runs none of the others.
    Basis: goal 3; code:
    `skills/agent-team/batch.py: merge` makes one commit per PR, so
    narrowing merges nothing again; measured: a `pytest` collection error
    runs none of the other tests, so a regression beside it goes unseen.
    Rejected: judging a stopped gate by the tests it did name, which covers
    a PR that hangs it when those are red on the tip; and a full gate for
    each PR alone, which costs a gate per PR to learn what a few tests say.
16. **A red branch gets one `agent-team/high-priority` issue, in the scope
    of the run that found it.** It names the red tests, or the command that
    stopped; a red an open one names gets no second. Its brief is complete,
    so it can be claimed at once, and the label only puts it first among
    claims. One that names a command holds the PRs that run it until its fix
    (S5). Basis: goal 3; `skills/agent-team/rules.md` (The task record):
    nobody claims a backlog issue. Rejected: the backlog; an issue in every
    run's scope, which needs a rule for taking it over from a dead run; and
    a search of PR threads for the last green batch when there is no
    `last-green`, since that line names a commit that is never pushed.
17. **`lint_gh_prose.py`'s `STATE` accepts `Reverted` and `Full gate
    failed`, though nothing posts them; the release is agent-team 0.30.0.**
    Both landed before the Rulings, so neither is a contract. Basis: goal 5.
    Rejected: taking them out, a change to landed code that nothing needs.
18. **A red tip stays `pending` until each red has its outcome on GitHub:**
    an issue, a finding, or dropped as repaired. `failure` means red and
    dealt with, so `post_land.py finish <sha> failure` comes last, and
    `post_land.py renew <sha>` goes before each whole run on the way, so
    that the `pending` is not taken for a dead machine's. A session that
    ends before that leaves a `pending` that goes stale, and the next
    `start` gates the tip and finds the red again; an issue already filed is
    found, not filed twice. Basis: code: `skills/agent-team/SKILL.md` (run):
    the next `run` resumes from GitHub alone. Its cost is one more post-land
    gate after a session dies. Rejected: posting `failure` at once, after
    which `start` exits 3 at that tip and nothing says the red was never
    judged.

## Simpler alternative

Keep every script as it is and only shrink the targeted command (decision 2)
in the role docs. It fails goal 1 and A1: `batch.py merge` still records
`gate_task` for a PR with no full pass, and a full pass comes mostly from
the batch gate, inside the lock. It fails goal 3 too: no gate outside the
lock covers a batch.

## Low confidence

None. Accepted costs, stated in #344 or in the Rulings on #343 and changing
no decision:

- PRs go on landing on a red branch, and a second regression inside an
  already red test stays hidden until that test is fixed.
- A PR approved just after a batch gate starts waits for that gate and then
  its own: on project B, at about 1.6 h a gate, up to about 3.2 h.
- What a landing breaks is found only by the next gate: the post-land gate
  where one is set, else the next batch gate.
- A gate that stopped early, or a test red only in a whole run, costs up to
  one more gate per PR of the batch, and one each for its commit and tip.
- A full pass counts however far the tip has moved since.

## Dependencies

None: no spike and no sync issue. The measurements above were made during
the design, and this repository is not a fork.

## Summary

- **Deliverable**: the short window, on with `landing_lock` and
  `gate_base_update: true`: one full gate per batch outside the lock, the
  PRs' own tests inside it, a red branch filed as a high-priority issue, an
  optional post-land gate shared through a commit status, and a pause;
  released as agent-team 0.30.0.
- **Scope / non-goals**: as #343.
- **Changes**:
  - `skills/agent-team/pr_state.py`: `TARGETED` (decision 9); gate lines
    left out of `named` (11); docstring.
  - `skills/agent-team/ruler.py`: trusted request lines (9); docstring.
  - `skills/agent-team/land.py`: the pause check (8); the refusal without
    `--expect-tree` (10); docstring.
  - `skills/agent-team/batch.py`: `gate`'s order and the `gate_task` check
    (3, 12); `merge` collects every fallback and exits 3 (S2), and checks
    the pause (8); `merge --full` and `passed` (1); `except` (13); `land`
    refuses a `gate_task` record (10); docstring.
  - `skills/agent-team/post_land.py`, new: `start`, which does nothing
    without `gate_post_land`, `finish SHA success|failure`, `renew SHA` and
    `last-green` (5, 16, 18).
  - `skills/gh-prose/lint_gh_prose.py`: `STATE` (17).
  - `skills/agent-team/SKILL.md`: Step 0 creates `agent-team/stop-landing`
    and `agent-team/high-priority`; Scope and step 4, a red branch's issue
    (16) and no landing of another owner's PR (1); step 2 lands through
    `batch.py`, then starts the post-land gate and the batch gate in slots
    (1, 5, 14), each background command with the longest timeout the tool
    takes; the report names a pause and a red branch's issues; a pass with a
    gate under way is not quiet; the quiet-pass gate stays for the other
    mode.
  - `skills/agent-team/rules.md`: a red branch's issue never goes to the
    backlog (16).
  - `skills/agent-team/land.md`: a Short window section (S1-S4) and a Red
    branch section (S5, S7, S8); the present text stays for the other mode.
  - `skills/agent-team/develop.md`: the short window's targeted command (2),
    the base-update round (13).
  - `skills/agent-team/review.md`: a command that selects more, or lacks the
    tests a red gate's verdict names, or a malformed line, blocks (2, 9); a
    base update needs the targeted command's report, not a full gate (13).
  - `skills/agent-team/overlay.md`: what the two keys do together;
    `gate_task` not inside `gate_targeted` (3), and best run to its end
    (15); `gate_jobs` per machine (1); `gate_post_land` optional, and
    `landing_lock_hours` above its length (5).
  - `README.md`, `CLAUDE.md`: the mode, its accepted cost, the
    `agent-team/post-land` status, the `agent-team/stop-landing` and
    `agent-team/high-priority` labels and the gate line as contracts;
    `.claude-plugin/marketplace.json`: 0.30.0.
  - `tests/agent_team/`, `tests/gh_prose/`: as the acceptance names them.
- **Acceptance**, each with #343's check:
  - A1, a PR that cannot take the short window never opens one: `batch.py`,
    `land.py`; `short_window` tests, one per S2 reason and one for `land.py`
    alone.
  - A2, the post-land gate's state is a commit status: `post_land.py`;
    `post_land` tests.
  - A3, landing can be paused: `land.py`, `batch.py`; `stop_landing` tests.
  - A4, an outsider's request line and a trailing targeted command are not
    read: `ruler.py`, `pr_state.py`; `outsider` tests, a body among them,
    and `trailing` tests, one ending in a second code span.
  - A5, either key unset lands as in 0.29.1: every script. One existing
    assert changes, in
    `test_base_update_the_latest_targeted_command_before_the_approve_wins`:
    it expects the trailing prose decision 9 stops reading (goal 2).
  - A6, the docs carry the flow: `SKILL.md` and `land.md` name
    `agent-team/stop-landing`; `land.md` and `CLAUDE.md` name
    `agent-team/post-land`.
  - A7, released: `marketplace.json`.
  - A8, one full gate covers a batch: `batch.py`; `batch_gate` tests, among
    them that no lock is held meanwhile, that a red gate covers none, and
    that one whose only red tests are red on the tip too covers its batch
    and names them.
  - A9, the post-land gate is optional: `post_land.py`; `post_land_off`
    tests: nothing is started or posted while `gate_post_land` is unset.

[#352]: https://github.com/jgong5/skills/issues/352
[#355]: https://github.com/jgong5/skills/issues/355
[#356]: https://github.com/jgong5/skills/issues/356
[this file at f14297c]: https://github.com/jgong5/skills/blob/f14297c/parallel-gate.md
