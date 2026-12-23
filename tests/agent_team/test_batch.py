"""batch.py against real git repositories, with GitHub replaced by a small simulation."""

import json
import subprocess

import pytest

import batch
import land
import pr_state
from test_land import KEYS, busy_refs, elsewhere, lock_at

OVERLAY = """---
repo: me/proj
integration_branch: dev
remote: origin
gate_task: true
design_entry: README.md
---
"""


def git(cwd, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd,
                          check=True, capture_output=True, text=True).stdout.strip()


def commit(cwd, *files, merge=None):
    for name, text in files:
        (cwd / name).write_text(text)
        git(cwd, "add", name)
    if merge:
        git(cwd, "merge", "-q", "--no-edit", merge)
    else:
        git(cwd, "commit", "-qm", " ".join(f"{n}={t}" for n, t in files))
    return git(cwd, "rev-parse", "HEAD")


class GitHub:
    """A bare remote plus the PR behaviour batch.py meets: squash landing through
    merge-async, and, for a linked stack, retargeting and rebasing the child of a
    landed PR -- except a child carrying merges, which GitHub leaves alone. That
    happens a moment after the landing: the child's next view still shows it before."""

    def __init__(self, remote):
        self.remote, self.prs, self.linked, self.calls, self.late = remote, {}, set(), [], {}

    def head(self, n):
        return git(self.remote, "rev-parse", f"refs/heads/{self.prs[n]['branch']}")

    def __call__(self, args, check=True):
        self.calls.append(args)
        if args[:2] == ["pr", "view"] and int(args[2]) in self.late:
            late = self.late[int(args[2])]
            late[0] -= 1
            if late[0] < 0:
                self.rebase(*self.late.pop(int(args[2]))[1:])
        for n, p in self.prs.items():  # GitHub keeps refs/pull/N/head on the branch
            git(self.remote, "update-ref", f"refs/pull/{n}/head", self.head(n))
        if args[:2] == ["pr", "view"]:
            n = int(args[2])
            p, head = self.prs[n], self.head(n)
            return json.dumps({
                "number": n, "state": p["state"], "body": f"Closes #{n}", "title": f"Task {n}",
                "labels": [{"name": name} for name in p.get("labels", ())],
                "headRefOid": head, "headRefName": p["branch"], "isCrossRepository": False,
                "baseRefName": p["base"], "isDraft": p.get("draft", False),
                "reviews": [], "closingIssuesReferences": [], "comments": p["comments"],
                "commits": [{"committedDate": "2026-01-03T00:00:00Z", "oid": head}]})
        if args[:2] == ["pr", "list"]:  # no PR closed unmerged
            return "[]"
        if args[:2] == ["issue", "view"]:  # PR n delivers issue n, which claims its branch
            return json.dumps({"labels": [], "comments": [
                {"authorAssociation": "OWNER", "body": f"Claimed: branch {self.prs[int(args[2])]['branch']}."}]})
        if args[:2] == ["issue", "list"]:  # no open auto umbrella
            return "[]"
        if args[0] == "api" and "/stacks?pull_request=" in args[1]:
            n = int(args[1].rsplit("=", 1)[1])
            return json.dumps([{"pull_requests": [{"number": m} for m in sorted(self.linked)]}]
                              if n in self.linked else [])
        if args[0] == "api" and args[1].rsplit("/", 1)[-1].isdigit():  # the PR's REST view
            return json.dumps({"mergeable": True})
        if args[:3] == ["api", "-X", "PATCH"]:
            self.prs[int(args[3].rsplit("/", 1)[1])]["base"] = args[5].split("=", 1)[1]
            return "{}"
        if args[:2] == ["pr", "comment"]:
            self.prs[int(args[2])]["comments"].append(
                {"createdAt": "2026-01-04T00:00:00Z", "author": {"login": "orc"},
                 "authorAssociation": "OWNER", "body": args[-1]})
            return ""
        if args[:3] == ["api", "-X", "PUT"]:
            return json.dumps({"status": self.merge(int(args[3].split("/")[-2]), args)})
        raise AssertionError(args)

    def merge(self, n, args):
        sha, p = next(a[4:] for a in args if a.startswith("sha=")), self.prs[n]
        tip = git(self.remote, "rev-parse", "refs/heads/dev")
        if sha != self.head(n) or p["base"] != "dev":
            return "failed"
        r = subprocess.run(["git", "merge-tree", "--write-tree", tip, sha], cwd=self.remote,
                           capture_output=True, text=True)
        if r.returncode:
            return "failed"
        squash = git(self.remote, "commit-tree", r.stdout.split()[0], "-p", tip, "-m", f"#{n}")
        git(self.remote, "update-ref", "refs/heads/dev", squash)
        p["state"] = "MERGED"
        for c in self.prs.values():
            if c["state"] == "OPEN" and c["base"] == p["branch"] and c["number"] in self.linked:
                self.late[c["number"]] = [1, c, sha, squash]
        return "merged"

    def rebase(self, c, old, new):
        """Retarget the child, and replay its own commits onto `new` as GitHub's stack rebase does."""
        c["base"] = "dev"
        head = self.head(c["number"])
        if git(self.remote, "rev-list", "--merges", f"{old}..{head}"):
            return
        own = git(self.remote, "merge-base", head, old)
        tree = git(self.remote, "merge-tree", "--write-tree", "--merge-base", own, new, head)
        rebased = git(self.remote, "commit-tree", tree.split()[0], "-p", new, "-m", "rebased")
        git(self.remote, "update-ref", f"refs/heads/{c['branch']}", rebased)


@pytest.fixture
def gh(tmp_path, monkeypatch):
    remote, work = tmp_path / "remote.git", tmp_path / "work"
    git(tmp_path, "init", "-q", "--bare", "-b", "dev", str(remote))
    git(tmp_path, "clone", "-q", str(remote), str(work))
    git(work, "checkout", "-q", "-b", "dev")
    (work / ".claude").mkdir()
    (work / ".claude" / "agent-team.md").write_text(OVERLAY)
    (work / "msgs").mkdir()
    for n in range(1, 5):
        (work / "msgs" / f"{n}.txt").write_text(f"Task {n}.\n")
    monkeypatch.chdir(work)
    for k in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{k}_NAME", "t")
        monkeypatch.setenv(f"GIT_{k}_EMAIL", "t@t")
    monkeypatch.setattr(batch.time, "sleep", lambda s: None)
    monkeypatch.setattr(land.time, "sleep", lambda s: None)
    fake = GitHub(remote)
    fake.work = work
    monkeypatch.setattr(pr_state, "gh", fake)
    return fake


