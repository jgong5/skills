# jgong5's Claude Code skills

Independent plugin bundles, installed separately. See each bundle's own
section for what it does and how to install it.

| Bundle | Skills | What it's for |
| --- | --- | --- |
| [`pr-review-kit`](#pr-review-kit) | `pr-explain`, `pr-review-draft`, `pr-review-dossier` | Context-first pull-request review |
| [`amd-gpu`](#amd-gpu) | `kernel-perf`, `asm-tutorial` | Find a CDNA kernel's bottleneck by ablation; turn its assembly into a verified PDF tutorial |
| [`code-study`](#code-study) | `implementation-study`, `architecture-study`, `tutorial-deck` | Turn code you did not write into a diagram-first, evidence-grounded, verified PDF study -- one algorithm, or a whole system's architecture -- or a verified PPTX tutorial on one topic |
| [`agent-team`](#agent-team) | `agent-team`, `gh-prose` | Run developer and reviewer agents over a GitHub issue pool, from brief to squash landing, with each item's ruler ruling only on its escalations; or, in auto mode, take a requirement to an accepted feature |
| [`auto-grilling`](#auto-grilling) | `auto-grilling` | Grill a plan to completion without stopping: each question answered with its recommended answer and logged, then one final action menu |

## pr-review-kit

Claude Code skills for reviewing pull requests **context-first**: understand the
change's blast radius before reading a line of it, keep the review private until
you have judged every comment, and publish only on an explicit say-so.

The skills are complementary, and each works alone.

| Skill | Invocation | What it does |
| --- | --- | --- |
| `pr-explain` | automatic, or ask to "explain this PR" | Turns a PR into a reviewer briefing: why it exists, what it touches beyond the diff, and two plain-ASCII diagrams (architecture and data/control flow) that render in any terminal. Read-only. |
| `pr-review-draft` | `/pr-review-draft` | Runs your installed `pr-review` skill, then submits its findings as a GitHub **pending** review that stays private until you click Submit. Publishes only when you explicitly ask. |
| `pr-review-dossier` | `/pr-review-dossier` | Builds a printable PDF case file for the drafted comments: each one with the code it points at, the precedent behind it, the failure scenario, and a Confirmed/Speculative/Refuted verdict, plus tick-boxes for Publish / Reword / Drop and a typable reword note. Hand the marked-up PDF back and it applies your decisions. |

Why the split: a diff can be read locally, but its interactions cannot, and a
review comment that looks sharp in chat often rests on nothing once you go
looking for the precedent. `pr-explain` supplies the interactions; the dossier
forces every comment to show its evidence before it reaches the author.

### Install

In Claude Code:

```
/plugin marketplace add jgong5/skills
/plugin install pr-review-kit@jgong5
```

Or from your shell:

```bash
claude plugin marketplace add jgong5/skills
claude plugin install pr-review-kit@jgong5
```

Restart Claude Code (or start a new session) for the skills to load. Confirm
with `claude plugin list`, or by typing `/pr-review-draft` and seeing it resolve.

### Requirements

- **[`gh`](https://cli.github.com/), authenticated** (`gh auth login`) -- every
  skill in this bundle reads PRs through it, and `pr-review-draft` writes through it.
- **A `pr-review` skill**, for `pr-review-draft` only. This kit deliberately does
  not ship one. `pr-review-draft` is a wrapper that adds draft submission and
  publication safety; the review standards themselves belong to your
  project, and many repositories ship their own `pr-review` under
  `.claude/skills/pr-review/`. Without one available, `pr-review-draft` stops
  rather than substituting a generic review.
- **Chrome or Edge, and Python 3**, for `pr-review-dossier` only. The PDF route
  is deliberately zero-install: a self-contained HTML file printed by headless
  Chrome, then post-processed by `pdf_forms.py`, which is pure standard library.
  No pandoc, reportlab, weasyprint, or pypdf needed.

Nothing here is tied to a particular language or project. `pr-review-dossier`'s
`example.html` is rendered from a real PyTorch PR, included only as a layout and
density reference for the generated pages.

### Safety model

These skills are built so that nothing reaches a PR author by accident.

- `pr-explain` and `pr-review-dossier` never write to GitHub at all.
- `pr-review-draft` posts only when asked, and posts a **draft** by default.
  Approving a comment's *wording* is treated as a separate question from
  approving its *publication* -- a bare "looks good" never escalates a draft
  into a published review.
- Before any write to GitHub, the exact review body and every inline comment are
  shown for explicit approval, and every posted comment is marked as
  AI-generated. If your repository has its own AI-contribution policy
  (`AI_POLICY.md`, `CONTRIBUTING.md`), the skill reads and complies with it too.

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

### asm-tutorial

Turns an AMD CDNA GPU assembly listing (`.s`) into a verified PDF tutorial:
analyze the listing against its source, write a tutorial with a fixed spine
(what the kernel computes, tiling, register/LDS budget, occupancy, the
compiler's own resource report), render it to PDF, then verify the render --
mechanically over every page (embedded fonts, no wrapped code lines, every
cross-reference resolves) plus a sampled visual look at six representative
pages.

Architectures: the CDNA family -- gfx90a, gfx942, gfx950 -- which share a
wave64 execution model and an MFMA lineage. Only gfx942 currently has sourced
MFMA-cost and occupancy constants; gfx90a and gfx950 take the same degraded
path as any unrecognized target -- instruction commentary only, no MFMA cost
or occupancy claims -- until their own constants are sourced. Per-architecture
constants and their sources are in `skills/asm-tutorial/cdna-facts.md`.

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

### Requirements

- Python 3 (standard library, plus `websockets` for the PDF-render step)
- `pandoc`
- `google-chrome-stable` (or another Chromium-family binary)
- `poppler-utils` (`pdftotext`, `pdffonts`, `pdftoppm`, `pdfinfo`)

Unlike `pr-review-dossier` above, this skill's PDF route is not zero-install:
a tutorial this dense in 100-column assembly needs pandoc's markdown handling
and a real print stylesheet, which is worth the extra dependencies for this
one skill. That is a property of `asm-tutorial`, not a rule for this repo.

## code-study

Skills for reading code you did not write and turning what you learned into
a verified document. `implementation-study` zooms in on one algorithm and
`architecture-study` zooms out to a whole system, each as a PDF;
`tutorial-deck` teaches one topic of a repository as a slide deck. Every
skill in this bundle is user-invoked only, is language-agnostic, and enforces
the same rule: every substantive claim is cited to the code, derived from
something already cited, measured by an approved experiment, or omitted --
nothing is estimated to fill a gap.

| Skill | Invocation | What it produces |
| --- | --- | --- |
| `implementation-study` | `/implementation-study path/to/file.py:symbol` | A study of one algorithm: what it computes, where it sits, how it departs from the canonical form, and why each choice beat its alternatives. |
| `architecture-study` | `/architecture-study path/to/system` | A review of a system's design: the paradigms its structure witnesses, its contracts and seams, one traced execution, its trade-offs, where it blocks, and what a different design would buy. |
| `tutorial-deck` | `/tutorial-deck path/to/repo "topic"` | A PPTX tutorial for developers who will read and change the topic's code: failure before mechanism, one example followed throughout, every citation pinned to one commit. |

### implementation-study

Turns one algorithm implementation into a diagram-first study document and a
verified PDF: what it computes, where it sits, why each choice was made rather
than the alternatives it beat, and what would have to be true for a different
choice to win. Required inline-SVG views form the visual backbone -- implementation
structure, execution/data/state flow, and the decision landscape -- with
additional state, layout, lifecycle, concurrency, or algorithm-stage figures
when the implementation needs them. Prose interprets those visuals instead of
reading every box and arrow aloud, and each key algorithm gets pseudocode in
the domain's own vocabulary -- a top level at one altitude, with complex
steps refined into their own named blocks rather than piled into one.

```
/implementation-study path/to/file.py:symbol
```

The argument is one entry point -- `path/to/file:symbol`, or `path/to/file`
when the file is the unit. Anything vaguer (a bare symbol name, a directory,
"the queue implementation") is not a resolved entry point, and the skill asks
rather than guessing.

Its phases run in order, each reading only its own reference doc:

| Phase | What it does |
| --- | --- |
| Analyze | Resolves the boundary, the contract, and the caller map; opens the comprehension ledger; records the integrity baseline the last phase checks against. |
| Investigate | Turns the ledger into a decision inventory -- the implementation's choices, their realistic alternatives, and the trade-off between them. Proposes an experiment only when a trade-off cannot be settled by reasoning. |
| Write | Turns the ledger and the inventories into a diagram-first study: a fixed section spine, the required inline-SVG views, supplemental visuals where relationships beat enumeration, refined pseudocode for each key algorithm, a middle shaped by the code, decision blocks, and back matter. Discovers nothing new. |
| Render | Turns the markdown and vector figures into a PDF through pandoc and headless Chrome, classifying crowded diagrams and overlong code before touching the stylesheet. |
| Verify | The gate: mechanical PDF and SVG-survival checks, a mechanical evidence check, rasterized inspection of every figure page, and a manual read-through, with every finding routed back to the phase that caused it. |

Outputs land next to the code, in the nearest ancestor `docs/` directory found
without crossing the repository boundary -- an ancestor `docs/` outside the
repository is never a candidate, no matter how close it sits -- or, with the
user's explicit approval, the entry point's own directory if no `docs/`
exists inside the repository, provided that directory is
not the repository root itself -- an entry point at the root with no `docs/`
above it makes the skill stop and ask for an output subdirectory rather than
write to the root): the study document
`<stem>_study.md`, the comprehension ledger `<stem>_study.notes.md`, any
approved experiment scripts and their captured output under
`<stem>_study_experiments/`, and the rendered `<stem>_study.pdf`. The notes
file is the authoritative, machine-checked ledger; before rendering, the skill
projects it into a generated terminal Evidence ledger in the study, so every
`[C1]`-style mark is defined inside the PDF and the PDF can be read on its
own. Those marks are hyperlinks in both directions -- click one to jump to its
evidence, click the entry's back-reference to return to the sentence.
Every one of those paths must be new -- the skill creates files and never
overwrites one.

The rule the whole pipeline exists to enforce: every substantive claim is
**cited** to a specific line of the code under study, **derived** from
something already cited, **measured** by an approved experiment, or
**omitted**. Nothing is estimated to fill a gap. That shows up in the
document as ledger IDs behind the prose, as decision blocks that must state
the alternatives and the trade-off rather than only the choice, and as an
Improvements chapter whose every entry is falsifiable -- a reader can go
check the stated condition and find it false.

### architecture-study

Turns a directory into an architecture review a peer would recognise: the
paradigm each layer's structure actually witnesses and the forcing function
that produced it, the contract at every seam and whether that seam could be
cut, one execution traced from entry to exit with its state mutations and
allocations, the trade-offs priced with the condition that makes each cost
bite, the blocking and coupling mechanisms, one or two alternative paradigms
with the condition under which each wins, and two to four questions the
report cannot answer and you can.

```
/architecture-study path/to/system
```

The argument is a directory -- the working directory when omitted. A single
file is not an architecture, and the skill says so and points at
`/implementation-study` instead.

Fixed sections answer the same questions every time, checked verbatim, so a
reader who has read one report can navigate any other. Required inline-SVG
views form the backbone -- system decomposition, contract map,
execution lifecycle, and trade-off landscape -- with blocking-path,
alternative-paradigm, state, layout, memory-lifetime, and concurrency figures
where they beat a paragraph. Every abbreviation is spelled out and footnoted
at its first use, once, and the checker enforces that too.

Its phases run in order, each reading only its own reference doc:

| Phase | What it does |
| --- | --- |
| Survey | Records the integrity baseline, declares the boundary, and builds the component and contract inventories. The boundary is exactly the files that were opened and read -- a component named but never read is reported as a boundary edge, not described. |
| Trace | Follows one concrete execution end to end, recording state mutations, ownership transfers, allocations, seam crossings, and every point where it blocks. |
| Weigh | Turns the inventories into decisions, realistic alternatives, priced trade-offs, alternative paradigms, and the open questions the report closes on. |
| Write | Turns the inventories into the fixed-section report: the boundary block, the required views, decision blocks, footnoted abbreviations, and the generated evidence ledger. Discovers nothing new. |
| Render | Turns markdown and vector figures into a PDF through pandoc and headless Chrome, classifying crowded diagrams and overlong code before touching the stylesheet. |
| Verify | The gate: mechanical PDF and evidence checks, rasterized inspection of every sample page, and the read-through sweeps, with every finding routed back to the phase that caused it. |

Outputs land beside the code under the same rules as `implementation-study`:
`<stem>_architecture.md`, `<stem>_architecture.notes.md`, the non-git
`<stem>_architecture.integrity.json`, and `<stem>_architecture.pdf`.

What keeps the report honest is the **witness rule**: every paradigm,
contract, constraint, and coupling it names carries the code structure that
instantiates it, cited to `path:line`. A pattern is not witnessed by a class
name, a docstring, or a folder called `pipeline/`. The rule bites hardest on
the constraints section, where "Python holds a Global Interpreter Lock" and
"model calls are latency-bound" are facts about the world that will write
themselves into any review that does not stop them. A mechanism with no
witness becomes one of the closing questions instead of a finding.

Unlike `implementation-study`, this skill runs nothing at all -- no
experiments, no test suite, no service. A claim that needs a benchmark before
it is credible is reported as a question, not implied to have been measured.

### tutorial-deck

Turns a repository and a topic into a slide deck for developers who are new
to the topic's theory and must read and modify its code. One commit is
pinned and printed in every footer; code is cited as `path: symbol`, never by
line, and every excerpt is verbatim.

```
/tutorial-deck path/to/repo "request scheduling"
```

Its phases run in order, each reading only its own reference doc:

| Phase | What it does |
| --- | --- |
| Survey | Pins the commit and reads the code, design docs and issues for the topic only: concepts, mechanisms, design decisions with what they rejected, real incidents, runnable cores. |
| Interview | Asks one decision per question, each with a recommended answer grounded in the survey -- the output directory first, then audience, scope, length, main line, and the rest. Facts are looked up, never asked. Ends in a plan you confirm. |
| Outline | One line per slide, self-checked against the deck's numbered hard rules (failure first, one point per slide, terms explained where they first appear, ...). The hardest concept's step-through numbers come from an approved replay of the real code. You confirm the outline. |
| Build | Writes `build.js` on the bundled `deckkit.js`, which warns at build time about wrapped titles, unreadable code, estimated overflow, missing notes, and minutes off the plan. Every warning is fixed before rendering. |
| Verify | Renders through LibreOffice and poppler, then three independent reviewers -- fact-check, visual layout, narrative as a newcomer -- none given the author's reasoning. Each finding is spot-checked before it is fixed; at most three rounds. |
| Revise | Only on your feedback: grouped, answered from the code, proposed, and edited only once you confirm. |

Everything lands in one new directory, `<stem>_deck/` by default: the
survey, plan and outline, `build.js`, the replay under `demo/`, the `.pptx`,
its PDF render and page images, and the review record under `reviews/`.

### Safety model

- **The repository under study is read-only.** Each skill writes only inside
  its own output paths above. The final phase of `implementation-study` and
  `architecture-study` checks that mechanically: a clean `git status` against
  the baseline the first phase recorded, or a file snapshot comparison when
  the repository is not a git work tree. A phase that wants to reformat or
  "just quickly fix" something in the code under study has left the skill's
  scope. The git check covers what `git status` covers -- no tracked file
  changed, and nothing untracked appeared outside the output directory --
  which does not extend to paths `.gitignore` excludes. That gap is closed by
  prevention rather than by a claim: an experiment must run with its
  language's cache and artifact writes suppressed (`PYTHONDONTWRITEBYTECODE=1`
  and the per-language equivalents), as part of the wrapper command, so those
  writes never happen.
- **Experiments run only with explicit approval**, in `implementation-study`
  and as `tutorial-deck`'s replay; `architecture-study` executes nothing.
  Each one is proposed as a single plan line naming the claim it supports,
  the script, what it measures, and its bounds; nothing is written or run
  until you approve that exact line. A declined experiment is recorded as
  declined, and the claim it would have supported is derived from what is
  already known or dropped.
- **An experiment executes code from the repository under study, and this
  skill adds no sandbox** beyond not writing outside the experiment
  directory: no container, no restricted interpreter, no network isolation.
  Approve one with the same care you would give to running someone else's
  script on your machine, because that is what it is.

### Install

```
/plugin marketplace add jgong5/skills
/plugin install code-study@jgong5
```

Or from your shell:

```bash
claude plugin marketplace add jgong5/skills
claude plugin install code-study@jgong5
```

### Requirements

- Python 3 (standard library, plus `websockets` for the PDF-render step)
- `pandoc`
- `google-chrome-stable` (or another Chromium-family binary)
- `poppler-utils` (`pdftotext`, `pdffonts`, `pdftoppm`, `pdfinfo`)

`implementation-study` and `architecture-study` share `asm-tutorial`'s
dependency set, for the same reason: a dense technical document needs
pandoc's markdown handling, a real print stylesheet, and poppler to check what
actually came out.

`tutorial-deck` needs none of those but poppler. It needs:

- Node and npm, with network access: each deck installs its own pinned
  `pptxgenjs`
- LibreOffice (`soffice`), to render the deck for the visual review
- `poppler-utils` (`pdftoppm`)

Without LibreOffice or poppler it still builds and runs the fact-check and
narrative reviews, and says the visual review was skipped. Without Node it
stops.

Every skill in this bundle is **user-invoked only** -- none fires on its own,
because a study is a deliberate, expensive act, not something to start by
mentioning a file. All are language-agnostic: nothing in any pipeline assumes
Python. `implementation-study` and `architecture-study` stop rather than
studying generated, vendored, or minified code (`vendor/`, `third_party/`,
`node_modules/`, `*.min.*`, or a "do not edit" header) -- code nobody
hand-wrote has no design decisions to recover.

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
| `agent-team` | `/agent-team auto <prompt\|#N\|path>`, `/agent-team plan`, `/agent-team run [scope]`, `/agent-team status [scope]`, `/agent-team verdict [text]`, `/agent-team advise <url\|#N> [concern]`, `/agent-team triage <numbers\|description>` | `auto` takes a requirement to an accepted feature (Auto mode, below). `plan` turns a design document, a goal, or existing issues into briefed issues linked by `Depends on #N`, and publishes them after you approve. `run` drives the pool: claim, develop, review, land; by default a task whose dependencies are still in review starts on their open PRs, stacked, rather than waiting for them to land, also on a PR another session owns; while an issue in its scope is open, it checks again every 15 minutes instead of ending. `status` reports PR turns, holds, and each held item's ruler. `verdict` posts your ruling on the held items you rule, refuses the others naming their ruler, or hands one to another ruler; it makes the issue changes it calls for, and removes `agent-team/need-human`; running sessions see it at their next check. `advise` is read-only: for one item, it answers your concern and leads with an overview you can rule from alone, then gives the evidence: it checks the request's claims against the code and the thread, searches past rulings, draws the stuck mechanism as a sequence diagram when it is one, sets the options -- in numbers, tagged measured or inferred -- against the project's principles, and drafts a `Ruling:` for `verdict` with the follow-up issues it calls for. `triage` takes issues and PRs that did not come through agent-team into the flow (Triage, below). A scope names issues, labels or PRs, so sessions can split the pool, and concurrent sessions' scopes must not overlap; with none, the whole pool is in scope. |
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
`.claude/agent-team.md`: the repository agents write to, the integration
branch, the full gate command, the design document agents read first,
and optional keys such as a repository agents must never touch. Its body
holds free-text project rules. The first `plan` or `run` drafts it with
you: it infers values from your remotes, docs and CI, runs the proposed gate
once on the integration branch to show it is green, and writes the file only
after you approve. An optional `.claude/agent-team.local.md` beside it
overrides its keys and extends its body for one checkout; add that file to
your `.gitignore`. `overlay.py --ref <rev>` reads the overlay as committed
at a branch or sha instead of from the checkout, so one checkout can run
two integration branches, or a run can use an overlay still in an unlanded
PR. The `conversation_language` key sets the language agents
use when they talk to you. The optional `gate_targeted` key is the starting
point of each PR's targeted command, a faster gate that selects the tests
the change reaches; developers run it instead of the full
gate, which still runs on every batch before landing. With
`gate_base_update: true` beside it, a PR that already passed the full gate
and is gated again only because its base moved runs its targeted command
instead, and so does a batch of such PRs; `batch.py` checks each from the
PR's thread and falls back to the full gate when it cannot narrow, and
every narrowed run is recorded on the PR. When a batch goes red, each PR is
gated alone, `gate_jobs` at a time (default: `max_tasks`). Runs that share
an integration branch, on one machine or several, can set `landing_lock`
to a branch name: each landing then holds that branch on the remote as a
lock, and a run refused it lands nothing that pass. Set with
`gate_base_update: true`, it turns on the short window (below). The full key
table is in [`skills/agent-team/overlay.md`](skills/agent-team/overlay.md).

### The short window

With `landing_lock` alone, the full gate runs while the lock is held, so every
run waits for it. With `gate_base_update: true` as well, it runs outside the
lock:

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

A project that already sets both keys gets this with 0.30.0. Update every
session that shares the branch: an older version still gates inside the lock
and does not see a pause. The design is [`parallel-gate.md`](parallel-gate.md).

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

- Nothing beyond Claude Code: the skill ships no script.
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

where `<bundle>` is `pr-review-kit`, `amd-gpu`, `code-study`, `agent-team`,
or `auto-grilling`.
Same commands work as `claude plugin ...` from the shell. Updates apply on
restart.

Qualify the plugin with `@jgong5` on update. The bare name resolves for
`install` and `details`, but `update` reports `Plugin "<bundle>" not found`
without it.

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
  pr-explain/            # SKILL.md + diagrams.md (ASCII diagram recipes)
  pr-review-draft/       # SKILL.md
  pr-review-dossier/     # SKILL.md + render.md, pdf_forms.py, example.html
  asm-tutorial/          # SKILL.md + analysis.md, writing.md, rendering.md,
                         # verification.md, cdna-facts.md, annotate_asm.py,
                         # make_pdf.py, check_pdf.py, tutorial.css
  implementation-study/  # SKILL.md + phase docs, experiments.md,
                         # diagrams.md, pseudocode.md, make_pdf.py,
                         # check_pdf.py, check_evidence.py, tutorial.css
  architecture-study/    # SKILL.md + phase docs, paradigms.md,
                         # diagrams.md, make_pdf.py, check_pdf.py,
                         # check_evidence.py, tutorial.css
  tutorial-deck/         # SKILL.md + phase docs, teaching.md (the hard
                         # rules), deckkit.js
  kernel-perf/           # SKILL.md + ablation.md, modelling.md,
                         # bank_model.py, probe_roofline.py
  agent-team/            # SKILL.md + rules.md, overlay.md, plan.md,
                         # develop.md, review.md, land.md, verdict.md,
                         # advise.md, triage.md, verify.md, auto.md,
                         # design.md, design-review.md, spike.md, ruling.md,
                         # accept.md, principles.md, overlay.py,
                         # pr_state.py, land.py, batch.py, post_land.py,
                         # ruler.py, line_count.py
  gh-prose/              # SKILL.md + lint_gh_prose.py
  auto-grilling/         # SKILL.md
tests/
  asm_tutorial/          # pytest suite for asm-tutorial's scripts
  kernel_perf/           # pytest suite for the bank model and the probe
  implementation_study/  # pytest suite for implementation-study's scripts
                         # and reference docs
  architecture_study/    # pytest suite for architecture-study's scripts
                         # and reference docs
  tutorial_deck/         # pytest suite for deckkit.js and the reference docs
  agent_team/            # pytest suite for agent-team's scripts
  gh_prose/              # pytest suite for the lint, over real samples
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
