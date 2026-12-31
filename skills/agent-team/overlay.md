# The project overlay

`<repo>/.agents/agent-team.md` carries everything project-specific. A
project whose overlay is still `<repo>/.claude/agent-team.md` keeps working;
having both is a problem once they differ, since each session could follow a
different one; a link from one to the other is fine.
Move an old one only when every session on the project runs agent-team 0.31.0
or newer: older ones read only `.claude/`. Its
frontmatter is flat `key: value` lines (`#` starts a comment line); its body
is free text -- project rules and environment notes every role reads, such
as container ownership fixes or what to run after a container rebuild.
`overlay.py` parses it, fills defaults, resolves `remote`, and lists every
problem; it rejects unknown keys so a typo cannot silently fall back to a
default.

`agent-team.local.md` beside it, when it exists, holds one checkout's
local preferences and environment: the same shape, any key, and its keys
override the overlay's before the required-key and default checks. Its body
is read after the overlay's. It is found in `.agents/` or `.claude/`,
whichever directory the overlay is in, so moving the overlay strands no
checkout's local file; two that differ are a problem. Add its path to the
project's `.gitignore` to keep it out of version control, and when you move
it, move that line too, or the next `git add -A` commits it. Each problem
`overlay.py` reports from parsing either file names that file.

`overlay.py --ref <rev>` reads the overlay as committed at `<rev>` -- a
branch, a remote branch or a sha -- with `git show`, instead of from the
checkout; the local file is still read from the checkout.
No overlay at `<rev>` is a problem. A run passes the same `--ref` to
`overlay.py`, `land.py`, `batch.py` and `post_land.py` when its integration
branch is not the one checked out (one checkout serving two lines: `--ref
<remote>/<integration_branch>`, fetched), and when the overlay it runs on is
still in an unlanded PR (`--ref <remote>/<PR branch>`).

| Key | Required | Default | Meaning |
|---|---|---|---|
| `repo` | yes | -- | `OWNER/NAME` agents write to. No default: `origin` is often an upstream agents must not touch. |
| `integration_branch` | yes | -- | Where PRs land, squashed. |
| `gate_task` | yes | -- | The full gate: the batch gate before every landing (`land.md`, Land a batch) unless `gate_base_update` narrows it, and the task gate developers run when `gate_targeted` is unset. Runs from a worktree's root; exit 0 is a pass. Join commands with `&&`. In the short window (below), it runs once per batch of approved PRs, outside the landing lock. It is best run to its end there, by a script that runs every command and fails if any failed: a gate that stops at the first red (`&&`, `-x`) says nothing of what it did not run. `gate_targeted` must not contain it, or no PR lands. |
| `design_entry` | yes | -- | The document developers and reviewers read first (design principles, or the README that indexes them). |
| `remote` | no | the one remote whose URL points at `repo` | Name of that remote; set it only when zero or several match. |
| `gate_targeted` | no | -- | The starting point of each PR's targeted command, the task gate in place of `gate_task` (`develop.md`, Pass the gates). It selects the tests the change itself reaches. A project with no selector script sets it to its plain test runner, keeping `gate_task`'s exclusions. Runs from a worktree's root; exit 0 is a pass. A regression it misses still meets the batch gate before landing. |
| `gate_base_update` | no | `true` when `gate_targeted` is set and does not contain `gate_task`, else `false` | `true` or `false`, written unquoted: the parser keeps quotes, so `"true"` is a problem, as is `true` without `gate_targeted`. With `true`, a PR that already passed `gate_task` and is gated again only because its base moved runs its targeted command instead (`develop.md`, Pass the gates), and a batch of such PRs runs their targeted commands in place of `gate_task` (`land.md`, Land a batch); `batch.py gate` decides, falling back to `gate_task`, and every narrowed run is recorded on the PR. A regression only `gate_task` would catch in the merged tree can then land, so set `gate_post_land` beside it, except in the short window (below), where that key is optional and the next batch gate finds it. Together with `landing_lock`, `true` turns the short window on. |
| `never_touch` | no | -- | Repositories agents never write to (comma-separated), typically the upstream. |
| `gate_post_land` | no | -- | A gate run once on `integration_branch` after a `run` lands work, judged as a delta (`land.md`, After landing). It never holds a landing, so a change only it covers can land broken; slow tests and tests needing a scarce resource usually go here. A project that runs that gate on its own schedule (daily, say) leaves it unset. In the short window (below), it is optional too. Set, it runs on the landed tip and finds sooner what the targeted commands miss. Unset, nothing runs after a landing: each batch gate runs on the current tip, so it also tests what landed before it, and that is what such a project relies on. `gate_wave` is its deprecated alias: it still loads, with a warning, and setting both in one file is a problem. |
| `new_tests_dir` | no | -- | Where a task's new tests go. |
| `import_check` | no | -- | Command printing where the project's package resolves from, run in each tree. |
| `worktree_root` | no | `<main worktree>-worktrees`, beside it | Parent of the per-task worktrees. |
| `publish_language` | no | `English` | Language of everything published to GitHub. |
| `conversation_language` | no | the owner's own language | Language agents use with the owner, never between agents. |
| `max_tasks` | no | `5` | Tasks in flight, as `SKILL.md` (run, One pass, step 4) defines it; agents in flight are at most twice this. |
| `check_minutes` | no | `30` | Minutes between a waiting `run`'s checks of GitHub (`SKILL.md`, The check): the longest an answer from someone else waits unread. A finished agent or gate still wakes the run at once. Must divide 60. |
| `gate_jobs` | no | `max_tasks`'s value | Gates run at once when a red batch gates each PR alone (`land.md`, Land a batch). In the short window (below), full gates run at once per machine, the post-land gate counted in: set it in each machine's local file, and split the number between two checkouts on one machine. |
| `split_loc` | no | `2000` | A task estimated above this many lines, tests included, is decomposed. |
| `landing_lock` | no | `agent-team-lock/<integration_branch>` | A branch on `remote` that `land.py` and `batch.py` hold as a lock while they land, so no other run on any machine lands on `integration_branch` meanwhile. A run refused it lands nothing that pass (exit 6). The account needs the right to create, update and delete it. `false`, unquoted, turns it off: no lock is taken. An agent-team older than 0.34.0 has no default here and reads `false` as a branch name, so while some sessions still run one, name a branch in the overlay, and set `false` only once none does. Together with `gate_base_update: true`, it turns the short window on (below). |
| `landing_lock_hours` | no | `2` | Age after which another run takes the landing lock over, its holder presumed dead. Raise it above the longest landing window, gate included. In the short window (below), raise it above the post-land gate's length too: a post-land gate pending longer is presumed dead. Each full or post-land gate must also finish within the longest background timeout of the tool that runs it, since one that times out is red. |
| `task_label` | no | -- | When set, only open issues with this label are in the pool; when absent, every open issue in `repo` is. |
| `prose_tests` | no | -- | Test files that pin prose by design (comma-separated globs, relative to the repository root); "Prose is not a test subject" (`rules.md`) does not apply to them. |
| `test_files` | no | a `test`, `tests` or `__tests__` directory in the path, or a name matching `test_*`, `*_test.*`, `*.test.*` or `*.spec.*` | Files `line_count.py` counts as test lines (comma-separated globs, relative to the repository root, `*` matching `/` too); every other file counts as code. |

