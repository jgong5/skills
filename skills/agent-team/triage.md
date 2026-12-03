# triage: take third-party issues and PRs into the flow

`/agent-team triage <#N ... | description>` takes issues and PRs that did
not come through agent-team -- opened by hand, by another tool, by someone
outside the project -- into the flow. `pr_state.py` holds every PR that no
claim names (`not agent-team's:`), so no run reviews, develops or lands
it; this mode is how the owner lets one in. One fresh verifier per item
checks it, the owner confirms one table of outcomes, and only then does
anything reach GitHub. It runs in the owner's session, and every item it
briefs is a manual item.

**Nothing reaches GitHub before Confirm**: no issue, comment, label, edit
or close. Verifiers publish nothing, drafts stay in `<scratch>` (the
project's git-ignored scratch directory, or one the overlay body names),
so an owner who says no at Confirm leaves no trace.

## 0. Load

Step 0 (`SKILL.md`). An overlay problem stops `triage`, as it stops
`advise`: `<repo>` decides which items are read and where the table
publishes, and a table drafted against the wrong repository publishes to
the wrong items. Note the current `gh` user
(`gh api user`): Resolve needs it.

**Done when** the overlay loads clean and `rules.md` and both bodies are
read.

## 1. Resolve

- `#N` numbers and URLs name the items, issues and PRs alike. Refuse a URL
  in any other repository, naming `<repo>`.
- A description is resolved by one `gh search issues --repo <repo>
  --include-prs --state open <terms>`, and its hits are the list.
- Read each item with its comments, labels and assignees, and check
  delivery (`rules.md`): for a PR, the issues it delivers; for an issue,
  the open PRs that deliver it.
- **An item belongs to another person** when it is assigned to a login
  other than the current `gh` user, **and to another session** when it is
  an issue with a claim (`Claimed: branch <name>.`) or a PR whose head
  branch a claim on an issue it delivers names. Mark it: named or reached
  later, it gets only a comment (Publish). Assignees are how people are kept
  apart and a claim marks a session's work (`SKILL.md`, Scope); the author
  is no test, since every third-party item would fail it.

Print the list -- number, kind, title, author, and the other-owner mark --
and go straight on to Verify. Waiting for the owner here would be a second
decision; the owner decides once, at Confirm, and a wrong item costs only
its verifier, which writes nothing to GitHub.

**Done when** every item is read and the list is printed.

## 2. Verify

Dispatch one fresh background verifier per item, at most `<max_tasks>` at
once, handed what `SKILL.md` Dispatching lists with mode `manual`, its
role doc `<skill-dir>/verify.md`, its report path
`<scratch>/triage/<N>.md`, and the other items' numbers so it can name
the ones it depends on. A fresh agent per item checks the item without
this session's reading of the others, and `verify.md` holds no publishing
step, so the read-only agent never has one in context. `<max_tasks>`
already caps how much work this project runs at once.

Read each report as it arrives and check every part `verify.md` lists is
there. A verifier that ends without one is dispatched again with what it
reported; after a second miss its item's row reads `unverified` and
publishes nothing.

**Done when** every item has a complete report or an `unverified` row.

## 3. Draft

Write the drafts to `<scratch>/triage/plan.md`, in this session: triaged
items are manual, `plan` runs in the owner's session for manual items, and
the owner reviews the briefs in the same table either way, so a dispatched
planner would add an agent and no check.

1. **Order** the items by the dependencies their reports name, parents
   first.
2. **Brief** each accepted item by `plan.md` steps 1-3: an issue gets its
   own brief; a PR gets the brief of the issue it delivers, one brief
   when that issue is accepted too, or, delivering none, a new issue
   briefed from its report's problem paragraph -- never from the diff,
   which is the author's answer, not the problem. A PR's brief carries
   this line, verbatim, with one trailer per distinct commit author that
   `gh pr view P --repo <repo> --json commits` lists:

   ```
   Reference: #P by @login, not merged. Reuse its code where it fits, with these trailers: Co-authored-by: Name <email>. Once your PR is open, close #P with a link to it.
   ```

   The line is the one mark of a taken-over PR: `run` reads it in the
   brief and claims the issue while #P is still open, and the developer,
   the only one who knows when the replacement exists, closes #P. A spike
   first item gets a spike brief (`agent-team/spike`) for its report's
   measurement.
3. **Flag a conflict** when two reports state different facts about one
   `path: symbol`, name each other as merge targets, or one merges into an
   item whose own outcome is not accept.
4. **Build the table**, one row per item in dependency order: outcome,
   one-line basis, conflicts, the action Publish takes (Publish's table,
   or a comment only for another owner's item), and a link to its draft
   brief. Then a proposal row for each change outside the named list --
   a native issue's brief edit, a third-party item a duplicate search
   found, `Reference: #P` on a merge target -- since nothing the owner
   did not name changes unless the owner confirms its own row.

**Done when** every item has a row, every accepted item a brief, and every
outside change a proposal row.

## 4. Confirm

Show the table, then every brief in full, quoting each draft rather than
pointing at scratch, and ask in the message text: confirm, or edit rows.
This is the owner's one decision for the whole batch; a confirmation per
item would ask the same owner the same question once for each.

Apply each edit as written; an edit that changes an outcome redrafts that
row's brief and shows it again. A declined row, and a row whose conflict
the answer leaves open, publishes nothing.

**Done when** the owner has confirmed the table, edits applied.

## 5. Publish

First create each label a confirmed row applies and the repository
lacks, `agent-team/backlog` or `agent-team/spike`: `gh` refuses a missing
label, and Publish would stop partway. Then publish the confirmed rows in
dependency order, creating issues parents first so every `Depends on #N`
and `#I` exists when cited. Apply `<task_label>`, when set, to each issue
Publish creates or briefs, as `plan.md` step 4 does, so a run with no
argument finds it in its pool. Lint each brief as `--kind
brief` and each comment as `--kind comment`; every comment's first line
opens with a word `lint_gh_prose.py`'s `STATE` accepts, so no new state
word reaches a reader that does not know it.

| Outcome | Issue | PR |
| --- | --- | --- |
| accept | body becomes the brief, the original report kept below it in `<details>`; `agent-team/backlog` removed; `Ready: briefed for agent-team.` | the delivered or new issue gets the brief with the `Reference:` line; `Ready: taken over as #I.` on #P |
| merge into #X | `Closes as part of #X: <root cause>.`, then closed | the same comment, then closed; a proposal row adds #P as a `Reference:` on #X, and declining it leaves #P closed all the same |
| return to author | `Blocked: <what is missing>.`, `agent-team/backlog` | the same |
| reject | `Closes: <reason>.`, then closed | the same |
| spike first | a briefed spike issue labeled `agent-team/spike`; `Blocked: on #S, which measures <x>.`, `agent-team/backlog` | the same |
| leave with author | -- | `Blocked: left with you: <why>.`, `agent-team/backlog` |

Each comment's first line is followed by its report's draft comment.
`agent-team/backlog` goes on what stays open, so no run claims an issue or
acts on a PR the owner left out. A taken-over #P stays held after
`Ready: taken over as #I.`: no claim names its branch.

An item of another person or session, named or reached by a proposal row,
gets only a comment: its row's first line as a request to its owner,
`Needs ruling from @<assignee>: <outcome>?` for another person's,
`Needs owner ruling: <outcome>?` for another session's, then its report's
draft comment. No label, edit or close: its owner decides, and no label
means nothing holds on the question.

An edited brief posts `Brief updated: <parts>. <link to the issue>` on each
open PR that delivers it (`plan.md` step 4).

**Done when** every confirmed row is published and every text linted clean.

## 6. Report

In the conversation: whether anything blocks; each row with its link and
what was published; the rows that published nothing and why; the issues
claimable now; each PR waiting for its replacement. End with the next
action, a `/agent-team run` whose scope names the new and accepted issues.

**Done when** the report is given.
