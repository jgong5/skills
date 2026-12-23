#!/usr/bin/env python3
"""Land one approved PR onto the integration branch, squashed.

Usage: land.py PR --message-file FILE [--expect-tree TREE [--merge-base SHA]] [--lock SHA]
                 [--ref REV] [--revert SHA]

Run from inside the repository. In order: refuse on any hold pr_state.py
reports; refuse a PR not based on the integration branch (land the one below
it first); compute the tree that would land on the current tip and refuse
unless it is the reviewed head's tree (or --expect-tree, a batch's gated
tree at this PR's place in it); squash through merge-async with the
checked head sha, once GitHub has computed the PR's mergeability -- or, for
a PR labeled `agent-team/land-as-merge` (or its old name, `land as merge`),
merge it as a two-parent merge commit; poll until merged, and on a failure
read the PR once more, since GitHub can report failed a merge it completed. A PR
labeled `agent-team/spike` is closed unmerged instead, after the holds and
before the tree check: its result lives in its PR, not the tree. Under --expect-tree an APPROVE at
another sha covers the head when both would land as that tree, the approved
sha merged from its `git merge-base` with --merge-base, or when the head's
parents are that sha and the tip and its tree is the gated one.

With `landing_lock` set in the overlay, the landing holds that branch on the
remote as a lock, taken after the spike close and before the tree check and
released at every exit: a parentless commit whose subject names the holder,
pushed with a lease so that only one run holds it. A lock older than
`landing_lock_hours` is taken over. --lock SHA reuses a lock the caller holds
while the remote's lock is still SHA, and leaves it held.

With `gate_base_update: true` set as well, the short window is on: after the
spike close and before the lock, nothing lands while an issue labeled
`agent-team/stop-landing` is open, and a PR without --expect-tree is refused,
since only batch.py checks that its full gate passed.

--revert SHA lands a revert PR, which has no review and no claim: in place of
pr_state.py's holds, the PR must be open, its head must be SHA, the full sha of
the revert commit that was tested, and no hold label may be on it. An open
`agent-team/stop-landing` issue does not stop it. All else is as for any
landing. It needs --expect-tree and the short window.

Exit 0 merged (or a spike closed), 2 overlay problem, a lock branch that is
no landing lock, or --revert without what it needs, 3 hold, landing paused or a lone PR in the short window, 4
tree differs or conflicts, 5 merge failed, 6 the lock is held by another run.
"""

import argparse
import getpass
import json
import secrets
import socket
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

import overlay
import pr_state

TIMEOUT = 900  # seconds GitHub gets to report the merge
# keeps the branch's history, such as an upstream merge; the old name is
# still read for one version
AS_MERGE = {"agent-team/land-as-merge", "land as merge"}
SPIKE = "agent-team/spike"  # closed, never merged
PAUSE = "agent-team/stop-landing"  # an open issue with it pauses landing in the short window
TIP = "refs/agent-team/tip"  # the fetched integration tip; any other fetch overwrites FETCH_HEAD
LOCK = "refs/agent-team/lock"  # the fetched landing lock
SUBJECT = "landing lock: "


def git(*args):
    r = subprocess.run(["git", *args], capture_output=True, text=True)
    # A failure's reason is on stderr; merge-tree reports its conflicts on stdout.
    return r.returncode, (r.stdout + r.stderr if r.returncode else r.stdout).strip()


def stop(code, msg):
    print(msg)
    sys.exit(code)


def short_window(keys):
    """Whether full gates run outside the landing lock, and only a short check inside it."""
    return "landing_lock" in keys and keys.get("gate_base_update") == "true"


def stop_if_paused(keys):
    """In the short window, exits 3 while an open issue pauses landing."""
    if not short_window(keys):
        return
    paused = json.loads(pr_state.gh(["issue", "list", "-R", keys["repo"], "--label", PAUSE,
                                     "--state", "open", "--json", "number", "--limit", "1"]))
    if paused:
        stop(3, f"landing paused by #{paused[0]['number']}")


def revert_state(number, repo, sha):
    """pr_state.state's holds, base and head for a revert PR, whose tested commit `sha`
    stands in for the verdict and the claim."""
    pr = json.loads(pr_state.gh(["pr", "view", str(number), "-R", repo,
                                 "--json", "state,headRefOid,baseRefName,labels"]))
    holds = []
    if pr["state"] != "OPEN":
        holds.append(f"PR is {pr['state']}")
    if pr["headRefOid"] != sha:
        holds.append(f"head is {pr['headRefOid'][:12]}, not the revert commit {sha[:12]}")
    labels = {l["name"] for l in pr["labels"]}
    holds += [f"{name} on the PR" for name in pr_state.LABEL + pr_state.HOLD + (pr_state.BACKLOG,)
              if name in labels]
    return {"holds": holds, "base": pr["baseRefName"], "head": pr["headRefOid"]}


