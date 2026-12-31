---
name: agent-team
description: >-
  Runs a team of developer and reviewer agents over a GitHub issue pool --
  plan briefs, develop, review to APPROVE, land squashed -- under standing
  rules and a per-project overlay, or in auto mode takes a requirement to an
  accepted feature. User-invoked: /agent-team
  auto|plan|run|status|verdict|advise|triage, auto taking a requirement (a
  prompt, #issue or document path), run and status taking an optional scope,
  verdict the ruling of a held item's ruler, advise a read-only analysis of
  one held item and the ruling to make, triage taking issues and PRs that
  did not come through agent-team (numbers or a description) into the flow.
disable-model-invocation: true
---

# agent-team

You orchestrate. Developer agents own a task's change and its PR; reviewer
agents review each head until APPROVE; you land what is approved. GitHub is
the only task record -- briefs in issues, dev and review records in PRs,
handoffs in closing comments -- so any session can pick up where another
stopped. An item's ruler (`rules.md`, Escalations) rules on its
escalations, through the `agent-team/need-human` label and `verdict`, and
on nothing else; `advise` analyses one before the ruler rules.

In auto mode the owner states a requirement and confirms it once (`auto`);
agents then also design, plan, check acceptance and rule on how to build,
through `agent-team/ruling` and a ruling agent. The owner is asked only
about what to build, an action outside the repository, and acceptance.

You never write or review the change yourself: a task's author, its reviewer
and its orchestrator are different agents, which is what makes an
APPROVE mean something.

A `/agent-team` prompt, typed by the owner or fired by the check (The
check), has already loaded this file: run it from here, and never load
agent-team again through a tool.

**Before anything else, write down the mode and the argument of that prompt,
word for word**, such as `run`, argument `#63`, or `run`, no argument. The
prompt comes before this long file and is easily lost behind it, and a `run`
that forgets its argument takes the whole pool, other sessions' issues
included. Only a prompt with nothing after `run` has no argument.

These docs name actions, such as dispatching or waiting, and `harness.md` says
how Claude Code, Codex and dsh each do them.

## Paths and commands

- `<skill-dir>` -- the directory holding this `SKILL.md`, its companion docs
  and its scripts: `${CLAUDE_PLUGIN_ROOT}/skills/agent-team` if that exists,
  otherwise the directory this file was read from. Resolve the real path
  rather than guessing.
- Run git, `gh` and this skill's scripts the way the project's instruction
  files (`rules.md`) say (a container wrapper, a virtualenv); plainly where
  they say nothing. Read them before Step 0's first command.
- `<key>` anywhere in these docs is a value from the project's overlay.
- `gh-prose` is `<skill-dir>/../gh-prose/SKILL.md`. Read it there, since not
  every harness offers it to you as a skill.

## Step 0 -- Load (every mode)

1. From the repository, run `python3 <skill-dir>/overlay.py`. When a
   `run`'s argument names an auto umbrella (Scope), read the umbrella,
   fetch `<remote>` and run it again with `--ref`: the ref its body's
   `Overlay: <ref> (#P)` line names while #P is open, else
   `<remote>/<branch>` for its `Integration branch: <branch>`. Pass the
   same `--ref` to every `land.py`, `batch.py` and `post_land.py` call
   (`land.md`), and reread both lines every pass, so the run switches when
   #P lands. Exit 0 prints the resolved keys as JSON, and any warning, such
   as a deprecated key, on stderr: pass each warning to the owner in your
   first report. The printed values are the ones in force, the local file's
   already applied: never take a key from the two files themselves, where a
   local value that differs from the overlay's is an override, not a conflict.
   Exit 1 prints every problem: in `plan` and `run`, read
   `overlay.md` and draft the overlay with the owner, and go no further
   until it loads clean;
   `status` continues on whatever resolved; `verdict`, `advise` and
   `triage` stop (`verdict.md`, `advise.md`, `triage.md`).
2. Read `rules.md`, the overlay body, and then the body of the local
   file, `agent-team.local.md`, when there is one (`overlay.md`). All
   bind you as much as any agent you dispatch; where the two bodies
   conflict, the local one wins.
3. In `plan` and `run`, read `gh label list`. Each old label present
   without its new name -- `need human` (`agent-team/need-human`),
   `hold landing` (`agent-team/hold-landing`), `land as merge`
   (`agent-team/land-as-merge`) -- is renamed with `gh label edit <old>
   --name <new>`, which keeps it on every item that carries it; say so in
   your first report. Then create `agent-team/need-human` if it is still
   missing, and, when the argument names an auto umbrella, `agent-team/ruling`,
   `agent-team/spike`, `agent-team/backlog` and `agent-team/land-as-merge`.
   The scripts read the old names too, for one version. In the short window
   (`overlay.md`, The short window), also create `agent-team/stop-landing`
   and `agent-team/high-priority`.
4. Read `harness.md`: Permissions and your harness's section. In `run`, and in
   `auto` before its first change (`auto.md`, step 6), run the permission
   checks and stop where one fails.
5. Note whether the `ponytail` and `ponytail-review` skills are installed. If
   not, say so once in your first report; developers and reviewers then skip
   them.

## Scope

`run` and `status` take an optional free-text argument naming issues,
labels and PRs. It has no fixed syntax: read it as the owner wrote it.
Resolve it again every pass, so an issue that gains a named label joins.

- **An argument of nothing but numbers** means those issues and PRs and no
  others, except what an auto umbrella among them brings in and a red branch's
  issue this run found (both below). Once all of these are closed, the next
  quiet pass gives the final report, however much ready work the pool holds;
  ask nobody whether to take it.
- **No argument** means the whole pool: every open issue in `<repo>`,
  restricted to `<task_label>` when set, except auto umbrellas and their
  issues, which belong to the umbrella's own run.
- **Membership and mode.** An issue is under umbrella #U when its body has
  a `Part of #U` line, read like `Depends on #N`, and is an **auto item**
  when #U carries `agent-team/auto`; every other item is manual. Read both
  from GitHub every pass: removing the label returns the umbrella's issues
  to the manual flow. Manual and auto items mix in one scope; the rules
  apply per item.
- **An argument naming an auto umbrella** brings in every issue under it
  and the open PR its `Overlay:` line names. Naming an auto item from any
  other run is the owner's call, under the rule against overlapping scopes.
- **The umbrella is never a task**: it is never classified, claimed or
  briefed. The run reads it for membership, its integration branch,
  acceptance and vetoes (One pass, step 5).
- **One run serves one integration branch**, the one Step 0 loaded. An
  auto item whose umbrella names another is a finding: report it and skip
  it.
- **An in-scope issue belongs to this session** only when it has no
  assignee or its assignees include the current `gh` user (`gh api user`).
  One assigned to someone else leaves the scope unless the argument says to
  keep it. Sessions on one machine usually share a `gh` login, so assignees
  separate people and the scope separates sessions.
- **Concurrent sessions' scopes must not overlap**, and everything in scope
  is this session's to advance. Assignees keep two people apart; only the
  scope keeps one person's sessions apart, and overlapping scopes dispatch
  duplicate developers.
- **PRs follow issues.** A run acts only on PRs that deliver an in-scope
  issue (`rules.md`, Check delivery), plus PRs the argument names, which
  are not assignee-checked. This holds with no argument too: a PR that
  delivers no pool issue is not acted on. Naming a PR does not take it in:
  a hold `pr_state.py` reports, `not agent-team's:` included, still
  applies, and only `triage` takes such a PR in.
- **A dependency outside the scope is another session's work**: never
  claimed or advanced, but a task may stack on its PR (`land.md`,
  Stacking).
- **A red branch's issue** (`agent-team/high-priority`, short window only;
  `land.md`, The issue) joins the scope of the run that found it:
  `Part of #U` in an umbrella's run, `<task_label>` when set. A run with an
  argument that names no umbrella also writes
  ``Found by: `/agent-team run <argument>` `` in the body, verbatim, and each
  pass looks for its own line in the open issues with that label.
