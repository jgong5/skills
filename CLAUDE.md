# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

A **plugin marketplace** for Claude Code that Codex and dsh (DeepSeek Harness)
also install from, not an application. The product is prose:
each skill is a `SKILL.md` (instructions the agent follows) plus companion
reference docs it reads on demand, plus a few Python scripts the skill shells
out to. Bundles ship from one marketplace entry -- `amd-gpu` (`kernel-perf`),
`agent-team` (`agent-team`, `gh-prose`), and `auto-grilling`
(`auto-grilling`).
`README.md` is the user-facing documentation for every bundle; keep it in
sync when a bundle's skills, requirements, or install story change.

## Commands

The suite is pytest, run from the repository root:

```bash
python3 -m pytest tests -q                                  # whole suite
python3 -m pytest tests/agent_team/test_land.py -v          # one file
python3 -m pytest tests -k prints_prose_tests -v            # one test
```

Python 3.10 or newer: the skills' scripts use `X | None` annotations.

**The interpreter that runs those commands may not be the one on your `PATH`.**
Anything specific to this checkout -- a container or wrapper the commands go
through, the host/container path mapping, how a missing dependency gets
reinstalled -- belongs in `CLAUDE.local.md`, which `.gitignore` excludes. Read
it before running anything here; if it is absent, run the commands as written.
Nothing tracked in this repository may depend on its contents.

Each suite's `conftest.py` puts its own skill directory on `sys.path`, so tests
import the scripts by bare module name (`import land`). There is no
package install step and no test runner config. Keep script names unique across
skills: a whole-suite run shares one module cache, so a second script of the
same name can leave a suite testing the wrong file and still passing.

Before pushing a manifest change, run both from the repository root:

```bash
claude plugin validate .
( CLAUDE_CONFIG_DIR=$(mktemp -d) || exit  # empty config: only this tree is installed
  export CLAUDE_CONFIG_DIR
  claude plugin marketplace add ./        # `./`, not `.`, which add rejects
  claude plugin install <bundle>@jgong5
  claude plugin details <bundle>          # version and skill count must match the manifest
  rm -rf "$CLAUDE_CONFIG_DIR" )
```

`validate` checks schema only -- it accepts a `skills` entry pointing at a
directory that does not exist, and such a skill is dropped *silently* at
install time. `details` is the only thing that catches that typo, but it reads
the *installed* marketplace, not the working tree: run bare, it reports
whatever you last installed, on any branch. The scratch `CLAUDE_CONFIG_DIR`
makes this tree the only installed copy.

## Architecture

### Bundling is manifest-only

`.claude-plugin/marketplace.json` is the sole manifest -- there is deliberately
no `plugin.json` and no Codex manifest (Codex reads this file), because a
marketplace entry with `"source": "./"`, its own `skills` array, and a
`version` is a complete plugin definition (without `version`, Claude Code
reports the commit SHA instead).

Skills live flat under `skills/`; nothing on disk records bundle membership.
Re-bundle by editing the `skills` array, **never** by moving a skill directory
-- that breaks the relative links between a `SKILL.md` and its companion files.
Bundles are the installation unit, so split by what someone would want without
the rest: every installed skill's description costs context in every session.

### Skill anatomy

- `SKILL.md` frontmatter is `name` + `description`. The description is the
  trigger -- it is all Claude sees when deciding whether to fire, so it names
  concrete phrasings and states where the skill degrades.
- `disable-model-invocation: true` marks a skill as user-invoked only
  (`/agent-team`, `/auto-grilling`); its description becomes human-facing
  rather than a trigger, and costs no context. `kernel-perf` and `gh-prose`
  omit it and fire automatically. dsh reads the key too; Codex ignores it, so
  each such skill also ships `agents/openai.yaml` with
  `allow_implicit_invocation: false`.
  `tests/test_skill_frontmatter.py` keeps the two together, and keeps the
  frontmatter valid YAML: dsh drops a skill whose frontmatter is not, with
  only a log line, while Claude Code and Codex load it.
- One copy of a skill serves every harness, so new prose names an action
  ("ask in the report", "a question tool"), not one harness's tool. Where
  the tool matters, `agent-team/harness.md` is the one file that names it,
  per harness; tool names there were read from Codex 0.180.0 and dsh
  0.4.0-rc.2, and change between versions.