def open_pr(gh, n, base, head, approved=None):
    git(gh.work, "push", "-q", "-f", "origin", f"{head}:refs/heads/task-{n}")
    gh.prs[n] = {"number": n, "branch": f"task-{n}", "base": base, "state": "OPEN", "comments": [
        {"createdAt": "2026-01-02T00:00:00Z", "author": {"login": "rev"},
         "authorAssociation": "OWNER", "body": f"APPROVE @ {(approved or head)[:9]}."}]}


def stack_853(gh):
    """The jgong5/ATOM#853 batch in miniature, bottom-first: #1 a linked parent with
    two rounds; #2 its linked child, cut before the second round; #3 an unlinked
    fork off #1, cut there too; #4 #2's linked child, which merged an older tip."""
    w = gh.work
    t0 = commit(w, ("f", "a"))
    git(w, "push", "-q", "origin", "dev")
    r1 = commit(w, ("x", "1"))
    open_pr(gh, 1, "dev", commit(w, ("x", "2")))
    git(w, "checkout", "-q", "-B", "t2", r1)
    a2 = commit(w, ("y", "1"))
    open_pr(gh, 2, "task-1", a2)
    git(w, "checkout", "-q", "-B", "t3", r1)
    open_pr(gh, 3, "task-1", commit(w, ("z", "1")))
    git(w, "checkout", "-q", "-B", "tip", t0)
    t1 = commit(w, ("w", "1"))
    git(w, "checkout", "-q", "-B", "t4", a2)
    commit(w, ("v", "1"))
    open_pr(gh, 4, "task-2", commit(w, merge=t1))
    git(w, "checkout", "-q", "tip")  # the tip has moved past what #4 merged
    git(w, "push", "-q", "origin", f"{commit(w, ('w', '2'))}:dev")
    gh.linked = {1, 2, 4}


def test_the_853_shaped_batch_lands_with_no_manual_step(gh):
    stack_853(gh)
    batch.main(["merge", "1", "2", "3", "4", "--record", "rec.json"])
    rec = json.loads((gh.work / "rec.json").read_text())
    assert [r["pr"] for r in rec["prs"]] == [1, 2, 3, 4]

    batch.main(["land", "--record", "rec.json", "--message-dir", "msgs"])

    assert all(p["state"] == "MERGED" for p in gh.prs.values())
    assert git(gh.work, "ls-tree", "--name-only", "-r", f"{rec['commit']}^{{tree}}").split() == [
        "f", "v", "w", "x", "y", "z"]
    assert git(gh.remote, "rev-parse", "dev^{tree}") == rec["prs"][-1]["tree"]
    # #2 landed at GitHub's rebase; #3 (base patched) and #4 (not rebased) at a base update.
    assert [c for c in gh.calls if c[:3] == ["api", "-X", "PATCH"]] == [
        ["api", "-X", "PATCH", "repos/me/proj/pulls/3", "-f", "base=dev"]]
    for n in (3, 4):
        head = gh.head(n)
        assert git(gh.remote, "log", "-1", "--format=%P", head).split()[0] == rec["prs"][n - 1]["sha"]
        assert gh.prs[n]["comments"][-1]["body"].startswith(f"Round 1 pushed {head[:9]}. ")
    assert "`x`" in gh.prs[3]["comments"][-1]["body"]
    assert len(gh.prs[2]["comments"]) == 1 and gh.head(2) != rec["prs"][1]["sha"]

    # Rerun after a stop: everything merged, nothing more happens.
    puts = len([c for c in gh.calls if c[:3] == ["api", "-X", "PUT"]])
    batch.main(["land", "--record", "rec.json", "--message-dir", "msgs"])
    assert len([c for c in gh.calls if c[:3] == ["api", "-X", "PUT"]]) == puts


def test_a_landing_outside_the_batch_stops_it_before_anything_is_pushed(gh):
    stack_853(gh)
    batch.main(["merge", "1", "2", "3", "4", "--record", "rec.json"])
    git(gh.work, "checkout", "-q", "-B", "other", "origin/dev")
    git(gh.work, "push", "-q", "origin", f"{commit(gh.work, ('o', '1'))}:dev")
    with pytest.raises(SystemExit) as e:
        batch.main(["land", "--record", "rec.json", "--message-dir", "msgs"])
    assert e.value.code == 4
    assert not [c for c in gh.calls if c[:3] == ["api", "-X", "PUT"] or c[:2] == ["pr", "comment"]]


def test_merge_refuses_a_pr_whose_base_nothing_before_it_lands(gh, capsys):
    stack_853(gh)
    with pytest.raises(SystemExit) as e:
        batch.main(["merge", "2", "--record", "rec.json"])
    assert e.value.code == 3
    assert "task-1" in capsys.readouterr().out


def test_merge_starts_from_the_tip_when_another_fetch_follows_its_own(gh, monkeypatch):
    w = gh.work
    tip = commit(w, ("f", "a"))
    git(w, "push", "-q", "origin", "dev")
    open_pr(gh, 1, "dev", commit(w, ("x", "1")))
    git(w, "checkout", "-q", "-B", "other", tip)
    git(w, "push", "-q", "origin", commit(w, ("o", "1")) + ":refs/heads/other")
    real = batch.git

    def git_then_fetch_other(*args):
        """Another command in the same worktree fetches right after batch.py's fetch."""
        out = real(*args)
        if args[0] == "fetch":
            real("fetch", "-q", "origin", "refs/heads/other")
        return out

    monkeypatch.setattr(batch, "git", git_then_fetch_other)
    batch.main(["merge", "1", "--record", "rec.json"])
    rec = json.loads((w / "rec.json").read_text())
    assert rec["tip"] == tip
    assert git(w, "ls-tree", "--name-only", "-r", rec["commit"]).split() == ["f", "x"]