## The short window

`landing_lock` and `gate_base_update: true` together turn it on, so a project
that sets `gate_targeted` has it unless it sets one of the two to `false` or its
`gate_targeted` contains `gate_task`; with either off, nothing marked "short window" in these docs applies. In it no full
gate runs while the landing lock is held:

- `gate_task` runs outside the lock, once per batch of approved PRs merged
  onto the current tip.
- Inside the lock, a batch runs only its PRs' targeted commands, each the
  PR's own tests and any a red gate named (`develop.md`, Pass the gates).
  `gate_targeted` then says how those tests run, not which.
- After a landing, `gate_post_land` runs on the tip when it is set.

A regression the targeted commands miss lands. A later run of `gate_task` or
`gate_post_land` finds it, and the branch stays red until its fix lands.

## Drafting a missing or broken overlay

`plan` and `run` stop here until the overlay loads clean. Draft it with the
owner; every value you propose carries the source you read it from.

1. **Infer.** `repo` and `remote` from `git remote -v` (offer the candidates;
   flag any remote that looks like an upstream as a `never_touch`
   candidate). `integration_branch` from the default branch and any branch
   the project's docs name. `design_entry`, `new_tests_dir` and `test_files` from
   the repository's layout and its instruction files (`rules.md`); propose
   `test_files` only when the default would misclassify a file.
2. **Find `gate_task` candidates**, in this order, and stop at the first that
   names a command: the test and lint commands in the instruction files;
   the `run:` steps of `.github/workflows/*.yml` that run on pull requests;
   the conventional entry points of the build manifest (`pyproject.toml`
   pytest settings, `package.json` scripts, a `Makefile` `test` target,
   `Cargo.toml`). Combine test and lint into one `&&` line. Propose
   `gate_targeted` beside it, the project's plain test runner with the same
   exclusions when it has no selector script. It must not contain
   `gate_task`: when the plain runner is all of `gate_task`, add the lint
   command to `gate_task`, or leave `gate_targeted` out. Without it
   `gate_base_update` is off, and every full gate runs inside the landing
   lock. Tell the owner that it turns the short window on (above), and what
   that can let land.
3. **Run the candidate once** on the tip of `<integration_branch>`, in a
   worktree or `git archive` snapshot, and report its exit status and wall
   time. This run is the baseline every later gate is judged against. Run
   `gate_targeted` once too. When the gate takes over 40 minutes, propose a
   `landing_lock_hours` of at least three times its length: another run takes
   over a lock older than that.
4. **A red baseline stops the drafting.** Offer the owner these ways on: a first
   task that makes the baseline green, or a project-owned wrapper script that
   excludes the known failures by name (and fails on anything else), which
   then becomes `gate_task`. This skill keeps no list of known failures,
   because what counts as known differs per project and a list kept here
   would go stale unseen.
5. **Write the file only after the owner approves the values**: where the
   branch already has its overlay, else `.agents/agent-team.md`. Then rerun
   `overlay.py` until it exits 0.
