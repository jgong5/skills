#!/usr/bin/env python3
"""Land a batch of approved PRs, gated once as one tree.

Usage: batch.py merge PR... --record FILE [--lock SHA | --full] [--ref REV]
       batch.py except --record FILE --issue N TESTS [--ref REV]
       batch.py passed --record FILE --status N [--ref REV]
       batch.py land --record FILE --message-dir DIR [--ref REV]
       batch.py unlock [SHA] [--ref REV]
       batch.py gate PR [--head SHA] [--ref REV]
       batch.py failed --record FILE [--ref REV]

Run from inside the repository. `merge` merges each approved head onto the
integration tip in the order given, as local commits it never pushes, writes
each PR's approved sha, merge base and tree to FILE, and prints the final
commit for <gate_task>. It leaves out a PR labeled agent-team/spike, which
land.py closes alone, and says so on stderr; given only spikes, it stops
(exit 3) and writes nothing. `land` lands FILE's PRs in
order through land.py, DIR/<pr>.txt as each message, patching an unlinked
child's base and pushing a base update wherever GitHub's own merge would not
give the recorded tree.
A merged PR is skipped, so a rerun resumes. Exits as land.py does.

Unless `landing_lock` is `false`, the batch window holds land.py's
landing lock. `merge` takes it first, or keeps --lock SHA while the remote's
lock is still SHA; on a failure exit it releases a lock it took, and on
success writes the lock to FILE as `lock`. `land` holds FILE's lock, or takes
a fresh one when it is gone, checks before each PR that the remote's lock is
still it (exit 6 if not), and releases it at every exit. `unlock SHA` deletes
the lock only while it is SHA (exit 6 if not); bare `unlock` deletes the
landing lock whoever holds it and prints its holder; exit 2 when the remote
refuses the delete. Exit 6, from any of
them, means another run holds the lock.

With `gate_base_update: true`, `merge` also writes FILE's `gate`, the command
the batch commit runs: each PR's targeted command, as `gate` below picks it
against the batch below that PR, the distinct ones joined by ` && ` in order,
or <gate_task> when any PR falls back, naming each such PR and why on stderr;
and each PR's `full_pass` and `targeted`. `land`, given such a FILE, first posts
on each open PR that the batch gate passed at its approved sha, and `failed`
posts that the narrowed batch gate failed (exit 2 on a FILE whose `gate` is
absent or <gate_task>). Each skips a PR whose thread already has the line.

With both set, the short window is on (land.py), and no <gate_task> runs under
the lock: when any PR falls back, `merge` writes no FILE and exits 3 with one
`#<pr>: <why>` line for each that does. It also exits 3, before it takes the
lock, while an issue labeled `agent-team/stop-landing` is open.

There `merge --full` builds the batch whose <gate_task> runs outside the lock:
it neither takes nor reads the lock, goes on while landing is paused, refuses no
PR for falling back, and writes <gate_task> as FILE's `gate`. `passed` takes that
gate's exit status N and posts `Full gate passed @ <sha> in batch <commit>.` on
each open PR of FILE, skipping one that has it, and plain `merge` then takes those
PRs; on a red gate whose FILE holds no `except` it posts nothing and exits 3.
`land` refuses such a FILE. `except` writes to FILE that TESTS, which N is the
issue for, are red on FILE's tip too: the passed line, full or narrowed, then
names them, the tip and N. Call it once per issue, before `passed` or `land`.
No lock keeps two such gates apart, so each run needs a FILE of its own: `passed`
posts whatever batch FILE holds by then.
`merge --full`, `passed` and `except` exit 2 outside the short window, and
`passed` on a FILE whose `gate` is not <gate_task>.

`gate` prints, as JSON, the gate a base update of PR runs at its head, or at
--head SHA, a local commit: {"gate", "full_pass", "why"}. With
`gate_base_update: true` it is the PR's targeted command, resting on its
latest full pass, when the thread records both and the full-passed sha and the
APPROVE's sha each merge onto the fetched tip as the same tree as the head
does; else `<gate_task>`, with why not: the full pass is judged first, so that
`why` says whether a full gate would help. In the short window a targeted
command that contains <gate_task> falls back too. Exit 4 when the head
conflicts with the tip.
"""

import argparse
import json
import re
import sys
import time
from pathlib import Path

import land
import overlay
import pr_state
from land import git, stop

POLLS, POLL = 12, 5  # GitHub retargets and rebases a linked child within seconds
ROUND = re.compile(r"Round (\d+) pushed")


def view(repo, n):
    return json.loads(pr_state.gh(["pr", "view", str(n), "-R", repo, "--json",
                                   "state,baseRefName,headRefOid,headRefName,comments"]))


