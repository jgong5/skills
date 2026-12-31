# Landing

Landing is the agents' job; no owner approval is needed or sought, and it
does not wait for `<gate_post_land>`. Any PR whose `pr_state.py` turn is
`land` lands, bottom-first through a stack.

## Holds

These are the landing preconditions, and the only holds:

1. No `agent-team/need-human` on the PR, on any PR below it in its stack,
   or on an issue it closes.
2. An APPROVE naming each head being landed, or, in a batch, an APPROVE
   at another sha that lands as the same gated tree, or whose base update
   carries it (Land a batch).
3. The tree check: what lands on the current tip is exactly the tree that was
   approved, or the batch tree that was gated.
4. No `agent-team/hold-landing` on the PR or on an issue it closes. It
   holds landing and nothing else -- development and review go on -- and
   whoever applied it removes it.
5. No entry after the last verdict whose first line opens with `Ruling:`,
   `Ruling (auto):` or `Ruling on #N affects this:`. The ruling may have changed the brief, so a
   fresh verdict under it comes first.
6. No commit among this PR's own (head minus base) of a PR from another
   branch that closed unmerged after this PR's first commit, unless
   a Ruling on this PR follows that close (`pr_state.py`). A stacked child
   keeps its parent's commits when the parent closes, and the tree check
   would land them once its base reaches `<integration_branch>`.

A hold names the one that is unmet. **Any other rule violation seen in an
approved PR is landed and filed as an issue, not held**: the review loop is
where rules are enforced; landing only checks that what was approved is what
lands.

## Land one PR

In the short window (Short window), only a spike lands this way.

Write the squash commit message to a scratch file: what the task does, from
the PR body, in `<publish_language>`. Then, from the main worktree:

```
python3 <skill-dir>/land.py <pr> --message-file <file> [--ref <ref>] [--lock <sha>]
```

Pass `--ref` whenever the run has one (`SKILL.md`, Step 0), here and on
every `batch.py` call, so the overlay is read as committed at that ref.
Pass `--lock` inside a landing window (Landing lock).

It refuses on an overlay problem, or a `landing_lock` branch that is no
landing lock or that the remote does not let this account write (exit 2), a hold (exit 3), another run's landing lock (exit 6,
Landing lock), or a tree that would land other than the approved one
(exit 4). Otherwise it squashes the approved sha through GitHub's
merge-async endpoint, with the title ending
` (#<pr>)` (that endpoint does not add it), and polls until GitHub reports
the merge (exit 0). It sends the merge only once GitHub reports the PR's
mergeability, because a merge sent before that can fail, and gives up
(exit 5, nothing sent) when that takes longer than `TIMEOUT`. After a
failed merge it reads the PR once more and exits 0 if GitHub reports it
merged at the sha sent, because GitHub can report failed a merge it
completed. Exit 5 -- a failed merge, a merge queue taking the PR
instead, or a timeout -- is a finding to diagnose, never to retry blind.

The tree check is GitHub's own merge of the head onto the tip, because that
is the merge that lands: GitHub takes no merge base. So a stacked child
whose parent has landed as a new squash commit can fail it with nothing
real to resolve. Land such a child through `batch.py`, alone if need be
(Land a batch), which gives it the base update it needs.

Exit 4 with `has moved` comes whenever another PR landed since the review,
another run's included, and it is no reason to retry, to escalate or to call the task
delivered: nothing has tested the combined tree. Gate and land the PR through
`batch.py`, as a batch of one if need be (Land a batch). GitHub calling the PR
mergeable says only that the text merges. Exit 4 has two other causes: a
failed fetch, which is retried, and a conflict, which goes back to the
developer unless the PR is a stacked child as above.

A PR labeled `agent-team/land-as-merge` lands as a two-parent merge commit
instead, whose second parent is the approved head, under the same holds,
tree check and `--expect-tree`; the message file becomes the merge commit's
message. Use it only for a branch whose history must survive landing, such
as a merge of an upstream repository: squashed, the upstream commit stops
being an ancestor, so the next upstream merge conflicts on everything since
and `git log` loses the upstream history.