def test_ref_reaches_every_landing_the_batch_makes(gh):
    w = gh.work
    commit(w, ("f", "a"))
    git(w, "push", "-q", "origin", "dev")
    open_pr(gh, 1, "dev", commit(w, ("x", "1")))
    git(w, "checkout", "-q", "-B", "line")
    git(w, "add", ".claude/agent-team.md")
    git(w, "commit", "-qm", "the line's overlay")
    (w / ".claude" / "agent-team.md").write_text("---\n---\n")  # unusable without --ref
    batch.main(["merge", "1", "--record", "rec.json", "--ref", "line"])
    batch.main(["land", "--record", "rec.json", "--message-dir", "msgs", "--ref", "line"])
    assert gh.prs[1]["state"] == "MERGED"


def test_merge_leaves_a_spike_out_of_the_batch_and_land_lands_the_rest(gh, capsys):
    w = gh.work
    commit(w, ("f", "a"))
    git(w, "push", "-q", "origin", "dev")
    open_pr(gh, 1, "dev", commit(w, ("spike.py", "1")))
    gh.prs[1]["labels"] = [land.SPIKE]
    git(w, "checkout", "-q", "-B", "t2", "origin/dev")
    open_pr(gh, 2, "dev", commit(w, ("x", "1")))
    batch.main(["merge", "1", "2", "--record", "rec.json"])
    rec = json.loads((w / "rec.json").read_text())
    assert [r["pr"] for r in rec["prs"]] == [2]
    assert git(w, "ls-tree", "--name-only", "-r", rec["commit"]).split() == ["f", "x"]
    assert "#1" in capsys.readouterr().err

    batch.main(["land", "--record", "rec.json", "--message-dir", "msgs"])
    assert gh.prs[2]["state"] == "MERGED" and gh.prs[1]["state"] == "OPEN"
    assert git(gh.remote, "rev-parse", "dev^{tree}") == rec["prs"][0]["tree"]


def test_merge_given_only_spikes_stops_and_writes_no_record(gh, capsys):
    w = gh.work
    commit(w, ("f", "a"))
    git(w, "push", "-q", "origin", "dev")
    open_pr(gh, 1, "dev", commit(w, ("spike.py", "1")))
    gh.prs[1]["labels"] = [land.SPIKE]
    with pytest.raises(SystemExit) as e:
        batch.main(["merge", "1", "--record", "rec.json"])
    assert e.value.code == 3
    assert "#1" in capsys.readouterr().out
    assert not (w / "rec.json").exists()


LOCK_OVERLAY = OVERLAY.replace("remote: origin\n", "remote: origin\nlanding_lock: lock\n")


@pytest.fixture
def other(gh, tmp_path):
    """The landing lock set, PRs #1 and #2 open on the tip; returns a second clone."""
    w = gh.work
    (w / ".claude" / "agent-team.md").write_text(LOCK_OVERLAY)
    commit(w, ("f", "a"))
    git(w, "push", "-q", "origin", "dev")
    open_pr(gh, 1, "dev", commit(w, ("x", "1")))
    git(w, "checkout", "-q", "-B", "t2", "origin/dev")
    open_pr(gh, 2, "dev", commit(w, ("y", "1")))
    git(tmp_path, "clone", "-q", str(gh.remote), str(tmp_path / "other"))
    return tmp_path / "other"


def run(*argv):
    """batch.py's exit code."""
    try:
        batch.main([str(a) for a in argv])
    except SystemExit as e:
        return e.code
    return 0


def record(gh, name="rec.json"):
    return json.loads((gh.work / name).read_text())


def test_a_held_lock_refuses_a_batch_merge_from_another_clone_until_it_is_released(
        gh, other, capsys):
    held, _ = elsewhere(other, land.lock_take, KEYS, [5])
    refs = git(gh.work, "ls-remote", str(gh.remote))
    assert run("merge", 1, 2, "--record", "rec.json") == 6
    out = capsys.readouterr().out
    assert f"({held[:12]}) is held by " in out and f":{other.resolve()} landing #5 since " in out
    assert out.rstrip().endswith(" min)")
    assert git(gh.work, "ls-remote", str(gh.remote)) == refs and not (gh.work / "rec.json").exists()
    assert elsewhere(other, land.lock_release, KEYS, held)

    assert run("merge", 1, 2, "--record", "rec.json") == 0
    assert record(gh)["lock"] == lock_at(gh)
    assert run("land", "--record", "rec.json", "--message-dir", "msgs") == 0
    assert gh.prs[1]["state"] == gh.prs[2]["state"] == "MERGED" and lock_at(gh) is None


@pytest.mark.parametrize("case, code", [("held", 3), ("tree", 4), ("fails", 5)])
def test_no_lock_is_left_after_a_batch_landing_fails(gh, other, monkeypatch, case, code):
    assert run("merge", 1, 2, "--record", "rec.json") == 0
    assert lock_at(gh) == record(gh)["lock"]
    if case == "held":
        gh.prs[1]["labels"] = ["agent-team/hold-landing"]
    if case == "tree":
        git(gh.work, "checkout", "-q", "-B", "o", "origin/dev")
        git(gh.work, "push", "-q", "origin", f"{commit(gh.work, ('o', '1'))}:dev")
    if case == "fails":
        monkeypatch.setattr(gh, "merge", lambda n, args: "failed")
    assert run("land", "--record", "rec.json", "--message-dir", "msgs") == code
    assert lock_at(gh) is None


@pytest.mark.parametrize("given", [False, True])
@pytest.mark.parametrize("case, code", [("spikes", 3), ("held", 3), ("draft", 3), ("conflict", 4)])
def test_a_failed_batch_merge_releases_a_lock_it_took_and_keeps_one_it_was_given(
        gh, other, case, code, given):
    prs = [1, 2]
    if case == "spikes":
        gh.prs[1]["labels"] = gh.prs[2]["labels"] = [land.SPIKE]
    if case == "held":
        gh.prs[2]["labels"] = ["agent-team/hold-landing"]
    if case == "draft":
        gh.prs[2]["draft"] = True
    if case == "conflict":
        git(gh.work, "checkout", "-q", "-B", "t3", "origin/dev")
        open_pr(gh, 3, "dev", commit(gh.work, ("x", "3")))
        prs = [1, 3]
    mine = land.lock_take(KEYS, [9])[0] if given else None
    assert run("merge", *prs, "--record", "rec.json", *(["--lock", mine] if given else [])) == code
    assert lock_at(gh) == mine and not (gh.work / "rec.json").exists()