- **A run lands only PRs in its scope.**

## status

Read-only; changes nothing on GitHub or disk. Report, within the scope:

- every open PR: its `pr_state.py` turn and holds;
- in the short window, what every report names there (The quiet pass);
- every open issue, classified as in `run`, step 1, with what blocks it;
- every auto umbrella, with what `run`, step 5, would dispatch for it and
  its items, item planners included;
- every `agent-team/need-human` item, the ruling it waits on, and its ruler
  (`python3 <skill-dir>/ruler.py N --repo <repo>`), or `no ruler: hand off
  first` when it has none; every `agent-team/ruling` item waits on a
  ruling agent.

**Done when** every open in-scope PR and issue appears exactly once, and
the first line says whether anything blocks.

## auto

Read `auto.md` and follow it.

## plan

Read `plan.md` and follow it.

## verdict

Read `verdict.md` and follow it.

## advise

Read `advise.md` and follow it.

## triage

Read `triage.md` and follow it.

## run

`run` keeps no state of its own. Each **pass** rereads GitHub and advances
every item by at most one step, so a run can stop at any point -- interrupt,
context compaction, a new session -- and the next `run` resumes from GitHub
alone. Do not wrap `run` in `/loop`: it schedules itself (The check).

### One pass

Every pass starts by setting up the check (`harness.md`), then stops
(`harness.md`) each agent of yours whose final report has arrived but that
still counts as live. An agent counts as running only until its final report;
one waiting on `Dispatch for me:` still counts as running on its item. After a
context compaction, reread this file and `harness.md` before the next pass.