def fetch_tip(remote, branch, number):
    """The integration branch's tip, fetched with the PR's head; exits 4 if the fetch fails."""
    rc, out = git("fetch", "-q", "--refmap=", remote, f"+refs/heads/{branch}:{TIP}", f"refs/pull/{number}/head")
    if rc:
        stop(4, f"fetch failed: {out}")
    return git("rev-parse", TIP)[1]


def lock_read(keys):
    """The remote's landing lock as (sha, holder, date), None when there is none.

    Exits 2 when the branch is something other than a landing lock."""
    name = keys["landing_lock"]
    rc, out = git("fetch", "-q", "--refmap=", keys["remote"], f"+refs/heads/{name}:{LOCK}")
    if rc:
        if git("ls-remote", "--exit-code", keys["remote"], f"refs/heads/{name}")[0] == 2:
            return None
        stop(4, f"fetch failed: {out}")
    out = git("log", "-1", "--format=%H%x00%P%x00%ct%x00%s", LOCK)[1]
    sha, parents, date, subject = out.split("\0")
    if parents or not subject.startswith(SUBJECT):
        stop(2, f"{name} on {keys['remote']} is not a landing lock: {sha[:12]} {subject}")
    return sha, subject[len(SUBJECT):], datetime.fromtimestamp(int(date), timezone.utc)