def test_a_lock_replaced_between_two_landings_stops_the_batch_and_survives_it(
        gh, other, monkeypatch, capsys):
    assert run("merge", 1, 2, "--record", "rec.json") == 0
    mine, taken = record(gh)["lock"], []
    real = gh.merge

    def merge_then_lose_the_lock(n, args):
        """Another run clears this run's lock by hand and takes its own."""
        assert elsewhere(other, land.lock_release, KEYS, mine)
        taken.append(elsewhere(other, land.lock_take, KEYS, [9])[0])
        return real(n, args)

    monkeypatch.setattr(gh, "merge", merge_then_lose_the_lock)
    assert run("land", "--record", "rec.json", "--message-dir", "msgs") == 6
    assert f"lost the landing lock {mine[:12]} before #2: " in capsys.readouterr().out
    assert gh.prs[1]["state"] == "MERGED" and gh.prs[2]["state"] == "OPEN"
    assert taken and lock_at(gh) == taken[0]


def test_a_merge_given_a_gone_lock_records_a_fresh_one_which_unlock_of_the_old_leaves(gh, other):
    gone, _ = land.lock_take(KEYS, [9])
    assert land.lock_release(KEYS, gone)
    assert run("merge", 1, "--record", "r1.json", "--lock", gone) == 0
    fresh = record(gh, "r1.json")["lock"]
    assert fresh != gone and lock_at(gh) == fresh
    assert run("merge", 1, "--record", "r2.json", "--lock", gone) == 6
    assert run("unlock", gone) == 6 and lock_at(gh) == fresh
    assert run("merge", 1, "--record", "r3.json", "--lock", fresh) == 0
    assert record(gh, "r3.json")["lock"] == fresh == lock_at(gh)
    assert run("unlock", fresh) == 0 and lock_at(gh) is None


def test_with_landing_lock_unset_no_record_has_a_lock_and_no_lock_ref_is_pushed(gh, other):
    (gh.work / ".claude" / "agent-team.md").write_text(OVERLAY)
    assert run("merge", 1, 2, "--record", "rec.json") == 0
    assert "lock" not in record(gh)
    assert run("land", "--record", "rec.json", "--message-dir", "msgs") == 0
    assert gh.prs[1]["state"] == gh.prs[2]["state"] == "MERGED"
    heads = git(gh.work, "ls-remote", "--heads", str(gh.remote)).split()[1::2]
    assert sorted(heads) == ["refs/heads/dev", "refs/heads/task-1", "refs/heads/task-2"]


def test_unlock_clears_another_runs_lock_and_leaves_a_branch_that_is_no_landing_lock(
        gh, other, capsys):
    held, _ = elsewhere(other, land.lock_take, KEYS, [5])
    assert run("unlock") == 0
    assert f"deleted: landing lock lock ({held[:12]}) is held by " in capsys.readouterr().out
    assert lock_at(gh) is None
    stranger = git(gh.work, "rev-parse", "origin/dev")
    git(gh.work, "push", "-q", "origin", f"{stranger}:refs/heads/lock")
    assert run("unlock") == 2 and run("unlock", stranger) == 2
    assert lock_at(gh) == stranger


GATED = OVERLAY.replace("gate_task: true\n",
                        "gate_task: true\ngate_targeted: pytest\ngate_base_update: true\n")


def say(gh, n, body, at="2026-01-01T00:00:00Z"):
    """A trusted comment on PR n; the default time puts it before open_pr's APPROVE."""
    gh.prs[n]["comments"].append(
        {"createdAt": at, "author": {"login": "dev"}, "authorAssociation": "OWNER", "body": body})


def gated_pr(gh, pr_file=("x", "1"), tip_file=("w", "1"), full=True):
    """PR #1 approved at its head h1 with targeted command `pytest x`, a full pass at h1
    when `full`; then the tip moves to `tip_file`. Returns h1 and the new tip."""
    w = gh.work
    (w / ".claude" / "agent-team.md").write_text(GATED)
    t0 = commit(w, ("f", "a"))
    git(w, "push", "-q", "origin", "dev")
    h1 = commit(w, pr_file)
    open_pr(gh, 1, "dev", h1)
    say(gh, 1, f"Round 1 pushed {h1[:9]}.\nTargeted command: `pytest x`")
    if full:
        say(gh, 1, f"Full gate passed @ {h1[:9]}.")
    git(w, "checkout", "-q", "-B", "tip", t0)
    tip = commit(w, tip_file)
    git(w, "push", "-q", "origin", "tip:dev")
    git(w, "checkout", "-q", "-B", "t1", h1)
    return h1, tip


def push(gh, n, head):
    git(gh.work, "push", "-q", "-f", "origin", f"{head}:refs/heads/task-{n}")


def gate_of(capsys, *argv):
    assert run("gate", 1, *argv) == 0
    return json.loads(capsys.readouterr().out)


def test_base_update_clean_once_and_twice_narrows_to_the_recorded_command(gh, capsys):
    h1, tip = gated_pr(gh)
    push(gh, 1, commit(gh.work, merge=tip))
    assert gate_of(capsys) == {"gate": "pytest x", "full_pass": h1[:9], "why": None}

    git(gh.work, "checkout", "-q", "tip")
    tip2 = commit(gh.work, ("w", "2"))
    git(gh.work, "push", "-q", "origin", "tip:dev")
    git(gh.work, "checkout", "-q", "t1")
    h3 = commit(gh.work, merge=tip2)  # not pushed: gated through --head
    assert gate_of(capsys, "--head", h3) == {"gate": "pytest x", "full_pass": h1[:9], "why": None}


def test_base_update_with_no_full_pass_runs_gate_task(gh, capsys):
    _, tip = gated_pr(gh, full=False)
    push(gh, 1, commit(gh.work, merge=tip))
    assert gate_of(capsys) == {"gate": "true", "full_pass": None, "why": "no full pass"}


def test_base_update_with_a_commit_beyond_the_merge_runs_gate_task(gh, capsys):
    h1, tip = gated_pr(gh)
    commit(gh.work, merge=tip)
    push(gh, 1, commit(gh.work, ("x", "2")))
    out = gate_of(capsys)
    assert out["gate"] == "true" and out["full_pass"] is None
    assert out["why"].endswith(f"differs from full pass {h1[:9]}")