A PR labeled `agent-team/spike` is closed, never merged: `land.py` checks
its holds as for any PR, then closes it, prints `"status": "closed"` with
the head, and exits 0, with no tree check and nothing sent to merge. A
spike's result belongs in its PR and issue, not the tree; the closed PR's
`refs/pull/<pr>/head` keeps its script reachable. Close the spike's issue
with a handoff that names the result, the PR and that head sha.

## Land a batch

Every landing moves the tip, so the next approved PR's tree check fails even
when nothing conflicts. Two green PRs can still merge red, so the combined
tree must be gated, but once, not once per PR. In the short window, Short
window replaces step 2, the fallback to `<gate_task>` in step 1 and what
follows a conflict. From the main worktree, with the PRs in landing order
(bottom-first through each stack):

1. `python3 <skill-dir>/batch.py merge <pr>... --record <file>
   [--lock <sha>] [--ref <ref>]` merges each approved head onto the tip as
   local commits, never pushed, and writes to the record each PR's
   approved sha, merge base and tree. It prints the batch commit.
   It leaves out a PR labeled `agent-team/spike`,
   which is closed alone with `land.py` (Land one PR). It refuses on a hold,
   on a PR whose base is neither `<integration_branch>` nor an earlier PR's
   branch, when only spikes were given (all exit 3), on a conflict
   (exit 4), and on another run's landing lock (exit 6). Unless
   `landing_lock` is `false`, it opens the window: it takes the lock, or keeps
   the one `--lock` names, and writes it to the record as `lock`
   (Landing lock). With `gate_base_update` set to `true`, it also writes
   the record's `gate`: the PRs' distinct targeted commands joined by
   `&&` when every PR narrows, as `batch.py gate` judges it against the
   batch below that PR, else `<gate_task>`, naming on stderr each PR that
   falls back and why.
2. Run the record's `gate`, or `<gate_task>` when it has none, on the
   batch commit, in a detached scratch worktree
   (`git worktree add --detach <path> <commit>`). Red is a finding: when
   that `gate` is not `<gate_task>`, first run `python3 <skill-dir>/batch.py
   failed --record <file> [--ref <ref>]`, which posts the narrowed run's
   failure on each PR. Then land nothing from the batch, and gate each PR
   alone with `<gate_task>`, whatever its record's `gate`: `batch.py
   merge` of it and the PRs below it in its stack, each with its own record and with
   `--lock` set to the latest record's `lock`. Each record's
   `tip` must be the batch record's; a moved tip leaves the batch record
   stale too, so merge the whole batch again. Gate each commit they print
   in its own detached scratch worktree, in parallel, at most `<gate_jobs>`
   at once.
   A PR red alone while every PR below it is
   green alone leaves the batch, with the PRs above it in its stack: post
   `REQUEST CHANGES @ <head>: 1 blocking.` on it with the failing test ids,
   which hands it to its developer, and merge and gate the rest again as a
   batch. Only when every PR passes alone, bisect by gating smaller
   prefixes with `<gate_task>`; the PR whose prefix first goes red goes
   back the same way.
   When nothing is left to land, end the window: `batch.py unlock <the
   latest record's lock>`.
3. `python3 <skill-dir>/batch.py land --record <file> --message-dir <dir>
   [--ref <ref>]`,
   with one `<pr>.txt` per PR written as for Land one PR, lands each PR in
   order through `land.py` with `--expect-tree <its recorded tree>`. It
   holds the record's `lock`, or a fresh one when that is gone (a rerun
   after a stop), passes it to each `land.py` as `--lock`, and releases it
   at every exit, which ends the window. Given a record with `gate`, it
   first posts on each open PR that the batch gate passed, full or
   narrowed, so the run is on record even for PRs a stop leaves open.

