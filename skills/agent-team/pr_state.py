#!/usr/bin/env python3
"""A PR's state, read from its thread rather than from any summary.

Usage: pr_state.py PR [--repo OWNER/NAME]

Prints JSON: the last thread entry, the last verdict and the head it names,
the holds on landing, and whose turn it is (`land`, `developer`, `reviewer`,
or `held`). A comment or review is an entry only when its author's association
is OWNER, MEMBER or COLLABORATOR, since anyone can comment on a public
repository: an outsider's is never read, here or as an issue's claim. Every
commit is an entry. A verdict is a comment or review whose first line opens with
APPROVE or REQUEST CHANGES (markdown emphasis allowed) and names the head it
covers as a sha, as in `APPROVE @ 1a2b3c4.` A head the last verdict does
not cover is the reviewer's turn only once a later comment names it, as the
round comment `Round <k> pushed <sha>.` does; until then it is the developer's.
`verdicts` counts only the verdicts after the last Ruling -- an entry whose
first line opens with `Ruling:` or, for an AI ruling, `Ruling (auto):` -- so a
ruling restarts the count; the last verdict and holds still read the whole
thread. A REQUEST CHANGES that covers the head is the developer's turn until a
later comment names that head: a round that answers it without a new commit,
as a PR body rewrite can, is the reviewer's turn. A comment whose first line
opens with `Full gate` or `Narrowed gate` never counts as naming the head: a
gate that ends after the review answers nothing. Any
entry after the last verdict whose first line opens a Ruling, or with
`Ruling on #N affects this:`, holds landing and makes a covered
head the reviewer's turn, even under an APPROVE: the ruling may have changed the
brief, or left nothing to push, so a fresh verdict under it comes first.
A brief update -- an entry with a line, or a sentence, opening with
`Brief updated:` outside inline code and fenced blocks -- after the last
verdict holds landing the same way, and while it follows the last comment
naming the head, the turn is the developer's: a changed brief is answered
with code, or with a round comment naming the unchanged head, before it is
reviewed.
A PR from another branch, closed unmerged after this PR's first commit, holds
every turn when one of its commits is among this PR's own (head minus base):
a stacked child whose parent closed still carries the parent's unapproved
commits, and once its base reaches the integration branch the tree check
would land them. A Ruling in this thread after that close lifts the hold.
A PR agent-team did not open holds every turn, with a hold opening
`not agent-team's:`. It is agent-team's when it comes from this repository
and an issue it delivers has a trusted comment whose first line is
`Claimed: branch <its head branch>.`, or else when an open
`agent-team/auto` issue's body has an `Overlay: <ref> (#<this PR>)` line.
`agent-team/backlog` on the PR itself holds every turn as well; on an issue
the PR delivers it holds nothing. A draft PR holds landing only, as
`agent-team/hold-landing` does: GitHub refuses to merge a draft.
A caller may pass `equivalent(sha, head)` to let an APPROVE at another sha
cover the head; land.py does under --expect-tree.
`full_pass` is the sha of the latest line, at any line start, opening
`Full gate passed @ <sha>`, else null; a
`Narrowed gate` line is never a full pass. `targeted`, when the last verdict
is APPROVE, is the command of the latest line opening
``Targeted command: `<command>` `` in an entry before that verdict, else null.
A line with anything but whitespace after the closing backtick, or a backtick
in the command, is not read, so the one before it stays in force. Whether the
APPROVE's sha still covers the change is batch.py's check, not this one.
"""

import argparse
import json
import re
import subprocess

# Each label's name, then its old name, still read for one version. LABEL
# holds every turn: agent-team/ruling holds for a ruling agent as
# need-human does for the owner. HOLD holds landing only; development and
# review go on.
LABEL = ("agent-team/need-human", "need human", "agent-team/ruling")
HOLD = ("agent-team/hold-landing", "hold landing")
DRAFT = "PR is a draft"  # holds landing only, like HOLD
# Like LABEL, but read on the PR only: a native PR may fix a backlog issue in passing.
BACKLOG = "agent-team/backlog"
FOREIGN = "not agent-team's:"
OVERLAY = re.compile(r"(?m)^Overlay: \S+ \(#(\d+)\)")
# GitHub links closing keywords only on PRs into the default branch, so the
# body is read too, with every verb rules.md counts as delivering.
DELIVERS = re.compile(r"(?i)\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?|address(?:es|ed)?|"
                      r"implement(?:s|ed)?)\s+#(\d+)")