def stack_of(repo, n):
    """The other PRs linked with `n` in a GitHub stack."""
    out = pr_state.gh(["api", f"repos/{repo}/stacks?pull_request={n}"], check=False)
    stacks = json.loads(out or "[]")
    return sorted({p["number"] for s in stacks if isinstance(s, dict)
                   for p in s.get("pull_requests", [])} - {n})


def merge(keys, prs, record, lock=None, full=False):
    repo, branch = keys["repo"], keys["integration_branch"]
    spikes = [n for n in prs if land.SPIKE in {l["name"] for l in json.loads(pr_state.gh(
        ["pr", "view", str(n), "-R", repo, "--json", "labels"]))["labels"]}]
    note = (f"left out, labeled {land.SPIKE}: " + ", ".join(f"#{n}" for n in spikes)
            + "; close each alone with land.py")
    prs = [n for n in prs if n not in spikes]
    if not prs:
        stop(3, "nothing to merge: " + note)
    if spikes:
        print(note, file=sys.stderr)
    states = [pr_state.state(n, repo) for n in prs]
    held = [f"#{s['pr']}: turn {s['turn']}; {'; '.join(s['holds'])}" for s in states
            if s["turn"] != "land"]
    if held:
        stop(3, "hold:\n" + "\n".join(held))
    tip = commit = land.fetch_tip(keys["remote"], branch, *prs)
    bases, rows, gates, refused = {branch}, [], [], []
    on = keys.get("gate_base_update") == "true" and not full
    for s in states:
        if s["base"] not in bases:
            stop(3, f"hold: #{s['pr']} is based on {s['base']}, which nothing before it lands")
        bases.add(s["branch"])
        base = git("merge-base", commit, s["head"])[1]
        rc, out = git("merge-tree", "--write-tree", commit, s["head"])
        if rc:
            stop(4, f"#{s['pr']} conflicts with the batch below it:\n{out}")
        tree = out.splitlines()[0]
        if on:
            gates.append(gate(keys, s, commit, s["head"], tree))
            if gates[-1]["why"] and land.short_window(keys):
                refused.append(f"#{s['pr']}: {gates[-1]['why']}")
                continue  # the PRs above are judged without it, as they will land
            if gates[-1]["why"]:
                print(f"#{s['pr']} runs {keys['gate_task']}: {gates[-1]['why']}", file=sys.stderr)
        commit = git("commit-tree", tree, "-p", commit, "-p", s["head"], "-m", f"batch #{s['pr']}")[1]
        rows.append({"pr": s["pr"], "sha": s["head"], "branch": s["branch"], "base": base,
                     "tree": tree, "stack": stack_of(repo, s["pr"]),
                     **({"full_pass": gates[-1]["full_pass"], "targeted": s["targeted"]} if on else {})})
    if refused:
        stop(3, "\n".join(refused))
    rec = {"tip": tip, "commit": commit, "prs": rows, **({"lock": lock} if lock else {})}
    if on or full:
        rec["gate"] = (keys["gate_task"] if full or any(g["why"] for g in gates)
                       else " && ".join(dict.fromkeys(g["gate"] for g in gates)))
    Path(record).write_text(json.dumps(rec, indent=1))
    print(commit)


def settle(repo, branch, row, landed):
    """The PR, once GitHub has had time to retarget and rebase it after its parent landed."""
    for _ in range(POLLS):
        pr = view(repo, row["pr"])
        if pr["state"] != "OPEN" or not landed.intersection(row["stack"]) or (
                pr["baseRefName"] == branch and pr["headRefOid"] != row["sha"]):
            return pr
        time.sleep(POLL)
    return pr  # not rebased: GitHub skips some, such as a branch carrying merges


def base_update(keys, row, pr, tip):
    """Push the approved head merged with `tip` as the recorded tree, with its round comment."""
    out = git("merge-tree", "--write-tree", tip, row["sha"])[1]
    resolved = git("diff", "--name-only", out.splitlines()[0], row["tree"])[1].split()
    head = git("commit-tree", row["tree"], "-p", row["sha"], "-p", tip, "-m",
               f"Merge {keys['integration_branch']} into {pr['headRefName']}")[1]
    rc, out = git("push", "-q", keys["remote"], f"{head}:refs/heads/{pr['headRefName']}")
    if rc:
        stop(5, f"#{row['pr']}: the base-update push was refused: {out}")
    k = 1 + max((int(m) for c in pr["comments"] for m in ROUND.findall(c["body"])), default=0)
    pr_state.gh(["pr", "comment", str(row["pr"]), "-R", keys["repo"], "--body",
                 f"Round {k} pushed {head[:9]}. Base update only: the tip {tip[:9]} is merged in, "
                 f"and the head's tree is the batch-gated tree `{row['tree'][:9]}`. Resolved files: "
                 + (", ".join(f"`{f}`" for f in resolved) or "none") + "."])


