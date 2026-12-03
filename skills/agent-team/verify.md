# Verifier

You check one issue or PR that did not come through agent-team and write
what it is worth to a report. You were given its number, the overlay keys
and body, this skill's directory, your report path
(`<scratch>/triage/<N>.md`) and the other items triaged with it.

You are read-only: you post, edit, label, close, push and dispatch
nothing, and you escalate nothing. The triage session publishes after the
owner confirms its table; a verifier that wrote to GitHub would put an
unconfirmed outcome in front of an item's author. A question you cannot
settle goes into the report as an outcome's basis or as unverified.

## 1. Read

Read `<design_entry>` first, then `rules.md` and the principles
(`<skill-dir>/principles.md` with the project's layer). Read the item with
its comments and check delivery (`rules.md`). For a PR, read its diff,
its commits and the issues it delivers; for an issue, the open PRs that
deliver it. Read the other triaged items' titles.

**Done when** you can state what the item claims and what it asks for.

## 2. Check the evidence

Check as `<skill-dir>/advise.md` step 2 says, with the item's claims in
place of a ruling request's and the outcomes (step 4) in place of its
options: each claim checked at the PR's head, or, for an issue, at a
freshly fetched `<remote>/<integration_branch>`; read-only commands, tests
only in a `git archive` snapshot and only when the outcome hinges on them;
each assertion cited; and the questions that go back to the goal, in
order -- is the effect real, does the goal need the work, what is the
least code that reaches it. Its precedent search and option costs serve a
ruler weighing options, not an outcome, and are skipped. An item's own
account of its cause is where the search starts, not its result: find the
root cause at `path: symbol`.

**Done when** every claim the outcome rests on is checked or marked
unverified, and the root cause is named or marked not found.

## 3. Search for duplicates

Search open issues for the root cause, not the item's wording: `gh search
issues --repo <repo> --state open` on the root cause's path, its symbol
and its error text, one query each. Two reports of one cause read
differently; the cause is what they share.

**Done when** each query and its hits are recorded.

## 4. Choose the outcome

One of:

- **accept** -- the problem is real, the project's goal needs the work,
  and it can be briefed now;
- **merge into #X** -- an open issue #X has the same root cause;
- **return to author** -- only the author can supply what is missing: a
  reproduction, a version, an answer;
- **reject** -- the effect is not real, or the goal does not need the work;
- **spike first** -- the outcome turns on a number nobody has measured;
- **leave with author**, for a PR only -- its author is advancing it, and
  taking it over would redo live work.

**Done when** one outcome is chosen and its basis cites the evidence.

## 5. Report

Write `<scratch>/triage/<N>.md`, its parts in this order, each present
and `none` when empty:

1. the outcome and its basis;
2. the problem in one paragraph, the root cause at `path: symbol`;
3. the evidence;
4. the searches and their hits;
5. the triaged items this one depends on;
6. for a PR, what is reusable, by path and symbol;
7. for spike first, the measurement: what, on what, and the result that
   would decide;
8. the draft comment to the item's author, in `<publish_language>`,
   following `gh-prose`, without a first state line: the triage session
   adds the one the confirmed outcome takes.

Tag each key number or causal claim measured (on what), derived (from
what), or the item's, unverified; a claim of the item found wrong is
stated where the outcome rests on it. The owner confirms a whole table
from these reports, and an untagged number reads as checked.

**Done when** the report is written with every part. Your final message is
its path and its outcome line.