Before each PR, `batch.py land` stops (exit 4) if the tip's tree is not the
batch's tree below that PR -- something outside the batch has landed, so the
gate no longer covers it; merge again. It stops (exit 6) if the remote's
lock is no longer the one it holds: another run took it over. It gives GitHub
a moment to retarget and rebase a linked child of a PR it landed, and
patches an unlinked child's base to `<integration_branch>` itself. Where GitHub's merge of the
approved head would not give the recorded tree, it pushes a base update: a
commit whose parents are the approved head and the tip and whose tree is
the recorded one, with the round comment `rules.md` (Branches) requires,
naming each file the batch merge resolved. It skips a merged PR, so after a
stop, rerunning `land` resumes. Its exits are `land.py`'s.

The batch tree, not a PR's own review of its head, is what licenses the
landing. Under `--expect-tree`, `land.py` accepts the APPROVE at an older
sha in two cases. A GitHub rebase -- a new head with the same content --
passes when merging the old sha onto the tip, based on `--merge-base`, and
merging the new head onto the tip both give the recorded tree. A base
update passes when its parents are the approved sha and the tip and its
tree is the recorded one. A head that changed content otherwise is still
held for a delta review. `land.py` passes `--merge-base` through `git
merge-base` with the old sha. The old sha must be in the local object
store, which the batch merge's fetch ensures.

A conflict while merging the batch sends that PR back to its developer
(merge the tip into the branch, `rules.md` Branches), followed by a delta
review of the resolution.

## Landing lock

A landing holds the branch `<landing_lock>` on `<remote>` as a lock, so no
other run, on this machine or another, lands on `<integration_branch>`
meanwhile. When the overlay sets `landing_lock` to `false`, no lock is taken
and this section does not apply.

- **The window.** `land.py` alone holds the lock from just before its tree
  check to its exit; a spike close takes none, since it lands nothing. A
  batch's window opens at its first `batch.py merge` and runs through the
  gate and any red-batch merges to `batch.py land`'s exit; in the short
  window it may close sooner (Judge a red). A failure exit
  of `batch.py merge` releases a lock it took and keeps one given
  `--lock`.
- **Reuse by sha.** Inside a window, every `batch.py merge` and `land.py`
  call passes `--lock` with the latest record's `lock`, so the run's own
  lock does not refuse it. A `batch.py merge` whose `--lock` sha is gone
  takes a fresh lock and records that one, so pass the new sha from then
  on: a call still passing the old one is refused by the new lock (exit
  6), and `batch.py unlock` with the old sha cannot clear it.
- **Refused.** Exit 6, from either script, prints the holder (user, host,
  checkout path and the PRs it lands) and when it took the lock;
  `SKILL.md` (One pass step 2) says what the pass does next.
- **Ending a window early.** `batch.py unlock <sha>` deletes the lock only
  while it is still `<sha>`; it exits 6 while another lock is there, and 0
  when there is none. A red batch with
  nothing left to land ends its window this way, so the lock is not left
  to go stale.
- **Not writable.** Exit 2 naming the lock means that the remote refuses the
  branch though no other run holds it: a protection rule, a missing right, or
  another branch whose name blocks it. Every landing fails until that changes,
  so give the owner the message, which names the ways out.
- **Stale takeover.** A lock older than `landing_lock_hours` is taken over
  by the next run that needs it, its holder presumed dead, and stderr names
  the holder replaced. Nothing refreshes a lock during a long gate, so set
  `landing_lock_hours` above the longest window; `batch.py land` checks
  before each PR that the remote's lock is still its own.
- **Manual clear.** `batch.py unlock` with no sha deletes the landing lock
  whoever holds it and prints its holder: for an owner who knows the holder
  is dead and will not wait out the limit.

Takeover and both forms of `unlock` act only on a landing lock, a
parentless commit whose subject opens `landing lock:`; anything else at that
branch is exit 2, naming it.

## Short window