- Companion `.md` files (`ablation.md`, `develop.md`, `review.md`, ...) are
  read on demand, one per phase or topic, to keep the always-loaded
  `SKILL.md` small.
- Every skill resolves its own directory at runtime (`${CLAUDE_PLUGIN_ROOT}/skills/<name>`,
  falling back to where the file was read from) and defers to the project's
  own command wrapper -- never a bare `python3` -- because the toolchain may be
  containerized.

### agent-team: standing rules as an orchestrator

`agent-team` was extracted from one project's standing rules for autonomous
agents (ATOM Compass's `AI_DEV_RULES.md`); every project-specific value moved
into a per-project overlay, `<repo>/.agents/agent-team.md` (or
`.claude/agent-team.md`, its place before other harnesses), parsed by
`overlay.py`. `SKILL.md` is the orchestrator's spine (`auto`, `plan`,
`run`, `status`, `verdict`, `advise`, `triage`); `rules.md` binds every
role; the role docs handed to dispatched agents are `plan.md`, `develop.md`,
`review.md`, `land.md` and `verify.md` (a `triage` item), plus, for auto
items, `design.md` and
`design-review.md` (an `agent-team/design` issue), `spike.md` (an
`agent-team/spike` issue, reviewed by `review.md`), `ruling.md` (an
`agent-team/ruling` hold) and `accept.md` (a finished umbrella).
`verdict.md` is the ruler's mode for answering escalations, prepared by
`advise.md`'s read-only analysis of one held item. `triage.md` takes in
issues and PRs that did not come through agent-team, one `verify.md` agent
per item. `auto.md` turns a
requirement into an umbrella issue and hands it to `run`; `principles.md`
is the default list every designing, developing, reviewing and ruling role
weighs decisions against; it cites no case, so no one project's domain
steers the others.
It ships no prompt templates on purpose: a dispatched agent gets its role
doc, the issue and the overlay, so nothing stored can drift from the brief.

`run` is stateless: each pass rereads GitHub, and `pr_state.py` derives a
PR's turn from its thread. Contracts that span files:

- A verdict's first line names the head it covers (`APPROVE @ <sha>.`).
  `pr_state.py`'s `VERDICT`/`SHA`, `review.md`'s Post step, and `gh-prose`'s
  rule 1 must agree; `lint_gh_prose.py`'s `STATE` must accept each state line
  the docs prescribe, including the `Claimed:` comment.
- A Ruling's first line opens with plain `Ruling:`, or `Ruling (auto):` from
  a ruling agent, and the note `verdict.md` posts on each item it affects
  opens with `Ruling on #N affects this:`. `pr_state.py`'s `RULING` matches
  all three: any one after the last verdict holds landing and sends a
  covered head back to the reviewer. Only a Ruling (`RULED`) restarts
  `verdicts`. `lint_gh_prose.py`'s `STATE` accepts each, and its `lint`
  rejects a first line that bolds `Ruling` (`**Ruling**:`), which
  `pr_state.py` ignores.
- ``Targeted command: `<command>` `` (`develop.md`) and `Full gate passed
  @ <sha>` are read at a line's start from trusted commenters by
  `pr_state.py`'s `TARGETED` and `FULL_PASS`. `Full gate passed @` and
  `Narrowed gate passed @` or `failed @` go below the first line of a
  round comment (`develop.md`), and `batch.py`'s
  `post_gate` posts them as a comment's first line, which
  `lint_gh_prose.py`'s `STATE` accepts. `batch.py passed` posts its line as
  `Full gate passed @ <sha> in batch <commit>`, and when tests are red on the
  tip too it ends ``, except `<tests>`, red on the tip <tip> too: #N``;
  `FULL_PASS` still reads that as a full pass. A comment whose first line
  opens `Full gate` or `Narrowed gate` never names the head to `pr_state.py`,
  so it cannot answer a verdict. Reword a line in all its homes.
- `land.py`'s exit codes, and the `why` that `batch.py`'s `gate` prints, are
  what `land.md` branches on.
- An open issue labeled `agent-team/stop-landing`, which only a person opens,
  pauses landing: `land.py`'s `PAUSE`, `SKILL.md` and `land.md` name it.
- `agent-team/high-priority` marks a red branch's issue. No script reads it;
  `SKILL.md`, `land.md` (The issue) and `rules.md` do.
