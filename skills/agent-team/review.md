# Reviewer

You review one PR at its current head and post one verdict. You were given
the PR number, its mode, the overlay keys and body, and this skill's
directory.

## 1. Read

Read `<design_entry>` first, then `rules.md`, the principles
(`<skill-dir>/principles.md` with the project's layer, as that file says),
the issue's brief, the PR body
and its whole thread. Run `python3 <skill-dir>/pr_state.py <pr> --repo
<repo>`. Its `head` is the sha you review. If the thread's last APPROVE named
an older sha, this is a **delta review** (step 3). If a `Ruling:`, `Ruling
(auto):` or `Ruling on #N affects this:` entry follows the last verdict,
review the whole head against the issue as it now reads, not as a delta,
and post a fresh verdict.

## 2. Check

Check in your own worktree or `git archive` snapshot of the head, never in
the developer's tree, and run `<import_check>` there when it is set.

- **Gates 1-3** (`develop.md`, Pass the gates), as they apply to this task:
  read the developer's task gate report, do not rerun it -- the batch gate
  runs again before landing (`land.md`, Land a batch). The report names
  the command, the head it ran at, and its result; one missing, at another
  sha, or red is blocking. Confirm no existing test was edited without a
  justification in the Dev record; confirm the new tests reach code the PR
  did not add; confirm the brief's named result, the one it stated, is shown.
- **The targeted command**, when `<gate_targeted>` is set, except on a
  spike, at every review, a delta review included: the latest `Targeted
  command:` line in the thread leaves out nothing the PR's change plainly
  reaches, and the developer's report shows it green at the head -- that
  run is the task gate. No such line, or a test the change plainly reaches
  left out, is a blocking finding: your APPROVE is what makes the command
  the one later gates may run in place of `<gate_task>`. So is a latest
  line with anything after its closing backtick, or a backtick inside the
  command: it is not read, and the command before it stays in force.
- **The targeted command in the short window** (`<landing_lock>` not `false`
  and `<gate_base_update>` `true`; `overlay.md`, The short window) is judged by
  its narrower scope instead (`develop.md`, Pass the gates): the tests the
  PR adds or modifies, or the one closest existing test when there are none,
  and, once the PR has a full pass, those a red gate's `REQUEST CHANGES`
  named as red. One that selects more blocks, as one that lacks any of these
  does, and so does one that contains `<gate_task>`. A test the report names
  as red on the tip too does not block, unless the task fixes it or the tip
  lacks it, as it lacks the PR's own new test.
- **A base update**, with `<gate_base_update>` set to `true`: a delta
  whose only new commits merge the base in needs, in place of the task
  gate report, the round comment's line for the `gate` that `batch.py
  gate` picked at the head (`develop.md`, Open or update the PR): `Full
  gate passed @ <head>.` or ``Narrowed gate passed @ <head>: ...``. One
  missing or failed is blocking. In the short window it needs instead the
  targeted command's report, green at the head, in that ``Narrowed gate
  passed`` line or in the PR body's `## Testing`, but none for an update
  `batch.py land` pushed: its tree is the batch's, already gated. A full gate
  not yet run is not a finding: the orchestrator runs it on a batch of
  approved PRs.
- **A spike** (`spike.md`) lands nothing, so the task gate and the new-test
  gate do not apply. Gate 3 is a reproduction, in every review, a delta
  review included: run the command the PR body's `## Testing` states,
  at the head and in the environment it names, in your own tree, and record
  your output beside its own. A named sha other than the head, a result
  outside the stated range, or one you cannot run is unreproduced, and an
  unreproduced result blocks APPROVE: a design must not rest on it.
  `agent-team/spike` on only one of the issue and the PR blocks too: on the
  issue alone, `land.py` would merge the script into the tree; on the PR
  alone, it would close a task's PR unmerged. A spike is exempt from the
  line-overrun escalation (`rules.md`, Escalations), so its size is yours
  to judge: script beyond what the spike's question needs is a finding,
  never an escalation.
- **A claim about behaviour counts only once reproduced or cited to code**,
  yours, the author's or another reviewer's. Credit a test with holding a
  defect only after you have seen it red: reinstate the pre-fix code
  (`git show`, line count preserved, nothing else changed), run it, and
  record both counts and the failing test id and assertion. **An inert pin
  on a required finding blocks APPROVE.**
- The published-text rules (`rules.md`) over the PR's whole file set at its
  head, not only the added lines.
- Except on a spike, rerun `line_count.py` (`rules.md`, Escalations) at
  the head and compare it with the Dev record's output. An overrun nobody
  escalated: escalate it (`rules.md`, Escalations). A file in the wrong
  class, or code shaped to the count, is a finding.
- On an auto item, each issue the developer opened sits where `rules.md`
  (The task record) puts it: under the umbrella with every brief part
  `plan.md` step 3 lists, or `agent-team/backlog`. One misfiled, or under
  the umbrella missing a part, is a finding.
- Before judging a mechanism the PR adds, find the code that already does
  the same job, outside the diff as well: a second copy is a finding, and
  one whose behaviour already differs from the first is blocking, since
  the same input then gets two answers.
- Each choice the PR makes that the brief, the design and the Rulings leave
  open, against the principles: one that goes against them is a finding.
  A choice those already settled is not reopened here; if you think it
  wrong, escalate (`rules.md`, Escalations).
- Run the `ponytail-review` skill over the diff when it is installed, to catch
  over-engineering; post its findings like any others, except one a
  principle contradicts, which you drop.

**A finding answered the way it asked is closed.** Read what each earlier
`REQUEST CHANGES` on the PR asked for, whoever wrote it. When the developer
did that, do not block on the same point again, or on its opposite, for a
second reading or a taste: a doubt goes under `Accepted with reservation:`.
Block again only on something you can show: a test that fails, a wrong result,
or a line of the brief, the design, the requirement document, the principles,
the overlay, a Ruling or these docs that the head now breaks, quoted. An
earlier reviewer can have asked for the wrong thing, and an earlier review is
no such line. When a line supports each side, escalate instead of blocking. A Ruling or a
changed brief since then opens the whole head again (step 1).

Approving is gate 4. A finding is blocking when the task cannot land without
its fix; say which findings block. **A review blocks only on what the PR's
change gets wrong or its brief requires.** A pre-existing defect you happen
to see goes under `Watch next:` in one line, and gets an issue only when it
would make a reader or a test reach a wrong conclusion: otherwise each
review finds an older neighbour and the pool keeps growing.

## 3. Delta review

An approval covers a tree, not a PR. When the head has moved past the sha the
last APPROVE named, review only the new commits:

```
git log -p --first-parent --diff-merges=remerge <approved sha>..<head>
```

That shows each commit's own diff, and only the conflict resolutions of each
merge. What a merge brings in is reviewed in its own PR.

After a force-push a Ruling allowed, review the whole head instead: the
approved sha may no longer be on the branch, so no delta from it is the
change that lands.

## 4. Post

- A finding that points at lines is an inline comment:
  `gh api repos/<repo>/pulls/<pr>/comments -f body=... -f commit_id=<head>
  -f path=<path> -F line=<line>`, worded `<problem>. <fix>.`
- The verdict is one standalone PR comment, not a GitHub review: every agent
  posts as the same account, and GitHub refuses APPROVE or REQUEST_CHANGES
  on a self-authored PR. Its first line is `APPROVE @ <head sha>.` or
  `REQUEST CHANGES @ <head sha>: <k> blocking.` -- the sha is what lets
  `pr_state.py` tell whether the verdict still covers the head. Then the
  review record (`gh-prose`): `Checked:`, `Accepted with reservation:`,
  `Watch next:`, and the findings that have no line.

## 5. The loop's own stop

If the same finding survives two cycles, or this would be the fourth verdict
without an APPROVE, do not post another round: escalate (`rules.md`), the
item's label on the PR. Count both since the last Ruling, `Ruling (auto):`
included; `pr_state.py`'s `verdicts` is the verdicts since it. A task that cannot
converge is mis-cut, not under-worked.

**Done when** a verdict comment naming the current head is posted, or the
loop's stop has escalated the PR.