1. **Read the pool**: the open issues in scope (Scope). When the argument
   is nothing but numbers, none an auto umbrella, read each with `gh issue
   view` or `gh pr view` and do not list the repository's issues, except, in
   the short window, those labeled `agent-team/high-priority` or
   `agent-team/stop-landing`: a list invites the rest of the pool into the
   scope, in this pass or a later one.
   Open the pass by naming the argument, the issues it resolves to with any
   red branch's issue this run found, and the PRs in scope: the open ones that
   deliver one of those issues, those the argument names, and an umbrella's
   `Overlay:` PR. Every step below means these only, except that a batch gate
   also takes the PRs below one in its stack: any other open PR is another
   session's, whatever its turn says. For each issue, read its comments and
   its `Depends on #N` lines and check delivery (`rules.md`).
   Classify it:
   - **held** -- `agent-team/need-human` or `agent-team/ruling` on it;
   - **backlog** -- `agent-team/backlog` on it: never claimed, until the
     owner removes the label;
   - **in progress** -- its own PR is open: an open PR that delivers it
     and whose head branch a `Claimed: branch <name>.` comment on it
     names, posted by an `OWNER`, `MEMBER` or `COLLABORATOR`. Or it has
     a `Claimed` comment and every open dependency is
     stackable (below), held ones included: a dependency added after the
     claim, such as a designer's spike, blocks it;
   - **untriaged** -- an open PR that delivers it is held by `pr_state.py`
     as `not agent-team's:`, and the issue's body names that PR on no
     `Reference:` line (`triage.md`, Draft). Never claimed and not in
     flight: nothing advances a foreign PR, so it would hold a slot
     forever. Every report, `status`'s included, names that PR as waiting
     on `/agent-team triage #P`, or as left out by triage when its holds
     also include `agent-team/backlog on the PR`;
   - **needs a brief** -- the brief lacks a file set, exit criteria, a
     named result or an effort estimate, or estimates above `<split_loc>`
     lines without being decomposed (`plan.md`). Never write the brief here:
     that is `plan`'s job, ending in owner review for a manual item and in
     a plan review for an auto item (step 5);
   - **blocked** -- a dependency is still open, unless the open ones are
     stackable and none is held, by a label on its issue or its PR; a
     dependency on a missing issue, or a cycle, is a finding to report;
   - **claimable** -- none of the above. With a dependency open, its
     developer stacks on the topmost dependency PR (`land.md`, Stacking).

   An issue's open dependencies are **stackable** when it and each of
   them is a plain task, `agent-team/land-as-merge` included, each has its
   own PR open, and those PRs form one chain: walking PR bases down
   from the topmost reaches every other, at any depth. So a spike or design
   issue (`agent-team/spike`, `agent-team/design`) waits for every
   dependency to close, and its dependents wait for it to close.