def test_base_update_that_resolved_a_conflict_runs_gate_task(gh, capsys):
    h1, tip = gated_pr(gh, pr_file=("f", "b"), tip_file=("f", "c"))
    w = gh.work
    subprocess.run(["git", "merge", "-q", tip], cwd=w, capture_output=True)
    head = commit(w, ("f", "d"))
    assert git(w, "rev-parse", "HEAD^2") == tip
    push(gh, 1, head)
    say(gh, 1, f"APPROVE @ {head[:9]}.", at="2026-01-05T00:00:00Z")  # only the full pass refuses
    assert gate_of(capsys) == {"gate": "true", "full_pass": None,
                               "why": f"full pass {h1[:9]} conflicts with the tip"}


@pytest.mark.parametrize("verdict", ["REQUEST CHANGES", "APPROVE"])
def test_base_update_whose_last_verdict_does_not_cover_the_change_runs_gate_task(
        gh, capsys, verdict):
    h1, tip = gated_pr(gh)
    h0 = git(gh.work, "rev-parse", "HEAD~1")  # the tip before the PR: another change
    gh.prs[1]["comments"][0]["body"] = f"{verdict} @ {(h1 if verdict != 'APPROVE' else h0)[:9]}."
    push(gh, 1, commit(gh.work, merge=tip))
    out = gate_of(capsys)
    assert out["gate"] == "true" and out["full_pass"] is None
    assert out["why"] == ("no targeted command an APPROVE covers" if verdict != "APPROVE"
                          else f"the APPROVE @ {h0[:9]} covers another change")


def test_base_update_whose_approve_names_no_sha_runs_gate_task(gh, capsys):
    _, tip = gated_pr(gh)
    gh.prs[1]["comments"][0]["body"] = "APPROVE."
    push(gh, 1, commit(gh.work, merge=tip))
    assert gate_of(capsys) == {"gate": "true", "full_pass": None,
                               "why": "no targeted command an APPROVE covers"}


def test_base_update_with_gate_base_update_unset_runs_gate_task(gh, capsys):
    _, tip = gated_pr(gh)
    (gh.work / ".claude" / "agent-team.md").write_text(
        GATED.replace("gate_base_update: true\n", ""))
    push(gh, 1, commit(gh.work, merge=tip))
    assert gate_of(capsys) == {"gate": "true", "full_pass": None, "why": "gate_base_update is off"}


def test_base_update_whose_head_conflicts_with_the_tip_exits_4(gh, capsys):
    gated_pr(gh, pr_file=("f", "b"), tip_file=("f", "c"))
    assert run("gate", 1) == 4
    assert "conflicts with the tip" in capsys.readouterr().out


def two_gated(gh, commands=("pytest x", "pytest x"), full=(True, True)):
    """PRs #1 and #2 off one base, each approved at its head with its targeted command
    and, where `full` says so, a full pass there; then the tip moves."""
    w = gh.work
    (w / ".claude" / "agent-team.md").write_text(GATED)
    t0 = commit(w, ("f", "a"))
    git(w, "push", "-q", "origin", "dev")
    for n, command, passed in zip((1, 2), commands, full):
        git(w, "checkout", "-q", "-B", f"t{n}", t0)
        h = commit(w, (f"x{n}", "1"))
        open_pr(gh, n, "dev", h)
        say(gh, n, f"Round 1 pushed {h[:9]}.\nTargeted command: `{command}`")
        if passed:
            say(gh, n, f"Full gate passed @ {h[:9]}.")
    git(w, "checkout", "-q", "-B", "tip", t0)
    git(w, "push", "-q", "origin", f"{commit(w, ('w', '1'))}:dev")


def gate_lines(gh, n):
    return [c["body"] for c in gh.prs[n]["comments"] if " gate " in c["body"]
            and c["author"]["login"] == "orc"]


def test_base_update_batch_with_one_pr_without_a_full_pass_records_gate_task(gh, capsys):
    two_gated(gh, full=(True, False))
    assert run("merge", 1, 2, "--record", "rec.json") == 0
    rec = record(gh)
    assert rec["gate"] == "true"
    assert [r["full_pass"] for r in rec["prs"]] == [gh.head(1)[:9], None]
    assert "#2 runs true: no full pass" in capsys.readouterr().err


@pytest.mark.parametrize("commands, joined", [
    (("pytest x", "pytest x"), "pytest x"),
    (("pytest x", "pytest y"), "pytest x && pytest y")])
def test_base_update_batch_of_narrowing_prs_records_their_distinct_commands(
        gh, capsys, commands, joined):
    two_gated(gh, commands)
    assert run("merge", 1, 2, "--record", "rec.json") == 0
    rec = record(gh)
    assert rec["gate"] == joined
    assert [r["full_pass"] for r in rec["prs"]] == [gh.head(1)[:9], gh.head(2)[:9]]
    assert "runs true" not in capsys.readouterr().err


@pytest.mark.parametrize("full", [(True, True), (True, False)])
def test_base_update_land_posts_the_batch_run_before_landing_and_a_rerun_posts_none(
        gh, monkeypatch, full):
    two_gated(gh, ("pytest x", "pytest y"), full)
    assert run("merge", 1, 2, "--record", "rec.json") == 0
    rec = record(gh)
    real = gh.merge
    monkeypatch.setattr(gh, "merge", lambda n, args: "failed")
    assert run("land", "--record", "rec.json", "--message-dir", "msgs") == 5
    for n, row in zip((1, 2), rec["prs"]):
        at = f"@ {row['sha'][:9]} in batch {rec['commit'][:9]}"
        assert gate_lines(gh, n) == [
            f"Narrowed gate passed {at}: full pass @ {row['sha'][:9]}, ran `pytest x && pytest y`."
            if all(full) else f"Full gate passed {at}."]
        # A PR the stopped landing left open has the batch's pass on record.
        assert pr_state.state(n, "me/proj")["full_pass"] == row["sha"][:9]

    monkeypatch.setattr(gh, "merge", real)
    assert run("land", "--record", "rec.json", "--message-dir", "msgs") == 0
    assert gh.prs[1]["state"] == gh.prs[2]["state"] == "MERGED"
    assert len(gate_lines(gh, 1)) == len(gate_lines(gh, 2)) == 1
    comments = [i for i, c in enumerate(gh.calls) if c[:2] == ["pr", "comment"]]
    assert comments and max(comments) < gh.calls.index(next(
        c for c in gh.calls if c[:3] == ["api", "-X", "PUT"]))