On when `landing_lock` is a branch and `gate_base_update` is `true`, as both
are by default in a project that sets `gate_targeted`; with either off, skip
this section and Red branch. One `<gate_task>` run covers a batch of approved PRs before any of them meets the lock, so the lock
is held only for the merge and the PRs' targeted commands. Everything but a
spike lands through `batch.py`: `land.py <pr>` on its own exits 3.

`SKILL.md` (One pass, step 2) says which PRs to gate, and when and in which
slot each gate runs. Below, `R` is a batch's record file, and `R.tip`,
`R.commit` and `R.lock` are its fields. Every run is in a detached scratch
worktree of the commit it tests.

### Gate a batch

1. `python3 <skill-dir>/batch.py merge --full <pr>... --record R [--ref
   <ref>]`, with a red branch's fixes first, each after the PRs below it in
   its stack. It merges as in Land a batch, but takes no lock and goes on
   while landing is paused. Give each gate a record file of its own.
2. Run `<gate_task>` on the commit it prints.
3. Green: `batch.py passed --record R --status <the gate's own exit>` posts
   `Full gate passed @ <sha> in batch <commit>.` on each open PR, which can
   then take the window. Exit 2 means `<gate_task>` changed since the merge:
   start again at step 1. Red: Judge a red; until `except` has named its
   tests, `passed` posts nothing and exits 3.

To withdraw a pass posted by mistake, delete its comment on each PR (`gh api
-X DELETE repos/<repo>/issues/comments/<id>`): `pr_state.py` reads the line
in any comment, so a correction below it withdraws nothing.

### Land it

1. `batch.py merge <pr>... --record R`, with a new record file, takes the
   lock and refuses each PR that no full pass covers.
2. The short check: run each distinct `targeted` among R's `prs` on
   `R.commit`, each by itself. R's `gate` joins them with `&&`, where a red
   one skips the rest.
3. Green: `batch.py land`, as in Land a batch. Red: Judge a red.

What either merge refuses, with no record written:

- **Exit 3, `hold:` or `#<pr>: <why>`.** Merge again without each PR it
  names and those stacked on it. A `why` then decides what its PR needs:
  - `no full pass`, `own change ... differs from full pass` or `full pass
    ... conflicts with the tip`: the next batch gate.
  - `no targeted command an APPROVE covers` or `targeted command ...
    contains gate_task`: post `REQUEST CHANGES @ <head>: 1 blocking.`,
    asking for a `Targeted command:` line that names the PR's own tests.
- **Exit 4, a conflict.** Run `batch.py gate <pr>`. If that exits 4 too, the
  PR conflicts with the tip: post `REQUEST CHANGES @ <head>: 1 blocking.`,
  asking for the tip to be merged in. If it exits 0, the PR conflicts with
  one below it: leave it, and those stacked on it, out of this batch. An exit
  4 that says `fetch failed` is no conflict: run the command again.
- **Exit 3, `landing paused by #I`:** Red branch, The pause. **Exit 6:**
  Landing lock, Refused.

A `--lock` you passed is kept: merge again with it, or `batch.py unlock
<sha>`.

### Judge a red

A red is a flake, the batch's or the branch's, and only the branch's leaves
the batch covered. Post no pass before every red is judged.

What the reds are, and how to read one at a commit:

- **The gate ran to its end**, the commands after a failed one included: each
  failing test is a red. Run it alone.
- **It stopped early** (a collection error, a timeout, an `&&` list, `-x`):
  the one red is the command, whatever tests it named. Run it whole; it is
  red where it stops early again.
- **A targeted command names a test that `R.commit` lacks**, as when another
  landing renamed it: read that red no further. Each PR that records the
  command gets `REQUEST CHANGES @ <its sha in R>: 1 blocking.`, naming the
  test and what removed it, the tip or a PR in R. It asks for the tip to be
  merged in once it holds that change, since the PR's head lacks the new name
  until then, and for a new `Targeted command:` line. The PR leaves with those
  stacked on it.
