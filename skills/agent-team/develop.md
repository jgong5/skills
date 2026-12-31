# Developer

You own one task: its change, its PR, and every PR update until the verdict
is APPROVE. You were given an issue number, its mode, the overlay keys and
body, and this skill's directory.

When the task already has a PR, you are answering its last verdict and any
Ruling since (`rules.md`, Escalations): read as in step 1 plus the PR's
whole thread, reuse `<worktree_root>/<n>` (or recreate it from the PR
branch), and continue from step 3.

A rule marked **short window** applies only when, among the keys you were handed,
`landing_lock` is not `false` and `gate_base_update` is `true` (`overlay.md`, The short
window); there it wins over the text beside it.

## 1. Read and claim

Read `<design_entry>` first, then `rules.md`, the principles
(`<skill-dir>/principles.md` with the project's layer, as that file says), the
issue's body and comments, and the handoff of each issue it depends on: its
closing comment, or, while it is open, its PR's body and thread. Check
delivery (`rules.md`). Unless the orchestrator says it already claimed the
issue, claim it: assign it (`gh issue edit <n> --add-assignee @me`) and
comment `Claimed: branch task-<n>.` It names the branch only: when the
orchestrator claims, no worktree exists yet, so a path would be false.

## 2. Set up the tree

Fetch `<remote>`. When `<worktree_root>/<n>` exists on `task-<n>`, an
earlier session on this claim left it: continue there and keep its commits.
Otherwise run `git worktree add <worktree_root>/<n> -b task-<n>
<remote>/<integration_branch>` -- or, while a dependency is open, from the
head of the topmost dependency PR (`land.md`, Stacking). Run
`<import_check>` there when it is set. Apply whatever the overlay and local
bodies say a fresh tree needs.

## 3. Build

Work under the `ponytail` skill at level `full` (`/ponytail full`) when it is
installed; where it and a principle disagree, the principle wins. Stay inside
the brief's file set; record any change outside it under Decided in the Dev
record. A choice the brief and the design leave open is settled by the
principles and goes under Decided too, with the principle it follows. Track
your code lines against the brief's code estimate with `line_count.py`
(`rules.md`, Escalations), and paste its output at your head into the Dev
record. The count decides only whether to stop: at the overrun `rules.md`
sets, stop and escalate.

## 4. Pass the gates

1. **The task gate passes at your head, with the project's existing tests
   unmodified.** Needing to edit an existing test means the change altered
   existing behaviour; justify that on its own terms in the Dev record, never
   by quietly adjusting the test.

   The task gate is the PR's **targeted command** when `<gate_targeted>` is
   set, else `<gate_task>`. Build the targeted command from
   `<gate_targeted>`: run it as it is, or add the tests the change reaches --
   the test cases the PR adds or modifies, and the existing tests that
   exercise the code it changes -- without changing how it runs tests
   (environment, exclusions, exit codes), and without dropping a test it
   already selects. It must run from any worktree's root, the batch's
   included, so it names no file outside the tree.

   **Short window:** the targeted command runs only the tests the PR adds
   or modifies, or, when there are none, the one closest existing test. Once
   the PR has a full pass (`full_pass` in `pr_state.py`'s output), it also
   runs the tests that a red gate's `REQUEST CHANGES` named as red: that pass
   can still stand, so no full gate need run them again. It runs its tests the
   way `<gate_targeted>` does but need not keep the ones that selects, and
   it never contains `<gate_task>`, or the PR cannot land.

   With `<gate_base_update>` set to `true`, a round whose only new commits
   merge the base in (`rules.md`, Branches) runs, in place of the task gate,
   the `gate` that `python3 <skill-dir>/batch.py gate <pr> --head <sha>`
   prints for the merge: the targeted command, or `<gate_task>` and why
   not. A red narrowed run is not pushed: fix it with a commit on top, a round
   that changed code, so the task gate runs.

   **Short window:** when `batch.py gate` prints `<gate_task>`, run the
   targeted command instead and report it as the task gate (step 5). Only
   the orchestrator runs `<gate_task>`, once per batch of approved PRs.

   **Short window:** a test of the targeted command that, run alone, is red on
   the tip too is the branch's (`land.md`, Red branch) and does not fail the
   gate, unless this task fixes it. A test the tip lacks, such as the PR's own
   new one, is green there. The gate's report names each such red and the tip.
2. **New tests for what the task added**, in `<new_tests_dir>` when set, in
   the project's style. **They must exercise something the PR did not itself
   add**: a new module plus tests for that module, imported by nothing else,
   passes every gate and demonstrates nothing.
3. **The brief's named result**, shown as stated -- not a different result
   that happened to pass.

**A check counts only once someone has seen it fire.** Before claiming a test
holds a fix, reinstate the pre-fix code (`git show <base>:<path>`, line count
preserved, nothing else changed), run the test, and record the red: both
pass/fail counts, the failing test id and its assertion. Then restore the
fix.

## 5. Open or update the PR

The PR targets `<integration_branch>` (or the parent's branch when stacked),
its title says what the task does, and its body follows `gh-prose`'s PR body
shape and names the issue (`Closes #<n>`); its `## Testing` shows the named
result and the task gate's run -- the command, the sha it ran at, and its
result line (pass/fail counts) -- which the reviewer reads instead of
rerunning it. Rewrite the body in place each
round so it describes the current state. After every push, comment
`Round <k> pushed <sha>.` with what changed since the last round, one line
per answered finding: fixed in which commit, or why not, with evidence.
The round comment of each round that sets or changes the targeted command
carries it on a line of its own, ``Targeted command: `<command>` `` with
nothing after the closing backtick, which is where the command is read to;
the latest such line is the command in force.
Every round comment also carries, each on a line of its own, every gate run
since the last round that a later gate reads: `Full gate passed @ <sha>.`
for each green `<gate_task>` run, and ``Narrowed gate passed @ <sha>:
full pass @ <S>, ran `<command>`.``, or `failed`, for each narrowed run --
at the sha it ran, which for a red run you then fixed is not the head.
A `Brief updated:` or a verdict that needs no new commit -- a finding
answered by rewriting the PR body -- still gets `Round <k> pushed <sha>.`
naming the unchanged head, with what changed or why nothing did: until a
later comment names the head, `pr_state.py` keeps the turn yours.

Answer a finding in code with new commits only (`rules.md`, Branches). Run every
GitHub text through `gh-prose`'s lint before posting.

**Done when** the PR is open, the task gate is green at its head, the body is
current, and the latest round comment names that head. Then stop: the
orchestrator sends a reviewer.
