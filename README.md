# jgong5's agent skills

Independent plugin bundles, installed separately, for Claude Code, Codex and
DeepSeek Harness (dsh). See each bundle's own section for what it does and how
to install it in Claude Code, and [Codex and dsh](#codex-and-dsh) for the
other two.

| Bundle | Skills | What it's for |
| --- | --- | --- |
| [`amd-gpu`](#amd-gpu) | `kernel-perf` | Find a CDNA kernel's bottleneck by ablation |
| [`agent-team`](#agent-team) | `agent-team`, `gh-prose` | Run developer and reviewer agents over a GitHub issue pool, from brief to squash landing, with each item's ruler ruling only on its escalations; or, in auto mode, take a requirement to an accepted feature |
| [`auto-grilling`](#auto-grilling) | `auto-grilling` | Grill a plan to completion without stopping: each question answered with its recommended answer and logged, then one final action menu |

After installing a bundle, restart Claude Code (or start a new session) for
its skills to load. Confirm with `claude plugin list`.

## Codex and dsh

Tested with Codex 0.180.0 and dsh 0.4.0-rc.2; older versions are not
supported.

### Codex

```bash
codex plugin marketplace add jgong5/skills
codex plugin add <bundle>@jgong5
```

Start a new session, then name a skill in full: `$<bundle>:<skill>`, such as
`$auto-grilling:auto-grilling <plan>`. The short `$auto-grilling` does not
load it.

By default Codex shows the model each skill's name without its description,
so `gh-prose` and `kernel-perf` may not start by themselves. Name them, or
turn descriptions on in `~/.codex/config.toml`:

```toml
[features]
omit_skill_descriptions = false
```

To update every installed bundle, run `codex plugin marketplace upgrade
jgong5`.

### dsh

dsh reads skills from a directory, so clone this repository and link the
skills you want. Link both `agent-team` and `gh-prose` for the `agent-team`
bundle, and `auto-grilling` too: `agent-team` reads its files.

```bash
git clone https://github.com/jgong5/skills.git ~/jgong5-skills
mkdir -p ~/.dsh/skills
ln -s ~/jgong5-skills/skills/{agent-team,gh-prose,auto-grilling,kernel-perf} ~/.dsh/skills/
```

Type `/<skill>`, such as `/auto-grilling <plan>`. `git pull` in the clone
updates every linked skill. Codex also reads `~/.agents/skills`, so linking
there instead would show it each skill twice.

### agent-team outside Claude Code

| | How a waiting `run` keeps going | It stops when |
| --- | --- | --- |
| Claude Code | a scheduled check in the session | you close the session |
| Codex | one long turn that sleeps between passes | you interrupt the turn or close the session |
| dsh, web app | a scheduled task that messages the session, while the dsh host runs | you delete the task, or the run finishes |
| dsh, headless | it does not: it works until nothing is left to do now, then says to run it again | that report |

A `run` pushes, commits and creates worktrees beside your repository, which the
sandboxes of Codex and dsh refuse by default. It checks this before it claims
anything and names the setting to change;
[`harness.md`](skills/agent-team/harness.md) lists them. Codex allows 4 agents
at once by default, the run itself included; raise `max_threads` under
`[agents]` in `~/.codex/config.toml` to use a `max_tasks` above 1 fully.

Runs in different harnesses can work on one project at the same time, as long
as their scopes do not overlap.

## amd-gpu

### kernel-perf

Optimises an AMD CDNA compute kernel by **ablation**: delete one path from the
kernel, time what is left, and read the delta. Each deletion yields a *floor*
-- the time with that path free -- which bounds what optimising it can ever
win, so a floor above the target retires an idea before it is built.

The discipline the skill exists to enforce is about *claiming* a ceiling. A
floor measured with an axis **pinned** -- one value shared by every
configuration measured -- is not a ceiling. In the work this came from, three
"this is structural" conclusions were each overturned by moving one pinned
axis, and the skill makes naming those axes a completion criterion.

It also carries what is expensive to rediscover: an executable LDS
bank-conflict model (`bank_model.py`, pinned by tests against profiler-measured
conflict rates on a real gfx942 GEMM), a roofline probe (`probe_roofline.py`)
that measures compute peak at the clock the part actually sustains rather than
its boost figure and finds the last-level cache that `rocminfo` does not
report, the occupancy and intensity arithmetic to run before writing a tile,
and a table of failure signatures -- spills that
read as architectural limits, tuning constants that are global when they should
be per-config, measurements corrupted by another job on the GPU.

Architectures: CDNA (gfx90a, gfx942, gfx950). The method is
architecture-independent; the constants in `skills/kernel-perf/modelling.md`
are gfx942's. No install requirements beyond a working build and a GPU;
`probe_roofline.py` additionally uses torch, triton and amdsmi, all of which
come with a ROCm PyTorch install.

### Install

```
/plugin marketplace add jgong5/skills
/plugin install amd-gpu@jgong5
```

Or from your shell:

```bash
claude plugin marketplace add jgong5/skills
claude plugin install amd-gpu@jgong5
```

## agent-team

A standing workflow for autonomous multi-agent development on any GitHub
repository. You write (or approve) the briefs; developer agents build each
task in its own worktree and PR; reviewer agents review every head until
APPROVE; the orchestrating agent lands approved PRs squashed onto your
integration branch. A person is asked only when an agent escalates,
through an `agent-team/need-human` label that stops all automation on that
item until the item's ruler removes it, by hand or by ruling with
`/agent-team verdict`; `/agent-team advise` analyses a held item first and
drafts that ruling. In auto mode (`/agent-team auto`, below) agents also
design, plan, rule on how to build and check acceptance.

| Skill | Invocation | What it does |
| --- | --- | --- |
| `agent-team` | `/agent-team auto <prompt\|#N\|path>`, `/agent-team plan`, `/agent-team run [scope]`, `/agent-team status [scope]`, `/agent-team verdict [text]`, `/agent-team advise <url\|#N> [concern]`, `/agent-team triage <numbers\|description>` | `auto` takes a requirement to an accepted feature (Auto mode, below). `plan` turns a design document, a goal, or existing issues into briefed issues linked by `Depends on #N`, and publishes them after you approve. `run` drives the pool: claim, develop, review, land; by default a task whose dependencies are still in review starts on their open PRs, stacked, rather than waiting for them to land, also on a PR another session owns; while an issue in its scope is open, it checks again every `check_minutes` minutes (default 30) instead of ending. `status` reports PR turns, holds, and each held item's ruler. `verdict` posts your ruling on the held items you rule, refuses the others naming their ruler, or hands one to another ruler; it makes the issue changes it calls for, and removes `agent-team/need-human`; running sessions see it at their next check. `advise` is read-only: for one item, it answers your concern and leads with an overview you can rule from alone, then gives the evidence: it checks the request's claims against the code and the thread, searches past rulings, draws the stuck mechanism as a sequence diagram when it is one, sets the options -- in numbers, tagged measured or inferred -- against the project's principles, and drafts a `Ruling:` for `verdict` with the follow-up issues it calls for. `triage` takes issues and PRs that did not come through agent-team into the flow (Triage, below). A scope names issues, labels or PRs, so sessions can split the pool, and concurrent sessions' scopes must not overlap; with none, the whole pool is in scope. |
| `gh-prose` | automatic when writing GitHub text, or ask for it | Style rules and a lint for issues, PR bodies, comments and review records: state and ask first, each fact once, evidence folded. |

Why this shape: every rule in it came from a run that went wrong. The task
record lives only on GitHub, so any session can resume where another
stopped. A PR's state is read from its thread, never from a summary, so a
stale APPROVE cannot land. An approval names the sha it covers, and landing
checks that the tree that lands is the tree that was approved, because two
green PRs can merge red. A test counts only once someone has seen it fail,
because a test that cannot fail passes every gate. A task's lines are
counted by `line_count.py`, with moved and deleted lines at a quarter
weight, only to check its estimate, never to shape its code
([`rules.md`](skills/agent-team/rules.md), Escalations).

### Auto mode

`/agent-team auto` takes a requirement -- a prompt, an issue (`#N`) or a
document path -- and asks you only about what to build, never how:

1. **Once, before any work**: the requirement confirmation. `auto` reads
   the requirement and the code, fills each requirement-level gap with a
   recommended answer, and shows one message: the requirement document,
   with a command for every acceptance item; the environment (integration
   branch, and a new repository or fork when the requirement needs one);
   what it verified, each with its source -- the overlay draft, a baseline
   run of the gate, the local file, a principles draft; and what it could
   not find or verify, as questions. Nothing is published until you
   approve; then it opens an umbrella issue labeled `agent-team/auto` and
   a `Design:` issue under it, and starts `run` on the umbrella.
2. **When a question is about what to build**, a target is not met, or an
   action is needed outside the repository (machine access, credentials):
   the item gets `agent-team/need-human`, and you answer with `advise` and
   `verdict` as in the manual flow. Questions about how to build go to a
   ruling agent instead (`agent-team/ruling`), which posts a `Ruling
   (auto):`, or passes the item to you when the question is yours after
   all or it is unsure.
3. **At acceptance**: once every issue under the umbrella is closed, an
   acceptor that built none of it runs each acceptance command and posts
   `Needs owner ruling: accept <feature>?` on the umbrella. Accepting
   closes it; anything else files follow-ups under it.

Until then you may veto any AI ruling on the umbrella with `Ruling:
overturn #N: ...`; the run files the follow-ups. Removing `agent-team/auto`
from the umbrella returns its issues to the manual flow. A run with no
scope leaves auto umbrellas' issues to their own run.

### Triage

A run never reviews, develops or lands a PR agent-team did not open (no
claim or auto umbrella names it): it holds the PR, leaves the issue it
delivers unclaimed, and reports the PR as waiting on `/agent-team triage
#P`.
`/agent-team triage <numbers|description>` takes such issues and PRs in:
a fresh read-only verifier checks each against the code and searches for
duplicates, and you confirm one table of outcomes -- accept, merge, return
to author, reject, spike first, or leave with its author -- before anything
reaches GitHub. An accepted PR is re-developed from a brief that names it,
with `Co-authored-by:` credit, then closed. What stays open gets
`agent-team/backlog`, which now holds a PR as well as an issue.

### The project overlay

Everything project-specific lives in one file in your repository,
`.agents/agent-team.md`: the repository agents write to, the integration
branch, the full gate command, the design document agents read first,
and optional keys such as a repository agents must never touch. Its body
holds free-text project rules. The first `plan` or `run` drafts it with
you: it infers values from your remotes, docs and CI, runs the proposed gate
once on the integration branch to show it is green, and writes the file only
after you approve. A project that already has it at `.claude/agent-team.md`
keeps working, but not beside one that differs. An optional `agent-team.local.md` beside it
overrides its keys and extends its body for one checkout; add that file to
your `.gitignore`. While a `run` waits, it checks GitHub every
`check_minutes` minutes (default 30). `overlay.py --ref <rev>` reads the overlay as committed
at a branch or sha instead of from the checkout, so one checkout can run
two integration branches, or a run can use an overlay still in an unlanded
PR. The `conversation_language` key sets the language agents
use when they talk to you. The optional `gate_targeted` key is the starting
point of each PR's targeted command, a faster gate that selects the tests
the change reaches; developers run it instead of the full
gate, which still runs on every batch before landing. Setting it also turns
`gate_base_update` on, unless you set that to `false`: a PR that already passed the full gate
and is gated again only because its base moved runs its targeted command
instead, and so does a batch of such PRs; `batch.py` checks each from the
PR's thread and falls back to the full gate when it cannot narrow, and
every narrowed run is recorded on the PR. When a batch goes red, each PR is
gated alone, `gate_jobs` at a time (default: `max_tasks`). Each landing holds
a branch on the remote, `agent-team-lock/<integration branch>`, as a lock against other
runs, on this machine or another; a run refused it lands nothing that pass.
`landing_lock` names another branch, or `false` for no lock. The lock and
`gate_base_update` together turn on the short window (below). The full key
table is in [`skills/agent-team/overlay.md`](skills/agent-team/overlay.md).

### The short window

With the lock alone, the full gate runs while it is held, so every run waits
for it. With `gate_base_update` on as well, it runs outside the lock:

- **One full gate per batch.** A run merges its approved PRs onto the tip and
  gates them as one tree, in the background; `gate_jobs` then limits the full
  gates at once on one machine. The lock covers only the merge and each PR's
  targeted command, which here is the tests the PR adds or modifies.
- **The cost: the branch can be red.** A regression those tests miss lands,
  and the branch stays red until a fix does. The next full gate finds it; the
  run files an `agent-team/high-priority` issue and claims it before any
  other. Other PRs go on landing meanwhile, and a second regression inside a
  test that is already red stays hidden until that test is fixed.
- **`gate_post_land` is optional.** Set, it runs on the landed tip and finds
  such a regression sooner. All runs share its state through the commit status
  `agent-team/post-land`.
- **You can pause landing.** Open an issue labeled `agent-team/stop-landing`,
  and every run stops landing until you close it; development, reviews and
  gates go on. No run opens one.

Since 0.34.0 this is the default for a project whose `gate_targeted` is set and
does not contain `gate_task`; any other gets the lock alone, and one that sets
`gate_base_update: true` with such a `gate_targeted` is told to change it. To land as before 0.34.0, set both
`landing_lock` and `gate_base_update` to `false`, once no session runs an older
version, which reads that `false` as a branch name. The account needs the
right to create, update and delete the lock branch, and `landing_lock_hours`
(default 2) must be longer than a landing with its gates. Update every session that shares the branch: a version
before 0.34.0 takes no lock unless the overlay names one, and one before 0.30.0
still gates inside the lock and does not see a pause. The design is [`parallel-gate.md`](parallel-gate.md).

### Safety model

- **Automation is on by default.** Under `run`, agents create branches,
  worktrees, issues, PRs, comments and labels in the overlay's `repo`, and
  land approved PRs onto its integration branch **without asking you**.
  Point `repo` at a fork or a repository where that is acceptable.
- **`agent-team/need-human` is the brake.** An agent applies it the moment
  it escalates, and it stops all agent action on that issue or PR; only the
  item's ruler removes it, by hand or with `/agent-team verdict`. In auto
  mode `agent-team/ruling` stops an item the same way, and a ruling agent
  removes it. A repository named in `never_touch` is never written to.
- **Nothing is rewritten.** PR branches only gain commits -- no force-push,
  rebase or amend, unless a ruling allows one force-push -- and nothing is
  pushed to the integration branch except by landing an approved head:
  squashed, or as a merge commit when the PR is labeled
  `agent-team/land-as-merge`. The exception is `auto`'s setup commit for a
  new line or a new repository (the bootstrap commit, or the initial
  commit), which the requirement confirmation lists before it is pushed.
- **A closed PR's commits never land unruled.** A stacked PR whose parent
  closed unmerged still carries the parent's commits; it is held, and the
  run asks for your ruling.
- **`plan` publishes nothing until you approve** the task graph and its
  briefs, and `auto` nothing until you confirm the requirement.

### Upgrading from 0.13

The labels gained an `agent-team/` prefix: `need human` is now
`agent-team/need-human`, `hold landing` `agent-team/hold-landing`, and
`land as merge` `agent-team/land-as-merge`. The next `plan` or `run` in a
repository renames each old label it finds with `gh label edit`, which
keeps it on every item, and says so in its first report. Until then, and
for this version only, the scripts read both names.

### Install

```
/plugin marketplace add jgong5/skills
/plugin install agent-team@jgong5
```

Or from your shell:

```bash
claude plugin marketplace add jgong5/skills
claude plugin install agent-team@jgong5
```

### Requirements

- `gh` 2.72.0 or newer (`gh pr view --json closingIssuesReferences`),
  authenticated with write access to the overlay's `repo`
  (a fine-grained token needs Contents, Issues, Pull requests and, for
  `gate_post_land` in the short window, Commit statuses, each read and write)
- git 2.40 or newer (`merge-tree --write-tree --merge-base`)
- Python 3.10 or newer, standard library only
- Recommended: the [`ponytail`](https://github.com/DietrichGebert/ponytail)
  plugin, whose `ponytail` and `ponytail-review` skills developers and
  reviewers use when installed; and the `github/gh-stack` extension for
  linking stacked PRs. Both are optional, and the skill says once when
  it runs without them.

`agent-team` is **user-invoked only**: an autonomous team that pushes and
lands is not something to start by mentioning a PR.

## auto-grilling

Grilling without the waiting. `/auto-grilling <plan text | file path>`
walks every branch of a plan's decision tree, but answers each question
itself with its recommended answer instead of putting it to you, and runs
to completion. Each decision -- answer, reason, strongest rejected
alternative, confidence, the decisions it depends on -- is appended to a
`<topic>.grill.md` and echoed as one chat line. Answers resting on a
preference or a fact the environment cannot reveal are tagged `low` and
shown at the end.

The run stops once, at a numbered menu: write a design document, write the
code in this session, run `/agent-team plan` with the `.grill.md` as its
design document, revise a decision, or end. Revising a decision pins your
answer and re-derives only the decisions that depend on it.

Adapted from Matt Pocock's
[`grilling`](https://github.com/mattpocock/skills/tree/170ad48655825783d0193e850e31a9aac957bb95/skills/productivity/grilling)
(MIT).

### Install

```
/plugin marketplace add jgong5/skills
/plugin install auto-grilling@jgong5
```

Or from your shell:

```bash
claude plugin marketplace add jgong5/skills
claude plugin install auto-grilling@jgong5
```

### Requirements

- Nothing beyond the harness: the skill ships no script.
- The `/agent-team plan` menu item appears only when the project has a
  GitHub remote, `gh` is authenticated, and the `agent-team` bundle is
  installed.

`auto-grilling` is **user-invoked only**: a run that makes forty decisions
on your behalf is not something to start by mentioning a plan.

## Update

```
/plugin marketplace update jgong5
/plugin update <bundle>@jgong5
```

where `<bundle>` is `amd-gpu`, `agent-team`, or `auto-grilling`.
Same commands work as `claude plugin ...` from the shell. Updates apply on
restart.

Qualify the plugin with `@jgong5` on update. The bare name resolves for
`install` and `details`, but `update` reports `Plugin "<bundle>" not found`
without it.

`pr-review-kit` and `code-study` are no longer in this marketplace. Once it is
updated, an installed copy fails to load; remove it with
`/plugin uninstall <bundle>@jgong5`. `amd-gpu` 0.2.0 no longer includes
`asm-tutorial`.

## Uninstall

```
/plugin uninstall <bundle>@jgong5
/plugin marketplace remove jgong5
```

`marketplace remove` drops all bundles at once, since one marketplace entry
covers this whole repo -- only run it once you want none of them installed.

## Layout

```
.claude-plugin/
  marketplace.json      # the only manifest: defines every bundle in this repo
skills/
  kernel-perf/           # SKILL.md + ablation.md, modelling.md,
                         # bank_model.py, probe_roofline.py
  agent-team/            # SKILL.md + rules.md, harness.md, overlay.md, plan.md,
                         # develop.md, review.md, land.md, verdict.md,
                         # advise.md, triage.md, verify.md, auto.md,
                         # design.md, design-review.md, spike.md, ruling.md,
                         # accept.md, principles.md, overlay.py,
                         # pr_state.py, land.py, batch.py, post_land.py,
                         # ruler.py, line_count.py, agents/openai.yaml
  gh-prose/              # SKILL.md + lint_gh_prose.py
  auto-grilling/         # SKILL.md + agents/openai.yaml
tests/
  kernel_perf/           # pytest suite for the bank model and the probe
  agent_team/            # pytest suite for agent-team's scripts
  gh_prose/              # pytest suite for the lint, over real samples
  test_skill_frontmatter.py  # every harness reads the same frontmatter
```

Skills live flat under `skills/`; nothing on disk records which bundle a skill
belongs to. Grouping is done entirely by the `skills` array of a `plugins[]`
entry in `marketplace.json`, so a skill can be re-bundled by editing the
manifest -- never by moving files, which would break the relative links between
a `SKILL.md` and its companion files.

There is deliberately no `plugin.json`. A marketplace entry with
`"source": "./"` and its own `skills` list is a complete plugin definition, and
it carries `version` too -- without one, Claude Code falls back to reporting the
commit SHA as the installed version.

## Adding to this repo

**A new skill in an existing bundle:** create `skills/<name>/SKILL.md`, then add
`"./skills/<name>"` to that bundle's `skills` array.

**A new bundle:** append another entry to `plugins[]`. It shares `"source": "./"`
with the others and simply names a different subset of `skills/`. A bundle
holding a single skill is perfectly normal. Bundles are the unit of
installation, so split by what someone would want *without* the rest -- every
installed skill's description occupies context in every session, whether or not
it fires.

Bundle names prefix their skills (`<bundle>:<skill>`), so keep them short.

**Before pushing**, confirm the manifest matches reality:

```bash
claude plugin validate .
( CLAUDE_CONFIG_DIR=$(mktemp -d) || exit  # empty config: only this tree is installed
  export CLAUDE_CONFIG_DIR
  claude plugin marketplace add ./        # `./`, not `.`, which add rejects
  claude plugin install <bundle>@jgong5
  claude plugin details <bundle>          # version and skill count must match the manifest
  rm -rf "$CLAUDE_CONFIG_DIR" )
```

Run both. `validate` checks the schema only -- it accepts a `skills` entry
pointing at a directory that does not exist, and such a skill is then dropped
*silently* at install time, with no error and no warning. The inventory printed
by `details` is the only thing that catches a typo there. `details` reads the
*installed* marketplace, not your working tree, hence the empty scratch
`CLAUDE_CONFIG_DIR`: run bare, it reports whatever you last installed.

## License

MIT -- see [LICENSE](LICENSE).