def test_base_update_failed_posts_the_failed_line_on_each_open_pr_once(gh):
    two_gated(gh, ("pytest x", "pytest y"))
    assert run("merge", 1, 2, "--record", "rec.json") == 0
    rec = record(gh)
    gh.prs[2]["state"] = "CLOSED"
    assert run("failed", "--record", "rec.json") == 0
    assert run("failed", "--record", "rec.json") == 0
    row = rec["prs"][0]
    assert gate_lines(gh, 1) == [
        f"Narrowed gate failed @ {row['sha'][:9]} in batch {rec['commit'][:9]}: "
        f"full pass @ {row['sha'][:9]}, ran `pytest x && pytest y`."]
    assert gate_lines(gh, 2) == []


@pytest.mark.parametrize("case", ["gate_task", "absent"])
def test_base_update_failed_on_a_record_with_no_narrowed_gate_posts_nothing_and_exits_2(
        gh, case):
    two_gated(gh, full=(True, case != "gate_task"))
    if case == "absent":
        (gh.work / ".claude" / "agent-team.md").write_text(OVERLAY)
    assert run("merge", 1, 2, "--record", "rec.json") == 0
    assert record(gh).get("gate") == ("true" if case == "gate_task" else None)
    assert run("failed", "--record", "rec.json") == 2
    assert not [c for c in gh.calls if c[:2] == ["pr", "comment"]]


def test_base_update_unset_records_no_gate_and_land_posts_no_gate_line(gh):
    two_gated(gh)
    (gh.work / ".claude" / "agent-team.md").write_text(GATED.replace("gate_base_update: true\n", ""))
    assert run("merge", 1, 2, "--record", "rec.json") == 0
    rec = record(gh)
    assert "gate" not in rec and not any("full_pass" in r for r in rec["prs"])
    assert run("land", "--record", "rec.json", "--message-dir", "msgs") == 0
    assert gh.prs[1]["state"] == gh.prs[2]["state"] == "MERGED"
    assert gate_lines(gh, 1) == gate_lines(gh, 2) == []


SHORT = GATED.replace("remote: origin\n", "remote: origin\nlanding_lock: lock\n")


def overlay(gh, text):
    (gh.work / ".claude" / "agent-team.md").write_text(text)


def refused(gh, capsys, *prs):
    """The lines an exit-3 merge of `prs` prints, once it is seen to leave no record and no lock."""
    assert run("merge", *prs, "--record", "rec.json") == 3
    assert not (gh.work / "rec.json").exists() and lock_at(gh) is None
    return capsys.readouterr().out.splitlines()


def test_short_window_batch_names_the_pr_with_no_full_pass_and_the_others_merge_without_it(
        gh, capsys):
    two_gated(gh, ("pytest x", "pytest y"), full=(True, False))
    overlay(gh, SHORT)
    w = gh.work
    git(w, "checkout", "-q", "-B", "t3", "origin/dev")
    h3 = commit(w, ("x2", "3"))  # collides with #2, which is not in the batch that lands
    open_pr(gh, 3, "dev", h3)
    say(gh, 3, f"Full gate passed @ {h3[:9]}.\nTargeted command: `pytest z`")
    assert refused(gh, capsys, 1, 2, 3) == ["#2: no full pass"]

    assert run("merge", 1, 3, "--record", "rec.json") == 0
    rec = record(gh)
    assert [r["pr"] for r in rec["prs"]] == [1, 3] and rec["gate"] == "pytest x && pytest z"
    assert rec["lock"] == lock_at(gh)


def test_short_window_record_holds_each_prs_targeted_command(gh):
    two_gated(gh, ("pytest x", "pytest y"))
    overlay(gh, SHORT)
    assert run("merge", 1, 2, "--record", "rec.json") == 0
    assert [r["targeted"] for r in record(gh)["prs"]] == ["pytest x", "pytest y"]


def test_short_window_batch_names_every_pr_that_falls_back_with_its_own_reason(gh, capsys):
    two_gated(gh, ("pytest x", "env A=1 true -q"), full=(False, True))
    overlay(gh, SHORT)
    assert refused(gh, capsys, 1, 2) == [
        "#1: no full pass",
        "#2: targeted command `env A=1 true -q` contains gate_task `true`"]


def test_short_window_refuses_a_pr_whose_own_change_differs_from_its_full_pass(gh, capsys):
    h1, _ = gated_pr(gh)
    overlay(gh, SHORT)
    head = commit(gh.work, ("x", "2"))
    push(gh, 1, head)
    say(gh, 1, f"APPROVE @ {head[:9]}.", at="2026-01-05T00:00:00Z")
    assert refused(gh, capsys, 1) == [
        f"#1: own change at {head[:12]} differs from full pass {h1[:9]}"]


def test_short_window_refuses_a_pr_whose_full_pass_conflicts_with_the_tip(gh, capsys):
    h1, tip = gated_pr(gh, pr_file=("f", "b"), tip_file=("f", "c"))
    overlay(gh, SHORT)
    subprocess.run(["git", "merge", "-q", tip], cwd=gh.work, capture_output=True)
    head = commit(gh.work, ("f", "d"))
    push(gh, 1, head)
    say(gh, 1, f"APPROVE @ {head[:9]}.", at="2026-01-05T00:00:00Z")
    assert refused(gh, capsys, 1) == [f"#1: full pass {h1[:9]} conflicts with the tip"]


def test_short_window_refuses_a_pr_with_no_targeted_command(gh, capsys):
    h1, _ = gated_pr(gh, full=False)
    overlay(gh, SHORT)
    gh.prs[1]["comments"].pop()  # the round comment that carries the command
    say(gh, 1, f"Full gate passed @ {h1[:9]}.")
    assert refused(gh, capsys, 1) == ["#1: no targeted command an APPROVE covers"]