VERDICT = re.compile(r"(APPROVE|REQUEST CHANGES)\b")
SHA = re.compile(r"\b[0-9a-f]{7,40}\b")
RULED = re.compile(r"Ruling(?: \(auto\))?:")  # a Ruling, the owner's or an AI's
RULING = re.compile(RULED.pattern + r"|Ruling on #\d+ affects this:")
BRIEF = re.compile(r"(?m)(?:^\s*|[.!?]\s+)Brief updated:")
# A code span or fenced block: a backtick run up to the next run of the same length.
FULL_PASS = re.compile(r"(?m)^Full gate passed @ ([0-9a-f]{7,40})\b")
TARGETED = re.compile(r"(?m)^Targeted command: `([^`\n]*)`\s*$")
TRUSTED = ("OWNER", "MEMBER", "COLLABORATOR")
CODE = re.compile(r"(?s)(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)")
FIELDS = "number,state,body,headRefOid,headRefName,isCrossRepository,baseRefName,labels,comments,reviews,commits,closingIssuesReferences,isDraft"


def gh(args, check=True):
    """Run gh; return stdout. With check=False a failure still returns the body gh printed."""
    r = subprocess.run(["gh", *args], capture_output=True, text=True)
    if check and r.returncode:
        raise SystemExit(f"gh {' '.join(args)} failed: {r.stderr.strip()}")
    return r.stdout


def first_line(body):
    line = next((l for l in (body or "").splitlines() if l.strip()), "")
    return re.sub(r"^[\s#>*_]+", "", line).strip()


def trusted(entries):
    """The comments or reviews whose author GitHub lets act on the repository."""
    return [e for e in entries if e.get("authorAssociation") in TRUSTED]


def thread(pr):
    """Every trusted entry and commit in time order: (time, kind, author, first line, whole body)."""
    entries = [(c["createdAt"], "comment", c["author"]["login"], first_line(c["body"]), c["body"] or "")
               for c in trusted(pr["comments"])]
    entries += [(r["submittedAt"], "review", r["author"]["login"], first_line(r["body"]), r["body"])
                for r in trusted(pr["reviews"]) if r.get("submittedAt") and (r.get("body") or "").strip()]
    entries += [(c["committedDate"], "commit", "", c["oid"], "") for c in pr["commits"]]
    return sorted(entries)


def carrying(numbers, commits, repo=None):
    """The PRs among `numbers` that have a commit among `commits`, a set of shas.

    One query asks for 50 PRs: GitHub refuses many reads of PR commits at the same time (HTTP 429)."""
    owner, name = (repo or "{owner}/{repo}").split("/")
    found = []
    for i in range(0, len(numbers), 50):
        fields = " ".join(f"p{n}: pullRequest(number: {n}) {{ number commits(first: 100) {{ totalCount nodes "
                          "{ commit { oid } } } }" for n in numbers[i:i + 50])
        query = f"query($owner: String!, $name: String!) {{ repository(owner: $owner, name: $name) {{ {fields} }} }}"
        prs = json.loads(gh(["api", "graphql", "-F", f"owner={owner}", "-F", f"name={name}", "-f", f"query={query}"]))
        for pr in prs["data"]["repository"].values():
            shas = [c["commit"]["oid"] for c in pr["commits"]["nodes"]]
            if pr["commits"]["totalCount"] > 100:
                shas = gh(["api", "--paginate", f"repos/{owner}/{name}/pulls/{pr['number']}/commits", "--jq", ".[].sha"]).split()
            if not commits.isdisjoint(shas):
                found.append(pr["number"])
    return found


