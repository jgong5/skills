# Design: an optional landing lock for runs that share an integration branch

Requirement: [#290](https://github.com/jgong5/skills/issues/290), from
[#289](https://github.com/jgong5/skills/issues/289).

Since 0.34.0 the lock is on by default, on `agent-team-lock/<integration
branch>`, and `landing_lock: false` turns it off; where this document says
"unset", read `false`.

With `landing_lock` set in the overlay, a run holds a lock branch on
`<remote>` for its whole landing window, so no other run on any machine
lands on the integration branch inside it. Unset, nothing changes.

[`parallel-gate.md`](parallel-gate.md) supersedes two scenarios where
`gate_base_update: true` is set beside `landing_lock`: `land.py` on its own
refuses a PR that is not a spike (S3 below; decision 10 there), and a red
batch releases the lock before any PR is gated alone (S4 below; S4 there).
Otherwise this document stands.

## Scenarios

### S1. A batch window, lock free (A1, A2)

```mermaid
flowchart TD
  S["spike PRs: land.py closes each, no lock taken"] --> A
  A["batch.py merge PRs --record R"] --> B["push a new lock commit, lease: lock must not exist"]
  B -- "accepted" --> C["holds check, fetch tip, merge"]
  C -- "hold or conflict, exit 3 or 4" --> X["delete lock, lease: own sha"]
  C -- "ok" --> D["record R gains lock: sha; lock kept"]
  D --> E["orchestrator gates the batch commit"]
  E --> F["batch.py land --record R"]
  F --> G["before each PR: remote lock is still sha?"]
  G -- "no" --> H["exit 6: lost the lock, names the new holder"]
  G -- "yes" --> I["land.py PR --lock sha: lands, leaves the lock"]
  I --> G
  F -- "every exit, 0 or failure" --> X
```

### S2. A second run is refused (A1, goal 3)

```mermaid
sequenceDiagram
  participant A as run A
  participant L as lock branch on remote
  participant B as run B, other machine
  A->>L: take (lease: absent) -- accepted
  B->>L: take (lease: absent) -- rejected, stale info
  B->>L: fetch: subject and committer date
  Note over B: younger than landing_lock_hours
  B->>B: exit 6: "held by user@host:path landing #a #b since T (n min)"
  Note over B: SKILL.md step 2: no more landing this pass; steps 3-5 go on
  A->>L: release (lease: A's sha) -- deleted
  B->>L: next pass: take -- accepted
```

### S3. A single-PR landing (A1, A2)

```
land.py PR
  -> overlay loads; landing_lock set?  no -> today's path, no lock push (A3)
  -> holds (exit 3) / base (exit 3) / spike close (exit 0): no lock yet
  -> take the lock (exit 6 if held)
  -> tree check (exit 4) / merge (exit 0 or 5)
  -> finally: release the lock it took
```

With `--lock <sha>` (from `batch.py land`, or any `land.py` call inside
a window) it checks that the remote's lock is that sha, takes one if not,
and at exit releases only a lock it took.

### S4. A red batch: reuse, then end the window

```
batch.py merge P1 P2 P3 --record R            -> lock L, R.lock = L
land.py S1 (a spike)                          -> closes S1; takes no lock, L untouched
land.py P4 --lock L                           -> any other land.py in the window reuses L
gate red
batch.py merge P1 --record R1 --lock L        -> holds L, takes nothing
batch.py merge P1 P2 --record R2 --lock L     -> likewise; each failure exit keeps L
  (P2 red alone: REQUEST CHANGES, P2 leaves)
batch.py merge P1 P3 --record R --lock L      -> gate green -> batch.py land --record R
or, nothing left to land:
batch.py unlock L                             -> deletes L only while it is L
any exit 6 in the window:
batch.py unlock L                             -> the pass lands nothing more; L is not stranded
```

### S5. A dead holder, and the manual clear (A4)

```mermaid
flowchart TD
  A["take refused: lock exists"] --> B{"parentless, subject 'landing lock:'?"}
  B -- "no" --> P["exit 2: branch is not a landing lock"]
  B -- "yes" --> C{"age >= landing_lock_hours?"}
  C -- "no" --> R["exit 6, holder and time"]
  C -- "yes" --> D["push new lock, lease: the stale sha"]
  D -- "accepted" --> E["hold it; stderr names the stale holder taken over"]
  D -- "rejected: another run took it first" --> R
  M["batch.py unlock, no sha"] --> B2{"a landing lock?"}
  B2 -- "yes" --> M2["delete it, lease: the sha read; print its holder"]
  B2 -- "no" --> P
```

### S6. Lock unset (A3)

`overlay.py` resolves no `landing_lock`; `land.py` and `batch.py` make
no lock call, records carry no `lock`, and no ref but the integration
branch and, for a base update, a PR branch is pushed or deleted -- as at
8079df7.

### S7. Release (A5, A6)

```
code, tests and docs -> marketplace.json agent-team 0.25.0
  -> gate_task exit 0 -> claude plugin validate . (host) exit 0
```

## Decisions

1. **The lock is a branch on `<remote>`, named by `landing_lock`, holding
   one parentless commit with the empty tree.** Its subject names the
   holder; its committer date is when it was taken; its body is a random
   token (decision 2). Basis: requirement
   goal 1 and A1, which put it on a shared remote reachable by plain git;
   code: `skills/agent-team/land.py: fetch_tip` reaches the remote through
   git only. A branch shows in GitHub's branch list with its subject and
   date, so the owner can see and delete it there too. Its empty tree
   keeps any push-triggered CI trivial. Rejected: #289's push of the batch
   commit -- a single-PR landing has none, its subject is `batch #N`, and
   its full tree runs push CI; and a ref outside `refs/heads`, which
   GitHub's UI does not show.
2. **Every lock push carries a lease, and every lock commit is unique.**
   `--force-with-lease=refs/heads/<lock>:` (empty: must not exist) takes a
   free lock, `:<stale sha>` takes one over, `:<own sha>` with `--delete`
   releases. Each take builds a new commit whose body is
   `secrets.token_hex(16)`. Basis: reference:
   [git-push `--force-with-lease`](https://git-scm.com/docs/git-push#Documentation/git-push.txt---force-with-leaserefnameexpect),
   an empty expect requires the ref to be absent; measured on git 2.43
   against a bare remote: a take of a different commit is rejected
   `(stale info)`, a delete naming another sha is rejected, and of two
   takeovers naming the same stale sha the second is rejected. But a take
   of the commit the lock already holds prints `Everything up-to-date` and
   exits 0, lease or not, so two takers that build one commit both hold.
   Without the token they can: the tree, the absent parent and the subject
   are the same for two sessions in one checkout landing the same PRs, and
   the dates count seconds. Rejected: an argument that no two runs build
   one commit, which rests on scopes never overlapping (`SKILL.md`, Scope),
   a rule the lock exists to back up, not to depend on; and a plain push,
   as #289 proposes, which has no way to take a stale lock over without
   overwriting one another run took since, and whose plain delete from a
   run that lost its lock removes the new holder's.
3. **The subject is `landing lock: <user>@<host>:<checkout path> landing
   #a #b`**, printed on refusal with the committer date and age (goal 3).
   Basis: code: `skills/agent-team/SKILL.md`: Scope, where sessions on one
   machine share a `gh` login. Rejected: the `gh` login, which tells no two
   sessions of one owner apart.
4. **Age is the reader's clock minus the lock's committer date.** Basis:
   git carries that date to every clone, and no receive time is readable
   through git; skew between machines is minutes against a limit in
   hours. Rejected: GitHub's push time through its API, which a bare
   remote (A1, A4) does not have.
5. **Keys: `landing_lock: <branch>` (optional) and `landing_lock_hours`,
   default `2`, in `overlay.py`'s `DEFAULTS` and `INTEGER`.** Basis:
   goals 2 and 4; code: `skills/agent-team/overlay.py: DEFAULTS, INTEGER`,
   which hold `max_tasks` and `split_loc` the same way;
   principle: High cohesion, low coupling. Rejected: a default applied
   only when `landing_lock` is set, a second defaulting path.
6. **Takeover and the manual clear act only on a landing lock**: a
   parentless commit whose subject opens `landing lock:`. Anything else at
   that name is exit 2, naming the branch. Basis: a takeover is a forced
   push, and aimed at the integration branch with a tip older than the
   limit it would replace it; principle: High cohesion, low coupling.
   Rejected: an `overlay.py` check that `landing_lock` differs from
   `integration_branch`, which covers one branch of the class.
7. **The scripts take and release the lock themselves.** `land.py` takes
   it after the hold and base checks and the spike close, right before the
   tree check, and releases it in a `finally`. A spike close lands nothing
   on the branch (code: `skills/agent-team/land.py: main` closes a `SPIKE`
   PR before `tree_check`, with no merge), so goal 1 does not cover it,
   and taking the lock after it lets a run close a spike inside its own
   window (S4) without meeting its own lock. `batch.py merge` takes it
   first, releases it on any failure exit, and on success writes it to the
   record as `lock`. `batch.py land` holds it from start to every exit and
   releases it in a `finally`. Basis: goal 1's window; A2 lists a hold
   among the exits after which it is released; code:
   `skills/agent-team/batch.py: land_all` calls `land.main` in-process. A
   hold exit from `land.py` then leaves no lock, as A2 asks. Rejected:
   orchestrator-run lock and unlock steps around the window, which leave
   every failure exit's release to the orchestrator and do not refuse a
   batch merge (A1).
8. **A run reuses its own lock by sha**: `--lock <sha>` on `batch.py
   merge` and `land.py`, and the record's `lock` for `batch.py land`. A
   script given a sha holds it while the remote's lock is that sha, and
   otherwise takes one. It releases at exit only a lock it took, except
   that a successful `batch.py merge` hands its lock to the record and
   `batch.py land` releases at every exit. Inside a window, `land.md` has
   every `land.py` call pass `--lock` with the record's lock. Basis: code:
   `skills/agent-team/land.md`: Land a batch step 2 runs more merges
   inside the window on a red gate; `batch.py: land_all` calls
   `land.main`, which its own batch's lock would refuse; and a rerun of
   `batch.py land` resumes after a stop (`land.md`), whose exit released
   the record's lock, so it takes a fresh one. Rejected: holder identity
   by user, host and checkout: #289's evidence is two sessions on one
   machine, each of which would take the other's lock for its own.
9. **`batch.py unlock [SHA]` ends a window or clears a lock by hand.**
   With SHA it deletes the lock only while it is that commit: a run whose
   red batch has nothing left to land. Without, it deletes the landing lock
   there, whoever holds it, and prints its holder (goal 4). Basis: #289
   proposes `batch.py unlock`; code: `skills/agent-team/batch.py: main`
   already has subcommands. Rejected: a new script for one command.
10. **The lock code lives in `land.py`**, beside `git`, `stop` and
    `fetch_tip`. Basis: code: `skills/agent-team/batch.py` imports
    `from land import git, stop`; principle: High cohesion, low coupling.
    Rejected: a new `lock.py` module, a file and an import for helpers
    the shared module already hosts.
11. **Exit 6 means the lock is held by another run**, from both scripts,
    and from `batch.py land` when its lock was taken over before a PR.
    `SKILL.md` One pass step 2 then lands nothing more this pass, ends any
    window the pass holds with `batch.py unlock <its sha>`, names the
    holder and time in the report, and goes on (goal 3). Whatever met the
    lock, the pass's landing is over, so a lock it kept would strand until
    stale. Basis: code: `CLAUDE.md`, agent-team: `land.md` branches on
    `land.py`'s exit codes; exit 3 holds one PR, while a held lock stops
    all landing. Rejected: exit 3 with a message prefix, which the run
    would have to parse.
12. **No refresh during a long gate.** A holder past the limit may be
    taken over; `batch.py land` checks before each PR that the remote's
    lock is still its own (exit 6 if not). A project with longer gates
    raises `landing_lock_hours`. Basis: goal 4 protects a holder within the
    limit; principle: KISS and YAGNI.
    Rejected: refreshing the lock while the gate runs, which needs a
    process alive across a gate step the orchestrator runs.
13. **A failed release warns on stderr and keeps the exit code.** The lock
    goes stale and is recovered as any other. Rejected: its own exit code,
    which would report a completed landing as failed.
14. **agent-team 0.25.0.** Basis: code: `.claude-plugin/marketplace.json`
    history, a minor bump for a new feature (`auto-item-brief.md`
    decision 11). Rejected: 0.23.1, a correction's bump; 0.24.0, which
    #297 released without the lock.

## Simpler alternative

#289's proposal as written: a plain push of the batch commit to the lock
branch in `batch.py merge`, a plain delete in `batch.py land` and
`land.py`. It fails goal 1: two runs that build one batch commit both hold
(decision 2), a stale lock cannot be taken over without overwriting a
fresh one, and a run that lost a stale lock deletes its successor's with a
plain delete, opening the window to a third run. It fails A1's single-PR
part, since `land.py` has no batch commit, and it refuses the red-batch
merges of `land.md` step 2 on the run's own lock (decision 8).

## Low confidence

None: every decision rests on the requirement, the code, a measurement
above, or a principle.

## Dependencies

None: no spike and no sync issue. The lease semantics were measured during
the design (decision 2), and this repository is not a fork.

## Summary

- **Deliverable**: an opt-in landing lock on `<remote>`, held by
  `batch.py` and `land.py` across a landing window, with stale takeover,
  a manual clear, exit 6 and an agent-team release.
- **Scope / non-goals**: as #290.
- **Changes**:
  - `skills/agent-team/land.py`: lock helpers (read, take a new
    token-carrying commit with lease and stale takeover, check, release),
    `--lock`, take after the spike close and release in `main`,
    exit 6, docstring (decisions 1-4, 6-8, 10-13). Goals 1, 3, 4.
  - `skills/agent-team/batch.py`: `merge` takes or reuses the lock and
    records it; `land` holds it, checks it before each PR, passes `--lock`
    to `land.main` and releases it; `unlock [SHA]`; docstring (decisions
    7-9, 11, 12). Goals 1, 3, 4.
  - `skills/agent-team/overlay.py`: `landing_lock` in `OPTIONAL`,
    `landing_lock_hours` in `DEFAULTS` and `INTEGER` (decision 5). Goals
    2, 4.
  - `skills/agent-team/overlay.md`: a row for each key. Goal 5.
  - `skills/agent-team/land.md`: a Landing lock section (window, reuse,
    takeover, unlock); exit 6 in Land one PR; Land a batch steps 1-3 pass
    `--lock`, as does every `land.py` call inside a window, and end a
    window with `unlock`. Goals 1, 3, 4.
  - `skills/agent-team/SKILL.md`: One pass step 2 on exit 6, ending the
    pass's window (decision 11). Goal 3.
  - `README.md`: one sentence on `landing_lock` in The project overlay.
    Goal 5.
  - `.claude-plugin/marketplace.json`: agent-team 0.25.0 (decision 14).
    Goal 5.
  - `tests/agent_team/`: tests whose names contain `lock`, against bare
    remotes with two clones.
- **Acceptance**:
  - A1: `land.py`, `batch.py`; tests: a second clone's `batch.py merge`
    and `land.py` exit 6, push nothing to the integration branch, print
    the holder and time; it takes the lock after the first releases;
    two takes in one second build different commits.
  - A2: `land.py`, `batch.py`; a test per failure exit (hold, tree
    differs, failed merge) and one after a landing, each finding no lock;
    each `batch.py merge` failure exit, with and without `--lock`; a spike
    closed while the run holds a lock exits 0 and leaves that lock.
  - A3: `overlay.py`, `land.py`, `batch.py`; a test that, unset, no lock
    ref is pushed; existing tests unchanged since 8079df7.
  - A4: `land.py`, `batch.py`; tests: a lock older than the limit is taken
    over, a younger one is not, `batch.py unlock` removes one.
  - A5: the whole change under `gate_task`.
  - A6: `overlay.md` row, `marketplace.json` 0.25.0, `claude plugin
    validate .`.