def held(keys, lock):
    """How the refusal names a lock's holder and when it was taken."""
    sha, holder, date = lock
    age = int((datetime.now(timezone.utc) - date).total_seconds() // 60)
    return (f"landing lock {keys['landing_lock']} ({sha[:12]}) is held by {holder} "
            f"since {date:%Y-%m-%d %H:%M:%S} UTC ({age} min)")


def lock_take(keys, prs, have=None):
    """(sha, took): the landing lock this run holds, and whether it took it now.

    (None, False) when the overlay sets no lock. `have` is kept while the remote's
    lock is still it. A free lock, or one older than landing_lock_hours, is taken
    with a new commit pushed under a lease; any other lock exits 6."""
    if "landing_lock" not in keys:
        return None, False
    lock = lock_read(keys)
    if have and lock and lock[0] == have:
        return have, False
    if lock:
        if datetime.now(timezone.utc) - lock[2] < timedelta(hours=int(keys["landing_lock_hours"])):
            stop(6, held(keys, lock))
        print(f"taking over the stale {held(keys, lock)}", file=sys.stderr)
    who = f"{getpass.getuser()}@{socket.gethostname()}:{git('rev-parse', '--show-toplevel')[1]}"
    subject = f"{SUBJECT}{who} landing " + " ".join(f"#{n}" for n in prs)
    tree = git("hash-object", "-w", "-t", "tree", "/dev/null")[1]
    # The token keeps two takes in one second from building one commit, which would both hold.
    sha = git("commit-tree", tree, "-m", subject, "-m", secrets.token_hex(16))[1]
    ref = f"refs/heads/{keys['landing_lock']}"
    rc, out = git("push", "-q", f"--force-with-lease={ref}:{lock[0] if lock else ''}",
                  keys["remote"], f"{sha}:{ref}")
    if rc:
        lock = lock_read(keys)
        stop(6, held(keys, lock) if lock else f"the landing lock push was refused: {out}")
    return sha, True


def lock_release(keys, sha):
    """Delete the landing lock while it is still `sha`; whether the remote accepted it."""
    ref = f"refs/heads/{keys['landing_lock']}"
    rc, out = git("push", "-q", f"--force-with-lease={ref}:{sha}", keys["remote"], f":{ref}")
    if rc:
        print(f"landing lock {sha[:12]} not released, the remote's lock is no longer it: {out}",
              file=sys.stderr)
    return not rc


def tree_check(tip, sha, merge_base=None, expect=None):
    """None if merging `sha` onto `tip` yields exactly the expected tree, else why not.

    Without `merge_base` this is GitHub's own merge, the one that lands; with it,
    the merge is based on `git merge-base sha merge_base`, which GitHub never uses."""
    base = []
    if merge_base:
        rc, mb = git("merge-base", sha, merge_base)
        if rc:
            return f"{sha[:12]} and {merge_base[:12]} have no merge base"
        base = ["--merge-base", mb]
    rc, out = git("merge-tree", "--write-tree", *base, tip, sha)
    if rc:
        return f"conflicts with the tip {tip[:12]}:\n{out}"
    _, want = git("rev-parse", expect or f"{sha}^{{tree}}")
    tree = out.splitlines()[0]
    if tree != want:
        return (f"the tip {tip[:12]} has moved: the tree that would land ({tree[:12]}) "
                f"is not the {'gated' if expect else 'reviewed'} tree ({want[:12]})")
    return None


def pull(repo, number):
    """The PR as the REST API reports it; {} when the read fails."""
    try:
        return json.loads(pr_state.gh(["api", f"repos/{repo}/pulls/{number}"], check=False))
    except ValueError:
        return {}


def merge(repo, number, head, title, message_file, method="squash"):
    """Merge through merge-async and poll; returns the final status object."""
    deadline = time.monotonic() + TIMEOUT
    # A merge sent before GitHub has computed mergeability can fail, or fail and land anyway.
    while pull(repo, number).get("mergeable") is None:
        if time.monotonic() > deadline:
            return {"status": "failed", "error": "GitHub did not compute mergeability in time"}
        time.sleep(5)
    base = f"repos/{repo}/pulls/{number}/merge-async"
    out = pr_state.gh(["api", "-X", "PUT", base, "-f", f"merge_method={method}",
                       "-f", "merge_action=direct_merge", "-f", f"sha={head}",
                       "-f", f"commit_title={title}", "-F", f"commit_message=@{message_file}"],
                      check=False)
    try:
        res = json.loads(out)
    except ValueError:
        return {"status": "failed", "error": out or "no response"}
    deadline = time.monotonic() + TIMEOUT
    # A 409 (a merge already pending) carries the pending request's uuid too.
    uuid = (res.get("details") or {}).get("uuid")
    while res.get("status") not in ("merged", "failed", "enqueued"):
        if not uuid or time.monotonic() > deadline:
            return {**res, "status": "failed", "error": res.get("error") or "no uuid or timed out"}
        time.sleep(5)
        try:  # GitHub has accepted the merge: a failed poll is retried, never fatal
            res = json.loads(pr_state.gh(["api", f"{base}/{uuid}"], check=False))
        except ValueError:
            pass
    return res


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("pr", type=int)
    ap.add_argument("--message-file", required=True)
    ap.add_argument("--merge-base")
    ap.add_argument("--expect-tree")
    ap.add_argument("--lock", help="the landing lock sha this run already holds")
    ap.add_argument("--ref", help="read the overlay as committed at REV (overlay.py --ref)")
    ap.add_argument("--revert", metavar="SHA", help="land a revert PR whose tested commit is SHA")
    a = ap.parse_args(argv)

    keys, _, problems = overlay.load(ref=a.ref)
    if problems:
        stop(2, "\n".join(problems))
    if a.revert and not (a.expect_tree and short_window(keys)):
        stop(2, "--revert needs --expect-tree, and landing_lock and gate_base_update: true in the overlay")
    tip = lambda: fetch_tip(keys["remote"], keys["integration_branch"], a.pr)
    tree = lambda rev: git("rev-parse", f"{rev}^{{tree}}")[1]

    def same(sha, head):
        """The gated tree, not the PR's own review, licenses a batch landing."""
        at = tip()
        # A base update: the approved head merged with the tip, its tree the gated one.
        parents = git("log", "-1", "--format=%P", head)[1].split()
        if len(parents) == 2 and parents[0].startswith(sha) and parents[1] == at:
            return tree(head) == tree(a.expect_tree)
        # A linked child GitHub rebased onto its parent's squash: new head, same content.
        return not tree_check(at, sha, a.merge_base, a.expect_tree) and not tree_check(
            at, head, expect=a.expect_tree)

    if a.revert:
        s = revert_state(a.pr, keys["repo"], a.revert)
    else:
        s = pr_state.state(a.pr, keys["repo"], equivalent=a.expect_tree and same)
    if s["holds"]:
        stop(3, "hold: " + "; ".join(s["holds"]))
    if s["base"] != keys["integration_branch"]:
        stop(3, f"hold: based on {s['base']}, not {keys['integration_branch']}: land the PR below first")
    pr = json.loads(pr_state.gh(
        ["pr", "view", str(a.pr), "-R", keys["repo"], "--json", "title,labels"]))
    labels = {l["name"] for l in pr.get("labels", [])}
    if SPIKE in labels:
        pr_state.gh(["pr", "close", str(a.pr), "-R", keys["repo"]])
        stop(0, json.dumps({"status": "closed", "head": s["head"]}, indent=1))
    if not a.revert:
        stop_if_paused(keys)
    if short_window(keys) and not a.expect_tree:
        stop(3, f"hold: in the short window #{a.pr} lands only through batch.py: "
                "batch.py merge, then batch.py land")
    lock, took = lock_take(keys, [a.pr], a.lock)
    try:
        why = tree_check(tip(), s["head"], expect=a.expect_tree)
        if why:
            stop(4, why)
        title = pr["title"]
        method = "merge" if AS_MERGE & labels else "squash"
        if not title.endswith(f" (#{a.pr})"):
            title += f" (#{a.pr})"  # GitHub does not add it on this endpoint
        res = merge(keys["repo"], a.pr, s["head"], title, a.message_file, method)
        print(json.dumps(res, indent=1))
        if res.get("status") == "failed":  # GitHub can report a merge failed that it completed
            pr = pull(keys["repo"], a.pr)
            if pr.get("merged") and (pr.get("head") or {}).get("sha") == s["head"]:
                stop(0, f"GitHub reports #{a.pr} merged at {s['head'][:12]}")
        sys.exit(0 if res.get("status") == "merged" else 5)
    finally:
        if took:
            lock_release(keys, lock)


if __name__ == "__main__":
    main()