def test_short_window_pr_that_conflicts_with_the_batch_exits_4_and_leaves_no_lock(gh, capsys):
    gated_pr(gh, pr_file=("f", "b"), tip_file=("f", "c"))
    overlay(gh, SHORT)
    assert run("merge", 1, "--record", "rec.json") == 4
    assert "#1 conflicts with the batch" in capsys.readouterr().out
    assert lock_at(gh) is None and not (gh.work / "rec.json").exists()


def test_short_window_refusal_keeps_a_lock_it_was_given(gh):
    two_gated(gh, full=(True, False))
    overlay(gh, SHORT)
    mine = land.lock_take(KEYS, [9])[0]
    assert run("merge", 1, 2, "--record", "rec.json", "--lock", mine) == 3
    assert lock_at(gh) == mine and not (gh.work / "rec.json").exists()


@pytest.mark.parametrize("unset, gate", [("landing_lock: lock\n", "true"),
                                         ("gate_base_update: true\n", None)])
def test_with_either_short_window_key_unset_a_batch_with_a_fallback_is_recorded(gh, unset, gate):
    two_gated(gh, full=(True, False))
    overlay(gh, SHORT.replace(unset, ""))
    assert run("merge", 1, 2, "--record", "rec.json") == 0
    assert record(gh).get("gate") == gate


def test_with_the_short_window_off_a_targeted_command_containing_gate_task_still_narrows(gh):
    two_gated(gh, ("true x", "true x"))
    assert run("merge", 1, 2, "--record", "rec.json") == 0
    assert record(gh)["gate"] == "true x"


def test_an_open_stop_landing_issue_stops_a_batch_merge_before_the_lock(gh, monkeypatch, capsys):
    two_gated(gh)
    overlay(gh, SHORT)
    taken, real = [], land.lock_take
    monkeypatch.setattr(land, "lock_take", lambda *a: taken.append(a) or real(*a))
    monkeypatch.setattr(pr_state, "gh", lambda args, check=True: json.dumps([{"number": 9}])
                        if land.PAUSE in args else gh(args, check))
    assert refused(gh, capsys, 1, 2) == ["landing paused by #9"]
    assert taken == []


def test_short_window_gate_on_a_pr_in_review_with_a_stale_full_pass_names_the_change(gh, capsys):
    h1, _ = gated_pr(gh)
    overlay(gh, SHORT)
    gh.prs[1]["comments"] = [c for c in gh.prs[1]["comments"] if "APPROVE" not in c["body"]]
    push(gh, 1, commit(gh.work, ("x", "2")))
    assert gate_of(capsys)["why"].endswith(f"differs from full pass {h1[:9]}")


def full_batch(gh, commands=("pytest x", "pytest y")):
    """PRs #1 and #2 approved with no full pass, merged by `merge --full` into full.json."""
    two_gated(gh, commands, full=(False, False))
    overlay(gh, SHORT)
    assert run("merge", 1, 2, "--record", "full.json", "--full") == 0
    return record(gh, "full.json")


def in_batch(rec, i=0):
    return f"@ {rec['prs'][i]['sha'][:9]} in batch {rec['commit'][:9]}"


def test_batch_gate_one_full_gate_outside_the_lock_lets_every_pr_take_the_short_window(gh, capsys):
    two_gated(gh, ("pytest x", "pytest y"), full=(False, False))
    overlay(gh, SHORT)
    assert refused(gh, capsys, 1, 2) == ["#1: no full pass", "#2: no full pass"]

    assert run("merge", 1, 2, "--record", "full.json", "--full") == 0
    rec = record(gh, "full.json")
    assert capsys.readouterr().out.split() == [rec["commit"]]
    assert rec["gate"] == "true" and "lock" not in rec and lock_at(gh) is None
    assert git(gh.work, "ls-tree", "--name-only", rec["commit"]).split() == ["f", "w", "x1", "x2"]
    assert run("passed", "--record", "full.json", "--status", 0) == 0
    assert [gate_lines(gh, n) for n in (1, 2)] == [
        [f"Full gate passed {in_batch(rec, i)}."] for i in (0, 1)]
    assert lock_at(gh) is None

    git(gh.work, "push", "-q", "origin", f"{commit(gh.work, ('w', '2'))}:dev")  # another landing
    assert run("merge", 1, 2, "--record", "rec.json") == 0
    assert record(gh)["gate"] == "pytest x && pytest y" and record(gh)["lock"] == lock_at(gh)
    assert run("land", "--record", "rec.json", "--message-dir", "msgs") == 0
    assert gh.prs[1]["state"] == gh.prs[2]["state"] == "MERGED" and lock_at(gh) is None


def test_batch_gate_merges_while_another_clone_holds_the_lock_and_landing_is_paused(
        gh, tmp_path, monkeypatch):
    two_gated(gh, full=(False, False))
    overlay(gh, SHORT)
    git(tmp_path, "clone", "-q", str(gh.remote), str(tmp_path / "other"))
    held, _ = elsewhere(tmp_path / "other", land.lock_take, KEYS, [5])
    monkeypatch.setattr(pr_state, "gh", lambda args, check=True: json.dumps([{"number": 9}])
                        if land.PAUSE in args else gh(args, check))
    assert run("merge", 1, 2, "--record", "full.json", "--full") == 0
    assert "lock" not in record(gh, "full.json") and lock_at(gh) == held


def test_batch_gate_merge_shares_no_local_ref_with_another_call_in_the_clone(gh):
    two_gated(gh, full=(False, False))
    overlay(gh, SHORT)
    busy_refs(gh)
    assert run("merge", 1, 2, "--record", "full.json", "--full") == 0
    assert record(gh, "full.json")["tip"] == git(gh.remote, "rev-parse", "dev")
    assert git(gh.work, "for-each-ref", "refs/agent-team") == ""


def test_batch_gate_that_never_passed_covers_no_pr(gh, capsys):
    full_batch(gh)
    capsys.readouterr()
    assert refused(gh, capsys, 1, 2) == ["#1: no full pass", "#2: no full pass"]


