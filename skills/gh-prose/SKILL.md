---
name: gh-prose
description: >
  Use when writing a GitHub issue, PR body, comment, review record or handoff.
  Ponytail for prose: state and ask first, each fact once, evidence folded.
  Lint before posting.
---

# gh-prose

Keep every section your process requires (under `agent-team`, the task record
in its `rules.md`); this skill only decides how it is written. Write `none`
for an empty section.

`<skill-dir>` is the directory holding this `SKILL.md`, where
`lint_gh_prose.py` lives: `${CLAUDE_PLUGIN_ROOT}/skills/gh-prose` if that
exists, otherwise the directory this file was read from. Resolve the real path
rather than guessing.

## Rules

1. **First line: state, then the ask.** `Closes #N. Ready for review. No blocking issues.` /
   `Needs owner ruling: <question>.` / `Needs ruling from @<login>: <question>.` /
   `Ruling: (b). <why>.` / `Brief updated: <parts>. <link to the issue>` /
   `APPROVE @ <sha>.` / `REQUEST CHANGES @ <sha>: <n> blocking.` /
   `Round N pushed <sha>.`
2. **Each fact once** in the visible body. Do not restate the title, the diff,
   the issue or another comment; link it. A `<details>` record is complete and
   may expand what the body states.
3. **Results, not process.** Commit and result, not how the tree was staged or verified.
4. **Current state, not history.** Rewrite the PR body in place each round;
   the round comment carries what changed.
5. **No private vocabulary or line numbers** (inline review comments excepted):
   link it or say it plainly.
6. **No rhetoric.** Do not grade the reviewer, defend a choice, or predict how
   others will get it wrong. State the fact.
7. **Evidence in `<details>`.** Outside it, one line per result:
   `branch @ 67117f7: 5286 passed, 1 failed (the blocked pair). ruff, black clean.`
   Revert-red tables, probe dumps, crosstabs and cost breakdowns go inside.
8. **Form:** at most 3 bold, 5-item lists, no em dashes or emoji.
   In mermaid, quote every node and edge label (`A["..."]`, `-->|"..."|`,
   `-.->|"..."|`) and keep node ids ASCII: an unquoted dot, colon or bracket
   breaks the render.

Word budgets per kind are `BUDGET` in `lint_gh_prose.py`. Over budget means
something is restated, narrated or argued. Cut it; folding it is not a fix.

## Shapes

**Finding / bug issue**: symptom in one sentence and who found it; evidence
(path + symbol, or at most 5 lines of probe output); fix; file set; exit;
named result; effort; depends on.

**Ruling request**: the question; the conflict in 2-3 sentences; options
(a)-(c) with their cost, one line each; your recommendation in one clause;
branch and PR state.

**Ruling**: the decision; one sentence why; `Brief updated: <parts>.` when
the ruling changed the issue body.

**PR body**: written for a reviewer who has not read the issue; the agent's
record is folded.
```
Closes #N. Ready for review. No blocking issues.
## Why
## What changed
## Review focus
## Testing
## Follow-ups
<details><summary>Dev record</summary>...</details>
<details><summary>Evidence</summary>...</details>
```
- **Why**: the behaviour before the change, through one concrete case, in
  1-3 sentences and no code span.
- **What changed**: an optional diagram first, unfolded and at most 30 lines:
  `stateDiagram-v2` for states or transitions, `sequenceDiagram` for calls
  across components, `flowchart` for branching. Draw the after-state with the
  changes marked; draw none for a change inside one function. Then up to 5
  lines, behaviour first, then where, with one or two identifiers each.
- **Review focus**: 1-3 Dev record items to check first, or `none`.
- **Testing**: what the named result proves, in words, then one gate line.
- **Follow-ups**: what is left, each linked to its issue, or `none`.
- **Dev record**: Found, Decided, Surprised, Left undone, each present and
  `none` when empty; the reason for any edited test; under agent-team, `line_count.py` output.
- **Evidence**: revert-red, probes, test ids, commands.

One claim a sentence, at most 35 words, throughout.

**Review record**: verdict line, `Checked:`, `Accepted with reservation:`,
`Watch next:`, one line each; inline findings read `<problem>. <fix>.` and
lint as `--kind inline`. A structural finding may carry a before and an
after diagram in `<details>`, the changed parts colored.

## Before posting

```
python3 <skill-dir>/lint_gh_prose.py --kind issue|brief|pr|ruling|review|comment|inline body.md
```
Fix every hit, then `gh ... --body-file body.md`. The lint checks form only;
rules 2, 3, 4 and 6 still need a reread as the owner.