def post_gate(keys, rec, passed=True):
    """Post the batch gate's run on each open PR of `rec`, skipping one whose thread has it."""
    red = "".join(f", except `{' '.join(tests)}`, red on the tip {rec['tip'][:9]} too: #{n}"
                  for n, tests in rec.get("except", {}).items()) if passed else ""
    for row in rec["prs"]:
        at = f"@ {row['sha'][:9]} in batch {rec['commit'][:9]}"
        line = (f"Full gate passed {at}{red}." if rec["gate"] == keys["gate_task"] else
                f"Narrowed gate {'passed' if passed else 'failed'} {at}: "
                f"full pass @ {row['full_pass']}, ran `{rec['gate']}`{red}.")
        pr = view(keys["repo"], row["pr"])
        if pr["state"] == "OPEN" and not any(line in c["body"] for c in pr["comments"]):
            pr_state.gh(["pr", "comment", str(row["pr"]), "-R", keys["repo"], "--body", line])


def land_all(keys, record, message_dir, ref=None):
    repo, branch = keys["repo"], keys["integration_branch"]
    rec = json.loads(Path(record).read_text())
    if land.short_window(keys) and rec.get("gate") == keys["gate_task"]:
        stop(2, f"{record} is a full gate's batch: post its pass with `passed`, then `merge` again")
    lock, _ = land.lock_take(keys, [r["pr"] for r in rec["prs"]], rec.get("lock"))
    try:
        message = lambda n: Path(message_dir) / f"{n}.txt"
        missing = [str(message(r["pr"])) for r in rec["prs"] if not message(r["pr"]).is_file()]
        if missing:
            stop(2, "no message file: " + ", ".join(missing))
        if "gate" in rec:
            post_gate(keys, rec)
        below, landed = git("rev-parse", rec["tip"] + "^{tree}")[1], set()
        for row in rec["prs"]:
            pr = settle(repo, branch, row, landed)
            if pr["state"] == "MERGED":
                below = row["tree"]
                landed.add(row["pr"])
                continue
            if lock:
                now = land.lock_read(keys)
                if not now or now[0] != lock:
                    stop(6, f"lost the landing lock {lock[:12]} before #{row['pr']}: "
                            + (land.held(keys, now) if now else "it is gone"))
            tip = land.fetch_tip(keys["remote"], branch, row["pr"])
            if git("rev-parse", tip + "^{tree}")[1] != below:
                stop(4, f"{branch} @ {tip[:12]} is not the batch's tree below #{row['pr']}: "
                        "something outside the batch landed")
            if pr["baseRefName"] != branch and pr["baseRefName"] in {
                    r["branch"] for r in rec["prs"] if r["pr"] in landed}:
                pr_state.gh(["api", "-X", "PATCH", f"repos/{repo}/pulls/{row['pr']}", "-f",
                             f"base={branch}"])
            if pr["headRefOid"] == row["sha"] and land.tree_check(tip, row["sha"], expect=row["tree"]):
                base_update(keys, row, pr, tip)
            try:
                land.main([str(row["pr"]), "--message-file", str(message(row["pr"])),
                           "--expect-tree", row["tree"], "--merge-base", row["base"],
                           *(["--ref", ref] if ref else []), *(["--lock", lock] if lock else [])])
            except SystemExit as e:
                if e.code:
                    raise
            below = row["tree"]
            landed.add(row["pr"])
    finally:
        if lock:
            land.lock_release(keys, lock)


def gate(keys, s, tip, head, tree):
    """The gate a base update at `head` runs: the targeted command, or <gate_task> and why.

    `tree` is `head` merged onto `tip`; `s` is pr_state.state's reading of the PR."""
    full, why = s["full_pass"], None
    if keys.get("gate_base_update") != "true":
        why = "gate_base_update is off"
    elif not full:
        why = "no full pass"
    elif off := land.tree_check(tip, full, expect=tree):
        why = (f"full pass {full} conflicts with the tip" if off.startswith("conflicts")
               else f"own change at {head[:12]} differs from full pass {full}")
    elif not (s["targeted"] and s["verdict"]["sha"]):
        why = "no targeted command an APPROVE covers"
    elif land.short_window(keys) and keys["gate_task"] in s["targeted"]:
        why = f"targeted command `{s['targeted']}` contains gate_task `{keys['gate_task']}`"
    elif land.tree_check(tip, s["verdict"]["sha"], expect=tree):
        why = f"the APPROVE @ {s['verdict']['sha']} covers another change"
    if why:
        return {"gate": keys["gate_task"], "full_pass": None, "why": why}
    return {"gate": s["targeted"], "full_pass": full, "why": None}