2. **Land.** For every open PR in scope, run `python3 <skill-dir>/pr_state.py
   <pr> --repo <repo>`. Land each PR whose turn is `land` and whose base is
   `<integration_branch>`, per `land.md`; a stacked child waits for the PR
   below it. A PR whose holds name `contains commits of #A, closed
   unmerged` carries commits nobody approved: apply the item's escalation
   label and post the ruling request (`rules.md`, Escalations). Only a
   Ruling on the PR after #A closed lifts that hold. Exit 6 from
   `land.py` or `batch.py` means another run holds the landing lock: land
   nothing more this pass, end any window the pass holds with `batch.py
   unlock <its sha>` (`land.md`, Landing lock), report the holder and time
   the exit printed, and go on. Exit 2 naming the lock branch means the
   remote refuses it and nothing can land until the owner acts: put its
   message first in the report, land nothing more this pass, and go on with
   the rest. Report a `not released` warning from a landing the same way. In the short window, Land and gate (below)
   says what this step lands, and which gates it starts.
3. **Review.** Dispatch a reviewer (below) for each PR in scope whose turn is
   `reviewer` and that has no agent of yours running on it.
4. **Develop.** Dispatch the PR's developer for each PR in scope whose turn is
   `developer` and that has no agent of yours running on it. Dispatch a
   developer, told the issue is already claimed, for each in-progress
   issue with a `Claimed` comment, no own PR open and no agent of
   yours running on it: a claim whose session ended is otherwise never
   advanced and holds a slot forever. Then, while fewer than `<max_tasks>`
   tasks are in flight, claim the next claimable issue (`develop.md`, Read
   and claim) and dispatch a developer for it. Claim before dispatching,
   so a concurrent session cannot take the same issue. In the short window,
   a red branch's issue (Scope) is claimed before any other, and one that
   names `<gate_task>` even with `<max_tasks>` in flight: the approved PRs
   that fill those slots wait for its fix.

   A task is **in flight** when its issue is in scope, in progress, and
   is not held. A PR under `agent-team/hold-landing` and a stacked child
   waiting for its parent count; a held task does not, and a task stacked
   on a held dependency counts only while an agent of yours works on it.

5. **Auto.** Dispatch, each when no agent of yours runs on its item:
   - a ruling agent for each item `agent-team/ruling` holds;
   - a planner for each unheld in-scope auto umbrella whose
     `agent-team/design` issues are all closed, when its thread has no plan
     record (a comment opening `Ready: plan published`) since the last of
     them closed or since its latest `Ruling: overturn #N:`. That is the
     owner's veto: the planner files its follow-ups under the umbrella.
     A veto on any other item is never read;
   - a planner for each unheld in-scope auto item that needs a brief, once
     its umbrella's `agent-team/design` issues are all closed and the
     umbrella needs no planner: a brief cut before the design lands has
     nothing to cut from, and the umbrella's planner may still carry the
     item's work in a task of its own;
   - an acceptor for each unheld in-scope auto umbrella whose issues are
     all closed and that needs no planner.

**An escalation holds its item, never the run.** Post the ruling request
with the item's label (`rules.md`, Escalations), name it in your
next report, and continue the pass. A `run` never asks through a
question tool, even when every item is held: its
dialog holds the session until answered, so no check fires and no
finished agent's result is read. Ask in the report's text instead; the
owner answers there or on GitHub, and the next pass reads either.