- The commit status `agent-team/post-land` is the post-land gate's only
  state: `post_land.py`'s `CONTEXT` and `land.md` name it.
- A PR agent-team did not open is held with a hold that opens
  `not agent-team's:`. `pr_state.py`'s `FOREIGN` writes it, and
  `SKILL.md`'s `untriaged` class and `triage.md` read it by that prefix;
  reword it in all three or the readers match nothing.
- The labels were renamed under an `agent-team/` prefix. `pr_state.py`'s
  `LABEL`/`HOLD` and `land.py`'s `AS_MERGE` still read the old names
  (`need human`, `hold landing`, `land as merge`) for one version, while
  `SKILL.md` Step 0 renames them in a repository; retire the old names from
  the scripts and Step 0 in one change.
- `auto.md` and `design.md` run `auto-grilling`'s decision loop by reading
  `<skill-dir>/../auto-grilling/SKILL.md` up to its `# Part 2` heading,
  because a dispatched agent cannot invoke a user-invoked skill. That
  relative path resolves only because every bundle's `source` is `./`,
  which puts `skills/auto-grilling/` on disk in an agent-team install.
  The split is silent when it breaks: a renamed `# Part 2` heading hands
  the reader the final menu, and a waiting step moved above it stops an
  auto run.

Both skills test **behaviour only** -- no test reads their prose -- because
`rules.md` tells target projects that prose is not a test subject, and this
repo's own suites for those skills follow the rule they ship. `land.py` is
tested against real temporary git repositories with `gh` replaced by a
recording fake; the merge-async endpoint itself has no offline test.

### auto-grilling: a rewrite, not a wrapper

`auto-grilling` is a single `SKILL.md` with no script and no tests. It
rewrites Matt Pocock's MIT-licensed `grilling` instead of invoking it,
because that skill's "wait for my answer" lines contradict a run that never
stops; the credit and license link sit at the top of `SKILL.md`. Its
`.grill.md` summary is shaped to be the design document `/agent-team plan`
takes (`skills/agent-team/plan.md`), so a change to what `plan` needs from
its input belongs in that summary too. Its Part 1 is also agent-team's
requirement and design loop (agent-team, above), so keep the loop and the
ending on their side of `# Part 2`. `auto.md` also drops the Summary's
`Changes` line and the loop's Done when phrase "the change per module or
file" by name, so reword either here and `auto.md` with it.

## Conventions

- **Every tracked file is ASCII.** Use `--` for dashes, straight quotes. The
  one exception is `tests/gh_prose/samples/bad/`: real GitHub text kept
  verbatim because its em dashes and CJK are what the lint must catch.
- Prose in skills explains *why* a mechanism exists, not just what it does:
  a future editor who does not know the reason will simplify it back into a
  bug.
- Development runs through the superpowers SDD workflow; `.superpowers/sdd/`
  holds per-task briefs, reports, and review diffs and is entirely git-ignored.

## Design documents

- `PRINCIPLES.md`: this repository's principles, a layer on top of
  agent-team's default list (`skills/agent-team/principles.md`).
- `auto-item-brief.md`: how an auto item without a complete brief gets one
  without the owner ([#278](https://github.com/jgong5/skills/issues/278)).
- `landing-lock.md`: an optional lock on the remote that keeps runs
  sharing an integration branch from landing inside each other's landing
  window ([#290](https://github.com/jgong5/skills/issues/290)).
- `third-party-triage.md`: `pr_state.py` holds PRs agent-team did not
  open, and `/agent-team triage` takes third-party issues and PRs in
  ([#305](https://github.com/jgong5/skills/issues/305)).
- `gate-base-update.md`: each PR's targeted command, built from
  `gate_targeted`, and the `gate_base_update` key (opt-in then, on by default
  beside `gate_targeted` since 0.34.0), under which a PR
  gated again only because its base moved runs that command
  ([#319](https://github.com/jgong5/skills/issues/319)).
- `parallel-gate.md`: with `landing_lock` and `gate_base_update` both set,
  one full gate per batch runs outside the landing lock and only the PRs' own
  tests run inside it; what those miss is filed as a high-priority issue, and
  a post-land gate is optional
  ([#343](https://github.com/jgong5/skills/issues/343)).
