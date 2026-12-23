#!/usr/bin/env python3
"""Share the gate of the landed tip between runs, as the commit status `agent-team/post-land`.

Usage: post_land.py start [--ref REV]
       post_land.py renew SHA [--ref REV]
       post_land.py finish SHA success|failure [--ref REV]
       post_land.py last-green [--ref REV]

Run from inside the repository, in the short window (land.py: `landing_lock`
set and `gate_base_update: true`). `start` claims the gate of the integration
branch's fetched tip: it posts `pending` there and prints the tip's sha, unless
the tip has a result (exit 3) or a recent commit's `pending` is younger than
`landing_lock_hours`, a gate another run has under way (exit 6). An older
`pending` is a dead run's, and is taken over. While the overlay sets no
`gate_post_land` there is no such gate: `start` exits 3 at once. `renew` posts
`pending` on SHA afresh, so a long run is not taken for a dead one. `finish`
posts the gate's result on SHA. `last-green` prints the newest recent commit
whose gate succeeded (exit 3 when there is none). SHA is the full sha `start`
printed.

Recent commits are the tip's last 100 along first parents: a landed merge's
second parent never was the tip.

Two runs that start at once both gate the tip, which wastes one gate and breaks
nothing.

Exit 0 done, 2 overlay problem or the short window is off, 3 nothing to gate or
no green commit, 4 fetch failed, 6 another run's gate is under way.
"""

import argparse
import json
from datetime import datetime, timedelta, timezone

import land
import overlay
import pr_state
from land import git, stop

CONTEXT = "agent-team/post-land"
RECENT = 100  # first-parent commits read back from the tip


def recent(keys):
    """The gate's (sha, state, date) on each recent commit, the tip first; None, None without one."""
    rc, out = git("fetch", "-q", "--refmap=", keys["remote"],
                  f"+refs/heads/{keys['integration_branch']}:{land.TIP}")
    if rc:
        stop(4, f"fetch failed: {out}")
    # GitHub's own `history` also follows second parents, so each commit is asked for by sha.
    shas = git("rev-list", "--first-parent", f"-{RECENT}", land.TIP)[1].split()
    owner, name = keys["repo"].split("/")
    query = (f'query {{ repository(owner: "{owner}", name: "{name}") {{ '
             + " ".join(f'c{i}: object(oid: "{sha}") {{ ...gate }}' for i, sha in enumerate(shas))
             + f' }} }} fragment gate on Commit {{ status {{ context(name: "{CONTEXT}") '
             '{ state createdAt } } }')
    found = json.loads(pr_state.gh(["api", "graphql", "-f", f"query={query}"]))["data"]["repository"]
    rows = []
    for i, sha in enumerate(shas):
        gate = (found[f"c{i}"]["status"] or {}).get("context")
        rows.append((sha, gate["state"], datetime.strptime(gate["createdAt"], "%Y-%m-%dT%H:%M:%S%z"))
                    if gate else (sha, None, None))
    return rows


def post(keys, sha, state):
    pr_state.gh(["api", "-X", "POST", f"repos/{keys['repo']}/statuses/{sha}",
                 "-f", f"state={state}", "-f", f"context={CONTEXT}"])


def start(keys):
    if "gate_post_land" not in keys:
        stop(3, "gate_post_land is not set: there is no post-land gate to start")
    rows = recent(keys)
    tip, state, _ = rows[0]
    if state in ("SUCCESS", "FAILURE"):
        stop(3, f"the tip {tip[:12]} already has a post-land result: {state.lower()}")
    live = datetime.now(timezone.utc) - timedelta(hours=int(keys["landing_lock_hours"]))
    for sha, state, date in rows:
        if state == "PENDING" and date > live:
            stop(6, f"a post-land gate is under way at {sha[:12]}, "
                    f"pending since {date:%Y-%m-%d %H:%M:%S} UTC")
    post(keys, tip, "pending")
    print(tip)


def last_green(keys):
    green = next((sha for sha, state, _ in recent(keys) if state == "SUCCESS"), None)
    if not green:
        stop(3, f"no green post-land gate in the last {RECENT} commits")
    print(green)


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("start")
    r = sub.add_parser("renew")
    r.add_argument("sha")
    f = sub.add_parser("finish")
    f.add_argument("sha")
    f.add_argument("result", choices=["success", "failure"])
    g = sub.add_parser("last-green")
    for p in (s, r, f, g):
        p.add_argument("--ref", help="read the overlay as committed at REV (overlay.py --ref)")
    a = ap.parse_args(argv)
    keys, _, problems = overlay.load(ref=a.ref)
    if problems:
        stop(2, "\n".join(problems))
    if not land.short_window(keys):
        stop(2, "the short window is off: it needs landing_lock and gate_base_update: true")
    if a.cmd == "start":
        start(keys)
    elif a.cmd == "renew":
        post(keys, a.sha, "pending")
    elif a.cmd == "finish":
        post(keys, a.sha, a.result)
    else:
        last_green(keys)


if __name__ == "__main__":
    main()