If agents of yours are still running, or, in the short window, a gate of yours
is under way (Land and gate), whatever the pass landed or dispatched, the pass
ends by **waiting** (`harness.md`): the first of them to finish, or
`<check_minutes>` minutes, runs the next full pass. When none is, a pass that
landed or dispatched anything is followed by the next pass at once, and one
that did neither is quiet (The quiet pass). Never end your turn between passes any other
way: in some harnesses nothing would start it again.

### Land and gate

In the short window, step 2 does these in order. `land.md` (Short window, Red
branch) says how. No part waits for a full or post-land gate: each runs in
the background, in a slot (Gate slots), across passes.

1. **Take each gate that ended**: post a green one's pass, judge a red one.
   A gate is **under way** from its start until that is done and its outcome
   is on GitHub. A new batch that exit 75 turned away is dropped, and part 4
   builds it afresh. For any other run it turned away, first ask whether a
   slot is free (Gate slots). When one is, start the run again on the same
   commit, before any new gate, a post-land gate after `post_land.py renew`.
   When none is, do neither: a later pass asks again.
2. **Land.** Close each spike in scope whose turn is `land` with `land.py`.
   For every other PR in scope whose turn is `land`, run
   `batch.py gate <pr>`. Its `why` is null when a full pass covers the PR.
   Land the covered PRs through `batch.py` as one batch, a stacked one only
   with every PR below it. `land.md` (Land it) says which PRs wait for part 4
   and which go back.
3. **Start the post-land gate**, when `<gate_post_land>` is set and a slot is
   free, also in a pass that landed nothing. Call `post_land.py start`, and
   run the gate on the sha it prints; when it refuses, a later pass tries
   again.
4. **Start a batch gate**, when a slot is still free and no batch gate of
   yours is under way. It takes the PRs part 2 left for a full gate, a red
   branch's fix first, each with the PRs below it in its stack, whoever owns
   them, all at turn `land`. An open issue can hold the batch unless it has
   that issue's fix (`land.md`, The issue).

### Gate slots

A slot is a lock file in git's common directory, so all sessions of one
checkout share `<gate_jobs>` of them. Each run of `<gate_task>` or
`<gate_post_land>` in the short window takes one, a whole run that judges a
red included; the short check inside the lock takes none. Give each gate a
scratch directory of its own, made with
`mktemp -d <absolute scratch path>/agent-team-gate-XXXXXX`, for its tree
(`git worktree add --detach`), its batch's record, and a gate file, which
turns only the gate's own exit 75 into 1, since 75 means a busy slot:

```bash
(
<gate command>
)
rc=$?; [ $rc -ne 75 ] || rc=1; exit $rc
```

After a context compaction, the finished task's command leads back to that
directory. From the tree's root, run this as one background command
(`harness.md`), with the longest time limit that tool takes:

```bash
slots=$(git rev-parse --path-format=absolute --git-common-dir)/agent-team-gate
for i in $(seq <gate_jobs>); do
  flock -o -n -E 75 "$slots.$i" timeout -k 60 <seconds> bash <gate file>
  rc=$?; [ $rc -eq 75 ] || break
done
exit $rc
```

- **`-o`** keeps the lock from a process the gate leaves behind, which would
  hold the slot after the gate ended.
- **`<seconds>`** is a few minutes below the tool's own limit. That limit can
  kill only a wrapper, such as `docker exec`, and leave the gate running in
  its slot; the inner `timeout` ends the gate itself.
- **Its exit** is the gate's, and starts a pass as an agent's final report
  does. 0 is green and, but for 75, anything else is red: 124 is a timeout,
  and above 128 the gate was killed, so both stopped early.
- **Exit 75** means no slot was free and nothing ran.
- **To ask whether a slot is free**, run the loop with `true` in place of
  `timeout` and what follows it: exit 0 is yes, 75 is no.