def state(number, repo=None, equivalent=None):
    r = ["-R", repo] if repo else []
    pr = json.loads(gh(["pr", "view", str(number), "--json", FIELDS, *r]))
    head = pr["headRefOid"]
    entries = thread(pr)
    verdicts = [e for e in entries if e[1] != "commit" and VERDICT.match(e[3])]
    ruled = max((i for i, e in enumerate(entries) if RULED.match(e[3])), default=-1)
    holds = []
    if pr["state"] != "OPEN":
        holds.append(f"PR is {pr['state']}")
    if pr.get("isDraft"):
        holds.append(DRAFT)
    holds += [f"{name} on the PR" for name in LABEL + HOLD + (BACKLOG,)
              if name in {l["name"] for l in pr["labels"]}]
    issues = {i["number"] for i in pr["closingIssuesReferences"]}
    issues |= {int(n) for n in DELIVERS.findall(pr.get("body") or "")}
    branch, claimed = pr["headRefName"], False
    for n in sorted(issues):
        issue = json.loads(gh(["issue", "view", str(n), "--json", "labels,comments", *r]))
        labels = {l["name"] for l in issue["labels"]}
        holds += [f"{name} on issue #{n}, which this PR delivers" for name in LABEL + HOLD if name in labels]
        claimed |= any(first_line(c["body"]) == f"Claimed: branch {branch}." for c in trusted(issue["comments"]))
    # A fork's branch name carries no owner, so only a branch in this repository can be the claimed one.
    if pr["isCrossRepository"] or not claimed:
        umbrellas = json.loads(gh(["issue", "list", "--label", "agent-team/auto", "--state", "open",
                                   "--json", "number,body", "--limit", "1000", *r]))
        if pr["number"] not in {int(n) for u in umbrellas for n in OVERLAY.findall(u["body"] or "")}:
            if not issues:
                why = "delivers no issue, and no auto umbrella's Overlay line names it"
            elif pr["isCrossRepository"]:
                why = f"branch {branch} is in another repository"
            else:
                why = f"no claim on {', '.join(f'#{n}' for n in sorted(issues))} names branch {branch}"
            holds.append(f"{FOREIGN} {why}")
    first = min((c["committedDate"] for c in pr["commits"]), default=None)
    closed = json.loads(gh(["pr", "list", "--state", "closed", "--search", f"is:unmerged closed:>{first}",
                            "--json", "number,closedAt,headRefName", "--limit", "1000", *r])) if first else []
    lifted = entries[ruled][0] if ruled >= 0 else ""
    own = {c["oid"] for c in pr["commits"]}
    asked = [a["number"] for a in closed if a["number"] != pr["number"]
             and a["headRefName"] != pr["headRefName"] and a["closedAt"] > lifted]
    orphaned = [f"contains commits of #{n}, closed unmerged" for n in carrying(asked, own, repo)]
    holds += orphaned
    verdict = None
    if verdicts:
        at, _, author, line, _ = verdicts[-1]
        sha = SHA.search(line)
        verdict = {"verdict": VERDICT.match(line).group(1), "sha": sha and sha.group(0),
                   "author": author, "at": at, "line": line}
    covers = bool(verdict and verdict["sha"] and (head.startswith(verdict["sha"]) or (
        equivalent and verdict["verdict"] == "APPROVE" and equivalent(verdict["sha"], head))))
    if not verdict:
        holds.append("no verdict yet")
    elif not verdict["sha"]:
        holds.append("the last verdict names no sha")
    elif not covers:
        need = "delta review needed" if verdict["verdict"] == "APPROVE" else "review the whole head"
        holds.append(f"the last verdict covers {verdict['sha']}, head is {head[:12]}: {need}")
    elif verdict["verdict"] != "APPROVE":
        holds.append(f"the last verdict is REQUEST CHANGES @ {verdict['sha']}")
    last_verdict = entries.index(verdicts[-1]) if verdicts else -1
    since = entries[last_verdict + 1:]
    named = [i for i, (_, kind, _, line, _) in enumerate(since)
             if kind == "comment" and not line.startswith(("Full gate", "Narrowed gate"))
             and any(head.startswith(s) for s in SHA.findall(line))]
    briefed = [i for i, e in enumerate(since) if BRIEF.search(CODE.sub("code", e[4]))]
    ruled_since = any(kind != "commit" and RULING.match(line) for _, kind, _, line, _ in since)
    if ruled_since:
        holds.append("a ruling follows the last verdict")
    if briefed:
        holds.append("a brief update follows the last verdict")
    if not covers and not named:
        holds.append(f"head {head[:12]} has no round comment")
    if pr["state"] != "OPEN" or orphaned or any(h.startswith(LABEL + (BACKLOG, FOREIGN)) for h in holds):
        turn = "held"
    elif briefed and briefed[-1] > max(named, default=-1):
        turn = "developer"
    elif covers and verdict["verdict"] == "APPROVE" and not (ruled_since or briefed):
        turn = "held" if any(h.startswith(HOLD + (DRAFT,)) for h in holds) else "land"
    elif covers:
        turn = "reviewer" if ruled_since or briefed or named else "developer"
    else:
        turn = "reviewer" if named else "developer"
    passes = [m for e in entries for m in FULL_PASS.findall(e[4])]
    commands = [m for e in entries[:last_verdict] for m in TARGETED.findall(e[4])]
    approved = verdict and verdict["verdict"] == "APPROVE"
    last = entries[-1] if entries else None
    return {
        "pr": pr["number"], "state": pr["state"], "head": head, "branch": pr.get("headRefName"),
        "base": pr["baseRefName"],
        "last_entry": last and dict(zip(("at", "kind", "author", "line"), last)),
        "verdict": verdict, "verdicts": sum(e in verdicts for e in entries[ruled + 1:]),
        "holds": holds, "turn": turn,
        "full_pass": passes[-1] if passes else None,
        "targeted": commands[-1] if approved and commands else None,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("pr", type=int)
    ap.add_argument("--repo")
    a = ap.parse_args()
    print(json.dumps(state(a.pr, a.repo), indent=1))