def test_batch_gate_passed_names_the_tests_red_on_the_tip_too_and_still_covers(gh):
    rec = full_batch(gh)
    assert run("except", "--record", "full.json", "--issue", 7, "t.py::a", "t.py::b") == 0
    assert run("passed", "--record", "full.json", "--status", 0) == 0
    tip = git(gh.remote, "rev-parse", "dev")[:9]
    for n in (1, 2):
        assert gate_lines(gh, n) == [f"Full gate passed {in_batch(rec, n - 1)}, except "
                                     f"`t.py::a t.py::b`, red on the tip {tip} too: #7."]
        assert pr_state.state(n, "me/proj")["full_pass"] == gh.head(n)[:9]
    assert run("merge", 1, 2, "--record", "rec.json") == 0


def test_batch_gate_passed_refuses_a_red_gate_until_except_names_its_tests(gh, capsys):
    rec = full_batch(gh)
    assert run("passed", "--record", "full.json") == 2  # a caller that never read the gate's status
    capsys.readouterr()
    assert run("passed", "--record", "full.json", "--status", 124) == 3
    assert "the gate exited 124" in capsys.readouterr().out
    assert not [c for c in gh.calls if c[:2] == ["pr", "comment"]]
    assert run("except", "--record", "full.json", "--issue", 7, "t.py::a") == 0
    assert run("passed", "--record", "full.json", "--status", 1) == 0
    for i in (0, 1):
        assert gate_lines(gh, i + 1) == [f"Full gate passed {in_batch(rec, i)}, except `t.py::a`, "
                                         f"red on the tip {rec['tip'][:9]} too: #7."]


def test_batch_gate_passed_names_each_issue_with_its_own_tests(gh):
    rec = full_batch(gh)
    for issue, test in ((7, "t.py::a"), (8, "t.py::b"), (7, "t.py::c"), (7, "t.py::a")):
        assert run("except", "--record", "full.json", "--issue", issue, test) == 0
    assert run("passed", "--record", "full.json", "--status", 0) == 0
    red = f"red on the tip {rec['tip'][:9]} too"
    assert gate_lines(gh, 1) == [f"Full gate passed {in_batch(rec)}, except `t.py::a t.py::c`, "
                                 f"{red}: #7, except `t.py::b`, {red}: #8."]


def test_batch_gate_exception_on_a_short_check_is_in_the_line_land_posts_once(gh, monkeypatch):
    two_gated(gh, ("pytest x", "pytest y"))
    overlay(gh, SHORT)
    assert run("merge", 1, 2, "--record", "rec.json") == 0
    rec = record(gh)
    assert run("except", "--record", "rec.json", "--issue", 7, "t.py::a") == 0
    real = gh.merge
    monkeypatch.setattr(gh, "merge", lambda n, args: "failed")
    assert run("land", "--record", "rec.json", "--message-dir", "msgs") == 5
    monkeypatch.setattr(gh, "merge", real)
    assert run("land", "--record", "rec.json", "--message-dir", "msgs") == 0
    assert gh.prs[1]["state"] == gh.prs[2]["state"] == "MERGED"
    for i, row in enumerate(rec["prs"]):
        assert gate_lines(gh, row["pr"]) == [
            f"Narrowed gate passed {in_batch(rec, i)}: full pass @ {row['full_pass']}, ran "
            f"`pytest x && pytest y`, except `t.py::a`, red on the tip {rec['tip'][:9]} too: #7."]


def test_batch_gate_does_not_cover_a_commit_pushed_while_it_ran(gh, capsys):
    old = full_batch(gh)["prs"][0]["sha"]
    git(gh.work, "checkout", "-q", "t1")
    head = commit(gh.work, ("x1", "2"))
    push(gh, 1, head)
    assert run("passed", "--record", "full.json", "--status", 0) == 0
    say(gh, 1, f"APPROVE @ {head[:9]}.", at="2026-01-05T00:00:00Z")
    capsys.readouterr()
    assert refused(gh, capsys, 1, 2) == [
        f"#1: own change at {head[:12]} differs from full pass {old[:9]}"]
    assert run("merge", 2, "--record", "rec.json") == 0


def test_batch_gate_record_is_never_landed_in_the_short_window(gh, monkeypatch):
    full_batch(gh)
    taken = []
    monkeypatch.setattr(land, "lock_take", lambda *a: taken.append(a))
    assert run("land", "--record", "full.json", "--message-dir", "msgs") == 2
    assert taken == [] and gate_lines(gh, 1) == gate_lines(gh, 2) == []
    assert gh.prs[1]["state"] == gh.prs[2]["state"] == "OPEN"


def test_batch_gate_record_lands_outside_the_short_window(gh):
    two_gated(gh, full=(False, False))
    assert run("merge", 1, 2, "--record", "rec.json") == 0
    assert record(gh)["gate"] == "true"
    assert run("land", "--record", "rec.json", "--message-dir", "msgs") == 0
    assert gh.prs[1]["state"] == gh.prs[2]["state"] == "MERGED"


def test_batch_gate_passed_posts_once_and_only_on_an_open_pr(gh):
    rec = full_batch(gh)
    gh.prs[2]["state"] = "CLOSED"
    assert run("passed", "--record", "full.json", "--status", 0) == 0
    assert run("passed", "--record", "full.json", "--status", 0) == 0
    assert gate_lines(gh, 1) == [f"Full gate passed {in_batch(rec)}."] and gate_lines(gh, 2) == []


def test_batch_gate_passed_on_a_narrowed_record_exits_2_and_posts_nothing(gh):
    two_gated(gh)
    overlay(gh, SHORT)
    assert run("merge", 1, 2, "--record", "rec.json") == 0
    assert run("passed", "--record", "rec.json", "--status", 0) == 2
    assert gate_lines(gh, 1) == gate_lines(gh, 2) == []


@pytest.mark.parametrize("unset", ["landing_lock: lock\n", "gate_base_update: true\n"])
def test_batch_gate_commands_exit_2_with_either_short_window_key_unset(gh, unset):
    before = full_batch(gh)
    overlay(gh, SHORT.replace(unset, ""))
    assert run("merge", 1, 2, "--record", "rec.json", "--full") == 2
    assert run("passed", "--record", "full.json", "--status", 0) == 2
    assert run("except", "--record", "full.json", "--issue", 7, "t.py::a") == 2
    assert not (gh.work / "rec.json").exists() and record(gh, "full.json") == before
    assert gate_lines(gh, 1) == gate_lines(gh, 2) == []