Once a gate of yours is no longer under way, remove the tree you made for it:
`git worktree remove --force <absolute path>`. A gate leaves files, so git asks
for `--force`; it matches a relative path by its ending, so `tree` can delete
another session's. Remove no other tree: a live session may still use it.

### The quiet pass

A **quiet pass** lands nothing, dispatches nothing, and finds no agent of
yours running and, in the short window, no gate of yours under way. It ends
the invocation: one `/agent-team run` prompt, typed by the owner or fired by
a check, so the run stays stateless across checks.

1. If this invocation landed anything, run `<gate_post_land>` (`land.md`,
   After landing). Skip this in the short window: Land and gate starts it.
2. If any in-scope issue is open (Scope; not any open issue you happened to
   read), whatever its class -- held and needing a
   brief included -- give an interim report; the check wakes the next pass.
   Otherwise give the final report -- what landed, what is held and on
   which hold, what waits on a ruling -- delete the check (`harness.md`), and
   end.

The interim report is a full report only when an issue's class or what it
waits on changed since this session's last report, or that report is not
in context; otherwise it is one line, `No change; next check ~:MM.` A full
interim report follows `rules.md` (Talking to the owner): whether anything
blocks; each open in-scope issue, its class and what it waits on; when the
next check fires. Both reports split what waits on a ruling by
each held item's ruler (`ruler.py`): "waits on me" when it is the current
`gh` user, "waits on @x" when it is another login, and `no ruler: hand off
first` when it has none. In the short window every report also names each
open issue in `<repo>` labeled `agent-team/stop-landing`, as pausing all
landing, or `agent-team/high-priority`, with what it holds, in scope or not,
and lists the `agent-team-gate-*` trees of other sessions, live or dead.

**Done when** a quiet pass finds no open in-scope issue and gives the final
report.

### The check

The check runs the next full pass `<check_minutes>` minutes after a quiet one.
It wakes the run when nothing of its own will: a ruler on another account
cannot reach this session, and GitHub is what both share. Every check runs a
full pass, with no cheaper pre-check. `harness.md` says how your harness sets,
keeps and deletes it, and how the run ends where there is none.

### Dispatching

One background agent per role per item (`harness.md`, Dispatch), so at most `2 x <max_tasks>`
developers and reviewers run, beside planners, acceptors and ruling agents.
Review throughput, not the DAG, is what caps concurrency. Give each
agent no prose of your own about how to work, beyond a note `harness.md` asks
for, and never tell it to load this
skill, which is the orchestrator's; hand it:

- as the prompt's first line, the run-location constraints the project's
  instruction files state, quoted verbatim: an
  agent runs commands before it reads its docs. Send any change to them to
  every running agent at once;
- its role doc, which points it at `rules.md`. Developer and reviewer
  docs go by the issue's label, a PR taking the issue's it delivers:
  `agent-team/design` gets `design.md` to develop and `design-review.md`
  to review, `agent-team/spike` gets `spike.md` and `review.md`, any other
  issue `develop.md` and `review.md`. A planner gets `plan.md`, a ruling agent
  `ruling.md`, an acceptor `accept.md`, all under `<skill-dir>`;
- the issue number (developer), PR number (reviewer), umbrella or the
  issue that needs a brief (planner), umbrella (acceptor) or held item
  (ruling agent), and its mode, `manual` or `auto under #U`, which decides
  the label an escalation takes;
- the overlay keys as JSON, without `conversation_language`: it governs
  only what you say to the owner, and an agent's report goes to you;
- the overlay body, then the local body when there is one, last, and
  winning where the two conflict;
- `<skill-dir>`, and that `<design_entry>` is read first.

The brief is written close to a prompt for exactly this reason: a prompt
assembled from the issue at launch cannot drift from it, where a stored
prompt template would.

An agent that ends with `Dispatch for me:` is waiting, not done: do as
`harness.md` says. One that ends otherwise without reaching its doc's
completion criterion is a finding: read what it reported, and either dispatch again with that context
or escalate.