def unlock(keys, sha=None):
    """Delete the landing lock: only while it is `sha` when given, else whoever holds it."""
    if not land.locks(keys):
        stop(2, "landing_lock is false")
    lock = land.lock_read(keys)
    if not lock:
        stop(0, f"no landing lock {keys['landing_lock']} on {keys['remote']}")
    if sha and lock[0] != sha:
        stop(6, land.held(keys, lock))
    if not land.lock_release(keys, lock[0]):
        stop(2, "the landing lock was not deleted")
    print("deleted: " + land.held(keys, lock))


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("merge")
    m.add_argument("prs", type=int, nargs="+")
    m.add_argument("--record", required=True)
    how = m.add_mutually_exclusive_group()
    how.add_argument("--lock", help="the landing lock sha this run already holds")
    how.add_argument("--full", action="store_true", help="for <gate_task>, outside the lock")
    l = sub.add_parser("land")
    l.add_argument("--record", required=True)
    l.add_argument("--message-dir", required=True)
    u = sub.add_parser("unlock")
    u.add_argument("sha", nargs="?")
    g = sub.add_parser("gate")
    g.add_argument("pr", type=int)
    g.add_argument("--head", help="a local commit to gate instead of the PR's head")
    f = sub.add_parser("failed")
    f.add_argument("--record", required=True)
    d = sub.add_parser("passed")
    d.add_argument("--record", required=True)
    d.add_argument("--status", type=int, required=True, help="the gate's own exit status, as in $?")
    x = sub.add_parser("except")
    x.add_argument("--record", required=True)
    x.add_argument("--issue", type=int, required=True)
    x.add_argument("tests", nargs="+")
    for p in (m, l, u, g, f, d, x):
        p.add_argument("--ref", help="read the overlay as committed at REV (overlay.py --ref)")
    a = ap.parse_args(argv)
    keys, _, problems = overlay.load(ref=a.ref)
    if problems:
        stop(2, "\n".join(problems))
    full = a.cmd == "merge" and a.full
    if (full or a.cmd in ("passed", "except")) and not land.short_window(keys):
        stop(2, "the short window is off: it needs a landing_lock and gate_base_update: true")
    if full:
        merge(keys, a.prs, a.record, full=True)
    elif a.cmd == "merge":
        land.stop_if_paused(keys)
        lock, took = land.lock_take(keys, a.prs, a.lock)
        try:
            merge(keys, a.prs, a.record, lock)
        except BaseException:
            if took:
                land.lock_release(keys, lock)
            raise
    elif a.cmd == "gate":
        s = pr_state.state(a.pr, keys["repo"])
        tip = land.fetch_tip(keys["remote"], keys["integration_branch"], a.pr)
        want = a.head or s["head"]
        rc, head = git("rev-parse", "--verify", f"{want}^{{commit}}")
        if rc:
            stop(2, f"no local commit {want}: {head}")
        rc, out = git("merge-tree", "--write-tree", tip, head)
        if rc:
            stop(4, f"{head[:12]} conflicts with the tip {tip[:12]}:\n{out}")
        print(json.dumps(gate(keys, s, tip, head, out.splitlines()[0]), indent=1))
    elif a.cmd == "failed":
        rec = json.loads(Path(a.record).read_text())
        if rec.get("gate", keys["gate_task"]) == keys["gate_task"]:
            stop(2, f"{a.record} records no narrowed gate")
        post_gate(keys, rec, passed=False)
    elif a.cmd == "passed":
        rec = json.loads(Path(a.record).read_text())
        if rec.get("gate") != keys["gate_task"]:
            stop(2, f"{a.record} records no full gate")
        if a.status and not rec.get("except"):
            stop(3, f"the gate exited {a.status} and {a.record} holds no `except`: no pass posted")
        post_gate(keys, rec)
    elif a.cmd == "except":
        rec = json.loads(Path(a.record).read_text())
        tests = rec.setdefault("except", {}).setdefault(str(a.issue), [])
        tests += [t for t in a.tests if t not in tests]
        Path(a.record).write_text(json.dumps(rec, indent=1))
    elif a.cmd == "land":
        land_all(keys, a.record, a.message_dir, a.ref)
    else:
        unlock(keys, a.sha)


if __name__ == "__main__":
    main()