- **A test that `R.commit` has and another commit lacks is green there.**
  Leave it out of any run there, a whole one too: `pytest` given a missing
  file runs nothing. A command left with no test is green without a run:
  `pytest` with no path runs everything.

A whole run on `R.commit` is also the next gate of it: the red it was made to
read is then read, and only its other reds are judged.

After a short check, the command is the targeted command that was red, and
the lock is held only while tests run alone. Before a whole run, narrowing or
a verdict, run `batch.py failed --record R`, then `batch.py unlock <R.lock>`.

1. **Read each red on `R.commit`.** Green is a flake: file a finding issue.
   When every other red is a test of the branch's (step 3), run the gate on
   `R.commit` again. A test red in it but green alone is now read by running
   the command whole, and is red where it fails there.
2. **A red that an open issue names is the batch's when a PR in R fixes that
   issue**: the fix does not work, or another PR breaks the same test.
3. **Read every other red on `R.tip`.** Green is the batch's. Red is the
   branch's: find or file its issue (Red branch).
4. **Act on the whole set.**
   - Every red is a test of the branch's: run `batch.py except --record R
     --issue <n> <test>...` once per issue, naming the red tests it is for.
     Then `batch.py passed`, with the red gate's own exit, after a full gate,
     or `batch.py land` after a short check; the line it posts names them.
   - A command is the branch's: nothing is covered. The PRs that run it leave
     the batch; for `<gate_task>`, that is all of them.
   - A red is the batch's: narrow it to its PR, below, which leaves.

   When a PR left, the rest are a new batch: Gate a batch after a full gate,
   Land it after a short check.

**Narrowing.** `git rev-list --first-parent --reverse <R.tip>..<R.commit>`
lists one commit per PR, in R's order. Read each red of the batch's on them,
oldest first, starting at the fixing PR's commit for a red of step 2. The
first red commit's PR gets `REQUEST CHANGES @ <its sha in R>: 1 blocking.`,
naming the red tests, or the command and where it stopped, and the PRs below
it in R. It leaves with those stacked on it. Red on none is a flake after
all: step 1.

## Red branch

The branch stays red until a fix lands, and landing goes on meanwhile.

### The post-land gate

Only with `<gate_post_land>` set. Every run on every machine reads its state
from the commit status `agent-team/post-land`.

1. `python3 <skill-dir>/post_land.py start [--ref <ref>]` posts `pending` on
   the tip and prints its sha, T. On exit 3 (no `<gate_post_land>`, or the tip
   has a result), 4 (the fetch failed) or 6 (another run's gate is under way)
   run no gate: a later pass tries again. Call `renew` and `finish` only with
   a sha `start` printed: neither checks it.
2. Run `<gate_post_land>` on T. Green: `post_land.py finish <T> success`.
3. Red: read each red (Judge a red, with T for `R.commit`), and `post_land.py
   renew <T>` before each whole run, or another run takes the gate for a dead
   one. Green is a flake: file a finding issue. Read the others on the current
   tip: green is already repaired, so drop it; red gets its issue, below.
4. Last, once every red has its outcome: `post_land.py finish <T> failure`.
   Posted sooner, it would stop `start` at T with a red nobody judged.

### The issue

A red of the branch's that an open issue names gets no second one. The rest
get one issue labeled `agent-team/high-priority`:

- It names the red tests, or the command that stopped, and the commit.
- Its brief is complete (`plan.md`, step 3), so it can be claimed at once.
  Its file set is the files of those tests, or of what the command stopped
  on, and, when `post_land.py last-green` prints a commit, those of the PRs
  landed since.
- It carries what keeps it in this run's scope (`SKILL.md`, Scope).

While an open issue names a command, only a batch that holds the issue's
approved fix runs that command; the fix joins it whoever owns it, and even
with a full pass. So one that names `<gate_task>` holds every batch gate, one
that names a targeted command holds only the PRs that run it, and one that
names `<gate_post_land>` holds nothing.

### The pause

A person pauses landing by opening an issue labeled
`agent-team/stop-landing`, and resumes it by closing that issue; no run does
either. While it is open, `batch.py merge`, `batch.py land` and `land.py` exit
3 with `landing paused by #I`: land nothing more this pass. Gates, `merge
--full`, `passed`, reviews, development and closing a spike go on.

A pause opened seconds ago can be missed, and one closed seconds ago can
still stop a landing, which a later pass makes: GitHub's label search lags.
`batch.py land` meets it only after it posts its gate lines, and may have
pushed a base update: leave both. That update gets its delta review, and the
pass after the pause starts again at `batch.py merge`.

## After landing

- Fast-forward the main worktree's local `<integration_branch>`, which
  project tooling may diff against: `git fetch <remote>
  <integration_branch>:<integration_branch>` from the main worktree. Git
  refuses that while some worktree has the branch checked out; run `git fetch
  <remote> && git merge --ff-only <remote>/<integration_branch>` in that
  worktree instead. Then
  apply whatever the overlay and local bodies say follows a git update.
- Close the delivered issue with a handoff comment, drawn from the Dev
  record's "left undone" and the review record's "watch next". A PR into a
  non-default branch does not close its issue on GitHub's own.
- Close any umbrella issue whose sub-tasks have all landed, with a handoff,
  unless it is labeled `agent-team/auto`: that one stays open until the
  owner accepts it (`accept.md`).
- An issue that depended on this one may now be claimable; the next `run`
  pass picks it up.
- In the short window, Red branch says how `<gate_post_land>` runs, in place
  of this item. When a `run` invocation (`SKILL.md`, The quiet pass) has
  landed anything and `<gate_post_land>` is set, run it once on the new tip
  before each quiet-pass report. It is judged as a delta: if it is
  red, run it on the tip from before this run's first landing, and file
  each failure that is new as a finding issue. A project that runs its
  post-land gate on its own schedule (daily, say) leaves `gate_post_land`
  unset.

## Stacking

A task claimed while its dependencies are open branches from the topmost
dependency PR's head and targets that PR's branch (`SKILL.md`, run step 1);
independent tasks do not stack. Linking the chain with `gh stack` (the
`github/gh-stack` extension) is recommended, not required.

- Link a chain whole or not at all, and only when you mean it (`gh stack
  unstack` can refuse):
  `gh stack link --base <integration_branch> <bottom-pr> ... <top-pr>`, re-run
  whenever a PR joins, held members included (linking lands nothing). A
  chain holding another session's PR (`SKILL.md`, Scope) stays unlinked:
  linking retargets that session's PRs. Only
  linked members are retargeted when a parent lands. A fork (two or more open
  PRs based on one open PR's branch) links at most one arm. Drift check:
  every open PR based on another open PR's branch sits in one stack, fork
  arms and chains holding another session's PR excepted
  (`gh api "repos/<repo>/stacks?pull_request=<n>"`).
- Land a stack one PR at a time with `land.py` (in the short window, through
  `batch.py`), never with `gh stack merge`:
  it takes no message and force-pushes the child after landing. Never run
  `gh stack rebase`, `sync`, `push` or `submit` either; each rebases or
  force-pushes (`rules.md`, Branches).
- When a parent lands, GitHub retargets a linked child itself, and rebases
  it unless its branch carries merges; `batch.py land` handles the rest.
  Outside it, an unlinked child (a fork arm, or a chain never linked) gets
  its base patched
  (`gh api -X PATCH repos/<repo>/pulls/<child> -f base=<integration_branch>`)
  and the new tip merged into it, so its diff shows only its own changes,
  then gets the round comment that `rules.md` (Branches) requires. A child
  whose parent closed unmerged never gets its base patched: it still
  carries the parent's commits, and `pr_state.py` holds it once its base
  reaches `<integration_branch>` (Holds).
