"""land.py against real git repositories, with gh replaced by a recording fake."""

import getpass
import json
import os
import socket
import subprocess
import sys
import time

import pytest

import land
import pr_state

REAL_STATE = pr_state.state

OVERLAY = """---
repo: me/proj
integration_branch: dev
remote: origin
landing_lock: false
gate_task: true
design_entry: README.md
---
"""


def git(cwd, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd,
                          check=True, capture_output=True, text=True).stdout.strip()


def commit(cwd, name, text, msg=None):
    (cwd / name).write_text(text)
    git(cwd, "add", name)
    git(cwd, "commit", "-qm", msg or f"{name}={text}")
    return git(cwd, "rev-parse", "HEAD")


class Repo:
    """A bare 'GitHub' remote and a clone; `pr` publishes a head as refs/pull/7/head."""

    def __init__(self, tmp_path):
        self.remote, self.work = tmp_path / "remote.git", tmp_path / "work"
        git(tmp_path, "init", "-q", "--bare", "-b", "dev", str(self.remote))
        git(tmp_path, "clone", "-q", str(self.remote), str(self.work))
        git(self.work, "checkout", "-q", "-b", "dev")
        self.base = commit(self.work, "f", "a")
        git(self.work, "push", "-q", "origin", "dev")
        (self.work / ".claude").mkdir()
        (self.work / ".claude" / "agent-team.md").write_text(OVERLAY)
        (self.work / "msg").write_text("What the task did.\n")

    def pr(self, head):
        git(self.work, "push", "-q", "-f", "origin", f"{head}:refs/pull/7/head")

    def land_on_tip(self, *changes):
        """Move the remote's dev past the PR's base, as if other PRs landed."""
        git(self.work, "checkout", "-q", "-B", "tip", "origin/dev")
        for name, text in changes:
            sha = commit(self.work, name, text, f"landed {name}={text}")
        git(self.work, "push", "-q", "origin", "tip:dev")
        return sha


@pytest.fixture
def repo(tmp_path, monkeypatch):
    r = Repo(tmp_path)
    monkeypatch.chdir(r.work)
    monkeypatch.setattr(land.time, "sleep", lambda s: None)
    return r


@pytest.fixture
def fake_gh(monkeypatch):
    class Fake:
        holds, base, polls, calls = [], "dev", ["pending", "merged"], []
        pulls = [{"mergeable": True}]  # successive reads of the PR; the last one repeats
        head = None
        claims = ["Claimed: branch task-7."]  # the comments on every issue a PR delivers

        def __call__(self, args, check=True):
            self.calls.append(args)
            if args[:2] == ["pr", "view"]:
                return json.dumps({"title": "Add the thing"})
            if args[:2] == ["pr", "list"]:  # no PR closed unmerged
                return "[]"
            if args[:2] == ["issue", "view"]:
                return json.dumps({"labels": [], "comments": [
                    {"authorAssociation": "OWNER", "body": b} for b in self.claims]})
            if args[:2] == ["issue", "list"]:  # no open auto umbrella
                return "[]"
            if args == ["api", "repos/me/proj/pulls/7"]:
                return json.dumps(self.pulls.pop(0) if len(self.pulls) > 1 else self.pulls[0])
            if args[:3] == ["api", "-X", "PUT"]:
                return json.dumps({"status": "pending", "details": {"uuid": "u-1"}})
            if args[0] == "api" and args[1].endswith("/merge-async/u-1"):
                return json.dumps({"status": self.polls.pop(0)})
            raise AssertionError(args)

        def puts(self):
            return [c for c in self.calls if c[:3] == ["api", "-X", "PUT"]]

    fake = Fake()
    monkeypatch.setattr(pr_state, "gh", fake)
    monkeypatch.setattr(pr_state, "state", lambda n, repo=None, equivalent=None: {
        "holds": fake.holds, "base": fake.base, "head": fake.head})
    return fake


def run(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["land.py", "7", "--message-file", "msg", *args])
    with pytest.raises(SystemExit) as e:
        land.main()
    return e.value.code


def branch_with(repo, *changes, start=None):
    git(repo.work, "checkout", "-q", "-B", "task", start or repo.base)
    for name, text in changes:
        head = commit(repo.work, name, text)
    repo.pr(head)
    return head


def test_a_clean_land_squashes_the_reviewed_sha_with_a_numbered_title(repo, fake_gh, monkeypatch):
    fake_gh.head = branch_with(repo, ("g", "new"))
    assert run(monkeypatch) == 0
    (put,) = fake_gh.puts()
    assert f"sha={fake_gh.head}" in put and "merge_method=squash" in put
    assert "merge_action=direct_merge" in put and "commit_message=@msg" in put
    assert "commit_title=Add the thing (#7)" in put
    assert fake_gh.polls == []


def test_a_moved_tip_that_changes_the_tree_is_refused(repo, fake_gh, monkeypatch):
    fake_gh.head = branch_with(repo, ("g", "new"))
    repo.land_on_tip(("h", "other"))
    assert run(monkeypatch) == 4
    assert fake_gh.puts() == []


def test_a_moved_tip_that_conflicts_is_refused(repo, fake_gh, monkeypatch):
    fake_gh.head = branch_with(repo, ("f", "mine"))
    repo.land_on_tip(("f", "theirs"))
    assert run(monkeypatch) == 4
    assert fake_gh.puts() == []


def test_a_stacked_child_is_checked_by_the_merge_github_does_not_a_merge_base(
        repo, fake_gh, monkeypatch):
    parent = branch_with(repo, ("f", "b"))
    fake_gh.head = branch_with(repo, ("f", "c"), start=parent)
    repo.land_on_tip(("f", "b"))  # the parent, landed squashed: same tree, new commit
    assert run(monkeypatch) == 4  # GitHub's merge conflicts, and ignores any merge base
    assert run(monkeypatch, "--merge-base", parent) == 4
    assert fake_gh.puts() == []


def test_a_gated_batch_tree_lands_where_the_reviewed_tree_would_not(repo, fake_gh, monkeypatch):
    fake_gh.head = branch_with(repo, ("g", "new"))
    tip = repo.land_on_tip(("h", "other"))  # the batch's PR below, already landed
    git(repo.work, "checkout", "-q", "--detach", tip)
    git(repo.work, "merge", "-q", "--no-edit", fake_gh.head)
    batch_tree = git(repo.work, "rev-parse", "HEAD^{tree}")
    assert run(monkeypatch, "--expect-tree", fake_gh.head + "^{tree}") == 4
    assert run(monkeypatch, "--expect-tree", batch_tree) == 0


def test_a_hold_or_a_foreign_base_stops_before_any_git_or_merge(repo, fake_gh, monkeypatch):
    fake_gh.holds = ["need human on the PR"]
    assert run(monkeypatch) == 3
    fake_gh.holds, fake_gh.base = [], "task-3"
    assert run(monkeypatch) == 3
    assert fake_gh.calls == []


def test_a_failed_merge_exits_nonzero(repo, fake_gh, monkeypatch):
    fake_gh.head = branch_with(repo, ("g", "new"))
    fake_gh.polls = ["pending", "failed"]
    assert run(monkeypatch) == 5


def test_the_merge_waits_until_github_has_computed_mergeability(repo, fake_gh, monkeypatch):
    fake_gh.head = branch_with(repo, ("g", "new"))
    fake_gh.pulls = [{"mergeable": None}, {"mergeable": None}, {"mergeable": True}]
    assert run(monkeypatch) == 0
    api = [c for c in fake_gh.calls if c[0] == "api"]
    (put,) = fake_gh.puts()
    assert api[:4] == [["api", "repos/me/proj/pulls/7"]] * 3 + [put]


def test_mergeability_never_computed_sends_no_merge(repo, fake_gh, monkeypatch):
    fake_gh.head = branch_with(repo, ("g", "new"))
    fake_gh.pulls = [{"mergeable": None}]
    clock = [0]
    monkeypatch.setattr(land.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(land.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    assert run(monkeypatch) == 5
    assert fake_gh.puts() == [] and clock[0] > land.TIMEOUT


@pytest.mark.parametrize("done, code, took", [(3, 0, 3), (None, 5, land.TIMEOUT + 1)],
                         ids=["merged", "never merged"])
def test_a_merge_is_seen_within_a_second_and_still_given_the_whole_timeout(
        repo, fake_gh, monkeypatch, done, code, took):
    """GitHub computes mergeability after 1 s, and reports the merge at `done` s."""
    fake_gh.head = branch_with(repo, ("g", "new"))
    clock = [0]
    monkeypatch.setattr(land.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(land.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s))

    def github(args, check=True):
        if args == ["api", "repos/me/proj/pulls/7"]:
            return json.dumps({"mergeable": True if clock[0] >= 1 else None})
        if args[-1].endswith("/merge-async/u-1"):
            return json.dumps({"status": "merged" if done and clock[0] >= done else "pending",
                               "details": {"uuid": "u-1"}})
        return fake_gh(args, check)

    monkeypatch.setattr(pr_state, "gh", github)
    assert run(monkeypatch) == code
    assert took <= clock[0] <= took + 1


@pytest.mark.parametrize("merged, at_head, code", [
    (True, True, 0), (True, False, 5), (False, True, 5)])
def test_a_failed_merge_github_completed_at_the_sha_sent_exits_zero(
        repo, fake_gh, monkeypatch, merged, at_head, code):
    fake_gh.head = branch_with(repo, ("g", "new"))
    fake_gh.polls = ["failed"]
    fake_gh.pulls = [{"mergeable": True}, {"mergeable": None, "merged": merged,
                                           "head": {"sha": fake_gh.head if at_head else repo.base}}]
    assert run(monkeypatch) == code
    assert len(fake_gh.puts()) == 1


def test_a_poll_gh_fails_on_is_retried_after_github_accepted_the_merge(repo, fake_gh, monkeypatch):
    fake_gh.head = branch_with(repo, ("g", "new"))
    failures = [True]

    def flaky(args, check=True):
        if args[1].endswith("/merge-async/u-1") and failures:
            failures.pop()
            if check:
                raise SystemExit("gh api failed: HTTP 502")
            return ""
        return fake_gh(args, check)

    monkeypatch.setattr(pr_state, "gh", flaky)
    assert run(monkeypatch) == 0
    assert fake_gh.polls == []


def test_the_overlay_path_is_not_an_option(repo, fake_gh, monkeypatch, capsys):
    fake_gh.head = branch_with(repo, ("g", "new"))
    assert run(monkeypatch, "--overlay", ".claude/agent-team.md") == 2
    assert "unrecognized arguments: --overlay" in capsys.readouterr().err
    assert fake_gh.puts() == []


def test_a_rebased_child_lands_on_its_old_approval_only_if_its_content_is_unchanged(
        repo, fake_gh, monkeypatch):
    parent = branch_with(repo, ("f", "b"))
    approved = branch_with(repo, ("g", "c"), start=parent)
    batch_tree = approved + "^{tree}"  # the tip was the batch's base: merging is a fast-forward
    tip = repo.land_on_tip(("f", "b"))  # the parent, landed squashed
    pr = {"number": 7, "state": "OPEN", "body": "Closes #7", "baseRefName": "dev", "labels": [],
          "headRefName": "task-7", "isCrossRepository": False,
          "reviews": [], "closingIssuesReferences": [], "title": "Add the thing",
          "comments": [{"createdAt": "2026-01-02T00:00:00Z", "author": {"login": "rev"},
                        "authorAssociation": "OWNER", "body": f"APPROVE @ {approved[:7]}."}]}
    monkeypatch.setattr(pr_state, "state", REAL_STATE)
    monkeypatch.setattr(pr_state, "gh", lambda args, check=True: json.dumps(pr) if args[:2] == [
        "pr", "view"] else fake_gh(args, check))
    land_args = ("--expect-tree", batch_tree, "--merge-base", parent)

    # GitHub rebased the linked child onto the squash commit: new head, new content.
    pr["headRefOid"] = branch_with(repo, ("g", "c"), ("h", "x"), start=tip)
    pr["commits"] = [{"committedDate": "2026-01-03T00:00:00Z", "oid": pr["headRefOid"]}]
    assert run(monkeypatch, *land_args) == 3
    # Nor does a gated tree that is the changed head's own: the approved sha must land as it too.
    assert run(monkeypatch, "--expect-tree", pr["headRefOid"] + "^{tree}", "--merge-base", parent) == 3
    assert fake_gh.puts() == []

    # The same rebase with the content unchanged lands, at the head it checked.
    pr["headRefOid"] = branch_with(repo, ("g", "c"), start=tip)
    pr["commits"] = [{"committedDate": "2026-01-03T00:00:00Z", "oid": pr["headRefOid"]}]
    assert run(monkeypatch, *land_args) == 0
    assert f"sha={pr['headRefOid']}" in fake_gh.puts()[0]


@pytest.mark.parametrize("labels, merged", [(["land as merge"], True), ([], False)])
def test_a_pr_labeled_land_as_merge_lands_as_a_merge_whose_second_parent_is_its_head(
        repo, fake_gh, monkeypatch, labels, merged):
    fake_gh.head = branch_with(repo, ("g", "new"))

    def github(args, check=True):
        """The PR carries `labels`; a PUT lands the sha the way its merge_method asks."""
        if args[:2] == ["pr", "view"]:
            return json.dumps({"title": "Add the thing", "labels": [{"name": n} for n in labels]})
        if args[:3] != ["api", "-X", "PUT"]:
            return fake_gh(args, check)
        sha = next(a[4:] for a in args if a.startswith("sha="))
        git(repo.work, "checkout", "-q", "-B", "landed", "origin/dev")
        if "merge_method=merge" in args:
            git(repo.work, "merge", "-q", "--no-ff", "-m", "landed", sha)
        else:
            assert "merge_method=squash" in args
            git(repo.work, "merge", "-q", "--squash", sha)
            git(repo.work, "commit", "-qm", "landed")
        git(repo.work, "push", "-q", "origin", "landed:dev")
        return json.dumps({"status": "merged"})

    monkeypatch.setattr(pr_state, "gh", github)
    assert run(monkeypatch) == 0
    parents = git(repo.work, "log", "-1", "--format=%P", "origin/dev").split()
    assert parents == ([repo.base, fake_gh.head] if merged else [repo.base])
    assert git(repo.work, "rev-parse", "origin/dev^{tree}") == git(
        repo.work, "rev-parse", fake_gh.head + "^{tree}")


def test_the_prefixed_merge_label_lands_as_a_merge_too(repo, fake_gh, monkeypatch):
    test_a_pr_labeled_land_as_merge_lands_as_a_merge_whose_second_parent_is_its_head(
        repo, fake_gh, monkeypatch, ["agent-team/land-as-merge"], True)


def test_a_rebased_child_cut_before_its_parents_last_round_lands_given_the_parents_head(
        repo, fake_gh, monkeypatch):
    round1 = branch_with(repo, ("g", "1"))
    parent = branch_with(repo, ("g", "2"), start=round1)
    approved = branch_with(repo, ("h", "1"), start=round1)
    tip = repo.land_on_tip(("g", "2"))  # the parent's last round, landed squashed
    pr = {"number": 7, "state": "OPEN", "body": "Closes #7", "baseRefName": "dev", "labels": [],
          "headRefName": "task-7", "isCrossRepository": False,
          "reviews": [], "closingIssuesReferences": [], "title": "Add the thing",
          "comments": [{"createdAt": "2026-01-02T00:00:00Z", "author": {"login": "rev"},
                        "authorAssociation": "OWNER", "body": f"APPROVE @ {approved[:7]}."}]}
    pr["headRefOid"] = branch_with(repo, ("h", "1"), start=tip)  # GitHub's rebase
    pr["commits"] = [{"committedDate": "2026-01-03T00:00:00Z", "oid": pr["headRefOid"]}]
    monkeypatch.setattr(pr_state, "state", REAL_STATE)
    monkeypatch.setattr(pr_state, "gh", lambda args, check=True: json.dumps(pr) if args[:2] == [
        "pr", "view"] else fake_gh(args, check))
    # Based on the parent's head itself, the approved sha would undo the parent's last round.
    assert run(monkeypatch, "--expect-tree", pr["headRefOid"] + "^{tree}", "--merge-base", parent) == 0
    assert f"sha={pr['headRefOid']}" in fake_gh.puts()[0]


def test_a_base_update_lands_on_its_parents_approval_only_with_the_gated_tree(
        repo, fake_gh, monkeypatch):
    approved = branch_with(repo, ("g", "1"), ("h", "1"))
    tip = repo.land_on_tip(("g", "2"))  # GitHub's merge of `approved` conflicts
    gated = branch_with(repo, ("h", "1"), start=tip)  # the batch resolved it: g=2, h=1
    pr = {"number": 7, "state": "OPEN", "body": "Closes #7", "baseRefName": "dev", "labels": [],
          "headRefName": "task-7", "isCrossRepository": False,
          "reviews": [], "closingIssuesReferences": [], "title": "Add the thing",
          "comments": [{"createdAt": "2026-01-02T00:00:00Z", "author": {"login": "rev"},
                        "authorAssociation": "OWNER", "body": f"APPROVE @ {approved[:7]}."}]}
    monkeypatch.setattr(pr_state, "state", REAL_STATE)
    monkeypatch.setattr(pr_state, "gh", lambda args, check=True: json.dumps(pr) if args[:2] == [
        "pr", "view"] else fake_gh(args, check))

    def push(tree, *parents):
        head = git(repo.work, "commit-tree", tree, *[a for p in parents for a in ("-p", p)],
                   "-m", "Merge dev")
        repo.pr(head)
        pr["headRefOid"] = head
        pr["commits"] = [{"committedDate": "2026-01-03T00:00:00Z", "oid": head}]

    push(gated + "^{tree}", tip, approved)  # parents the wrong way round
    assert run(monkeypatch, "--expect-tree", gated + "^{tree}") == 3
    push(approved + "^{tree}", approved, tip)  # a tree other than the gated one
    assert run(monkeypatch, "--expect-tree", gated + "^{tree}") == 3
    assert fake_gh.puts() == []
    push(gated + "^{tree}", approved, tip)
    assert run(monkeypatch, "--expect-tree", gated + "^{tree}") == 0
    assert f"sha={pr['headRefOid']}" in fake_gh.puts()[0]


def test_an_approved_pr_no_claim_names_is_held_and_sends_no_merge(repo, fake_gh, monkeypatch, capsys):
    head = branch_with(repo, ("g", "new"))
    pr = {"number": 7, "state": "OPEN", "body": "Closes #7", "baseRefName": "dev", "labels": [],
          "headRefName": "task-7", "isCrossRepository": False, "reviews": [],
          "closingIssuesReferences": [], "title": "Add the thing", "headRefOid": head,
          "commits": [{"committedDate": "2026-01-03T00:00:00Z", "oid": head}],
          "comments": [{"createdAt": "2026-01-04T00:00:00Z", "author": {"login": "rev"},
                        "authorAssociation": "OWNER", "body": f"APPROVE @ {head[:7]}."}]}
    monkeypatch.setattr(pr_state, "state", REAL_STATE)
    monkeypatch.setattr(pr_state, "gh", lambda args, check=True: json.dumps(pr) if args[:2] == [
        "pr", "view"] else fake_gh(args, check))
    fake_gh.claims = ["Claimed: branch task-9."]
    assert run(monkeypatch) == 3
    assert "not agent-team's: no claim on #7 names branch task-7" in capsys.readouterr().out
    assert fake_gh.puts() == []
    fake_gh.claims = ["Claimed: branch task-7."]
    assert run(monkeypatch) == 0
    assert len(fake_gh.puts()) == 1


def test_a_fetch_after_the_tip_fetch_does_not_change_the_tip(repo, fake_gh, monkeypatch):
    fake_gh.head = branch_with(repo, ("g", "new"))
    git(repo.work, "checkout", "-q", "-B", "other", repo.base)
    other = commit(repo.work, "h", "other")
    git(repo.work, "push", "-q", "origin", "other")
    real = land.git

    def git_then_fetch_other(*args):
        """Another command in the same worktree fetches right after each of land.py's fetches."""
        out = real(*args)
        if args[0] == "fetch":
            real("fetch", "-q", "origin", "refs/heads/other")
        return out

    monkeypatch.setattr(land, "git", git_then_fetch_other)
    assert land.fetch_tip("origin", "dev", 7) == repo.base
    assert real("rev-parse", "FETCH_HEAD")[1] == other
    assert run(monkeypatch) == 0


def busy_refs(repo):
    """Lock the refs every call once fetched into, as git does while another call's fetch writes one."""
    refs = repo.work / ".git" / "refs" / "agent-team"
    refs.mkdir(parents=True, exist_ok=True)
    for name in ("tip", "lock"):
        (refs / f"{name}.lock").touch()


def test_a_landing_shares_no_local_ref_with_another_call_in_the_clone(
        repo, other, fake_gh, monkeypatch):
    fake_gh.head = branch_with(repo, ("g", "new"))
    mine, _ = land.lock_take(KEYS, [7])
    busy_refs(repo)
    assert run(monkeypatch, "--lock", mine) == 0
    assert lock_at(repo) == mine
    assert git(repo.work, "for-each-ref", "refs/agent-team") == ""


def test_the_tip_fetch_leaves_the_remote_tracking_branch_alone(repo, fake_gh, monkeypatch):
    """A concurrent plain `git fetch` holds that ref's lock; land.py writing it too fails."""
    fake_gh.head = branch_with(repo, ("h", "pr"))
    tip = repo.land_on_tip(("g", "new"))
    git(repo.work, "update-ref", "refs/remotes/origin/dev", repo.base)
    assert land.fetch_tip("origin", "dev", 7) == tip
    assert git(repo.work, "rev-parse", "refs/remotes/origin/dev") == repo.base


def test_ref_resolves_every_key_through_the_named_revision(repo, fake_gh, monkeypatch):
    blob = subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=repo.work, input=OVERLAY,
                          capture_output=True, text=True, check=True).stdout.strip()
    mktree = lambda entry: subprocess.run(["git", "mktree"], cwd=repo.work, input=entry,
                                          capture_output=True, text=True, check=True).stdout.strip()
    claude = mktree(f"100644 blob {blob}\tagent-team.md\n")
    tree = mktree(f"040000 tree {claude}\t.claude\n")
    line = git(repo.work, "commit-tree", tree, "-m", "the line's overlay")
    (repo.work / ".claude" / "agent-team.md").write_text(OVERLAY.replace("dev", "other"))
    fake_gh.head = branch_with(repo, ("g", "new"))
    assert run(monkeypatch) == 3  # the checkout's overlay lands on `other`
    assert fake_gh.puts() == []
    assert run(monkeypatch, "--ref", line) == 0
    assert len(fake_gh.puts()) == 1


def test_an_approved_spike_pr_is_closed_unmerged_and_a_held_one_is_not(
        repo, fake_gh, monkeypatch, capsys):
    fake_gh.head = branch_with(repo, ("f", "mine"))
    repo.land_on_tip(("f", "theirs"))  # nothing lands, so a conflict with the tip does not matter
    calls = []

    def github(args, check=True):
        calls.append(args[:2])
        if args[:2] == ["pr", "view"]:
            return json.dumps({"title": "Measure it", "labels": [{"name": "agent-team/spike"}]})
        if args[:2] == ["pr", "close"]:
            assert args[2:] == ["7", "-R", "me/proj"]
            return ""
        return fake_gh(args, check)

    monkeypatch.setattr(pr_state, "gh", github)
    fake_gh.holds = ["agent-team/need-human on the PR"]
    assert run(monkeypatch) == 3
    assert calls == [] and capsys.readouterr().out.startswith("hold:")
    fake_gh.holds = []
    assert run(monkeypatch) == 0
    assert calls == [["pr", "view"], ["pr", "close"]]
    assert json.loads(capsys.readouterr().out) == {"status": "closed", "head": fake_gh.head}


LOCK_OVERLAY = OVERLAY.replace("landing_lock: false", "landing_lock: lock")
KEYS = {"remote": "origin", "landing_lock": "lock", "landing_lock_hours": "2"}


@pytest.fixture
def other(repo, tmp_path, monkeypatch):
    """The landing lock set in `repo`'s clone; returns a second clone of the same remote."""
    for k in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{k}_NAME", "t")
        monkeypatch.setenv(f"GIT_{k}_EMAIL", "t@t")
    (repo.work / ".claude" / "agent-team.md").write_text(LOCK_OVERLAY)
    git(tmp_path, "clone", "-q", str(repo.remote), str(tmp_path / "other"))
    return tmp_path / "other"


def elsewhere(path, fn, *args):
    """`fn(*args)` run from `path`, as another run in another clone would."""
    here = os.getcwd()
    os.chdir(path)
    try:
        return fn(*args)
    finally:
        os.chdir(here)


def lock_at(repo):
    return git(repo.work, "ls-remote", str(repo.remote), "refs/heads/lock").split("\t")[0] or None


def ago(hours):
    """A GIT_COMMITTER_DATE `hours` before now."""
    return f"@{int(time.time() - hours * 3600)} +0000"


def spy_release(monkeypatch):
    """Record each (sha, accepted) land.main's lock release returns."""
    real, released = land.lock_release, []

    def release(keys, sha):
        released.append((sha, real(keys, sha)))
        return released[-1][1]

    monkeypatch.setattr(land, "lock_release", release)
    return released


def test_a_held_lock_refuses_a_landing_from_another_clone_until_it_is_released(
        repo, other, fake_gh, monkeypatch, capsys):
    fake_gh.head = branch_with(repo, ("g", "new"))
    held, took = elsewhere(other, land.lock_take, KEYS, [5, 6])
    assert took and lock_at(repo) == held
    refs = git(repo.work, "ls-remote", str(repo.remote))
    assert run(monkeypatch) == 6
    out = capsys.readouterr().out
    holder = f"{getpass.getuser()}@{socket.gethostname()}:{other.resolve()} landing #5 #6"
    assert f"landing lock lock ({held[:12]}) is held by {holder} since " in out
    assert out.rstrip().endswith(" min)") and time.strftime("%Y-%m-%d", time.gmtime()) in out
    assert git(repo.work, "ls-remote", str(repo.remote)) == refs and fake_gh.puts() == []
    assert elsewhere(other, land.lock_release, KEYS, held) is True
    assert run(monkeypatch) == 0
    assert len(fake_gh.puts()) == 1 and lock_at(repo) is None


def test_two_lock_takes_in_one_second_build_different_commits(repo, other, monkeypatch):
    for k in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{k}_DATE", ago(0))
    first, _ = land.lock_take(KEYS, [7])
    assert land.lock_release(KEYS, first)
    second, _ = land.lock_take(KEYS, [7])
    assert second != first and lock_at(repo) == second
    assert git(repo.work, "log", "-1", "--format=%cd", first) == git(
        repo.work, "log", "-1", "--format=%cd", second)


@pytest.mark.parametrize("case, code", [("lands", 0), ("held", 3), ("tree", 4), ("fails", 5)])
def test_no_lock_is_left_after_a_landing_or_any_of_its_failure_exits(
        repo, other, fake_gh, monkeypatch, case, code):
    fake_gh.head = branch_with(repo, ("g", "new"))
    if case == "held":
        fake_gh.holds = ["need human on the PR"]
    if case == "tree":
        repo.land_on_tip(("h", "other"))
    if case == "fails":
        fake_gh.polls = ["pending", "failed"]
    released = spy_release(monkeypatch)
    assert run(monkeypatch) == code
    assert lock_at(repo) is None
    # A hold stops before the lock is taken; every later exit took it and released it.
    assert [ok for _, ok in released] == ([] if case == "held" else [True])


def test_a_landing_given_its_runs_lock_leaves_it_and_takes_a_fresh_one_once_it_is_gone(
        repo, other, fake_gh, monkeypatch):
    fake_gh.head = branch_with(repo, ("g", "new"))
    mine, _ = land.lock_take(KEYS, [7, 8])
    release = land.lock_release
    released = spy_release(monkeypatch)
    assert run(monkeypatch, "--lock", mine) == 0
    assert lock_at(repo) == mine and released == []
    assert release(KEYS, mine)
    fake_gh.polls = ["merged"]
    assert run(monkeypatch, "--lock", mine) == 0
    assert lock_at(repo) is None
    (fresh, ok), = released
    assert ok and fresh != mine


@pytest.mark.parametrize("reuse", [True, False])
def test_a_spike_closed_while_a_lock_is_held_exits_0_and_leaves_the_lock(
        repo, other, fake_gh, monkeypatch, reuse):
    fake_gh.head = branch_with(repo, ("f", "mine"))
    mine, _ = elsewhere(other, land.lock_take, KEYS, [7])

    def github(args, check=True):
        if args[:2] == ["pr", "view"]:
            return json.dumps({"title": "Measure it", "labels": [{"name": "agent-team/spike"}]})
        if args[:2] == ["pr", "close"]:
            return ""
        return fake_gh(args, check)

    monkeypatch.setattr(pr_state, "gh", github)
    assert run(monkeypatch, *(["--lock", mine] if reuse else [])) == 0
    assert lock_at(repo) == mine


def test_a_landing_takes_and_frees_the_default_lock_when_the_overlay_names_none(
        repo, fake_gh, monkeypatch):
    (repo.work / ".claude" / "agent-team.md").write_text(OVERLAY.replace("landing_lock: false\n", ""))
    fake_gh.head = branch_with(repo, ("g", "new"))
    real, taken = land.lock_take, []
    monkeypatch.setattr(land, "lock_take", lambda keys, *a: taken.append(keys["landing_lock"]) or real(keys, *a))
    assert run(monkeypatch) == 0
    assert taken == ["agent-team-lock/dev"]
    assert "agent-team-lock" not in git(repo.work, "ls-remote", str(repo.remote))


def test_gate_targeted_alone_turns_the_short_window_on(repo, monkeypatch):
    text = OVERLAY.replace("landing_lock: false\n", "gate_targeted: pytest\n")
    (repo.work / ".claude" / "agent-team.md").write_text(text)
    assert land.short_window(land.overlay.load()[0])


@pytest.mark.parametrize("stale", [False, True])
def test_a_remote_that_refuses_the_lock_branch_exits_2_and_blames_no_other_run(
        repo, other, monkeypatch, capsys, stale):
    if stale:  # the remote let a lock in, then refuses to move or delete it
        with monkeypatch.context() as m:
            m.setenv("GIT_COMMITTER_DATE", ago(3))
            old, _ = elsewhere(other, land.lock_take, KEYS, [7])
        git(repo.remote, "config", "receive.denyNonFastForwards", "true")
        git(repo.remote, "config", "receive.denyDeletes", "true")
        assert not elsewhere(other, land.lock_release, KEYS, old)
        assert "refuses to delete it" in capsys.readouterr().err
    else:  # a branch named as the lock's directory blocks it
        git(repo.work, "push", "-q", str(repo.remote), f"{repo.base}:refs/heads/dir")
    keys = KEYS if stale else {**KEYS, "landing_lock": "dir/lock"}
    with pytest.raises(SystemExit) as e:
        land.lock_take(keys, [8])
    out = capsys.readouterr().out
    assert e.value.code == 2 and "no other run holds it" in out and "landing_lock" in out


def test_a_lock_push_whose_answer_was_lost_is_this_runs_lock(repo, monkeypatch):
    real = land.git
    monkeypatch.setattr(land, "git", lambda *a: (128, "connection reset") if a[0] == "push" and not real(*a)[0]
                        else real(*a))
    sha, took = land.lock_take(KEYS, [7])
    assert took and lock_at(repo) == sha


def test_with_landing_lock_false_no_lock_is_taken_and_no_remote_ref_moves(
        repo, fake_gh, monkeypatch):
    fake_gh.head = branch_with(repo, ("g", "new"))
    refs = git(repo.work, "ls-remote", str(repo.remote))
    real, calls = land.git, []
    monkeypatch.setattr(land, "git", lambda *a: calls.append(a) or real(*a))
    assert land.lock_take({"remote": "origin", "landing_lock_hours": "2"}, [7]) == (None, False)
    assert calls == []
    assert run(monkeypatch) == 0
    assert git(repo.work, "ls-remote", str(repo.remote)) == refs
    assert not [c for c in calls if c[0] in ("push", "commit-tree", "ls-remote")]
    assert not [c for c in calls if any("lock" in str(x) for x in c)]


def test_a_lock_older_than_landing_lock_hours_is_taken_over_and_a_younger_one_is_not(
        repo, other, fake_gh, monkeypatch, capsys):
    fake_gh.head = branch_with(repo, ("g", "new"))
    monkeypatch.setenv("GIT_COMMITTER_DATE", ago(1))
    young, _ = elsewhere(other, land.lock_take, KEYS, [5])
    monkeypatch.delenv("GIT_COMMITTER_DATE")
    assert run(monkeypatch) == 6
    assert lock_at(repo) == young and fake_gh.puts() == []
    assert elsewhere(other, land.lock_release, KEYS, young)

    monkeypatch.setenv("GIT_COMMITTER_DATE", ago(3))
    old, _ = elsewhere(other, land.lock_take, KEYS, [5])
    monkeypatch.delenv("GIT_COMMITTER_DATE")
    (repo.work / ".claude" / "agent-team.md").write_text(
        LOCK_OVERLAY.replace("landing_lock: lock", "landing_lock: lock\nlanding_lock_hours: 4"))
    assert run(monkeypatch) == 6  # three hours is young under a four-hour limit
    assert lock_at(repo) == old
    capsys.readouterr()
    (repo.work / ".claude" / "agent-team.md").write_text(LOCK_OVERLAY)
    released = spy_release(monkeypatch)
    assert run(monkeypatch) == 0
    assert f"taking over the stale landing lock lock ({old[:12]})" in capsys.readouterr().err
    assert len(fake_gh.puts()) == 1 and lock_at(repo) is None
    assert [ok for _, ok in released] == [True] and released[0][0] != old


@pytest.mark.parametrize("parent", [False, True])
def test_a_lock_branch_that_is_no_landing_lock_exits_2_and_is_left_alone(
        repo, other, fake_gh, monkeypatch, capsys, parent):
    fake_gh.head = branch_with(repo, ("g", "new"))
    if parent:  # a lock's subject on a commit with a parent
        tree = git(repo.work, "rev-parse", "HEAD^{tree}")
        stranger = git(repo.work, "commit-tree", tree, "-p", repo.base, "-m", "landing lock: me")
    else:  # the integration branch's first commit: parentless, another subject
        stranger = repo.base
    git(repo.work, "push", "-q", "origin", f"{stranger}:refs/heads/lock")
    monkeypatch.setenv("GIT_COMMITTER_DATE", ago(3))  # old enough to take over, were it a lock
    assert run(monkeypatch) == 2
    assert "lock on origin is not a landing lock" in capsys.readouterr().out
    assert lock_at(repo) == stranger and fake_gh.puts() == []


def test_a_run_whose_lock_was_taken_over_releases_nothing_and_keeps_its_exit_code(
        repo, other, fake_gh, monkeypatch, capsys):
    fake_gh.head = branch_with(repo, ("g", "new"))
    monkeypatch.setenv("GIT_COMMITTER_DATE", ago(3))  # this run's own lock is stale from the start
    taken = []

    def github(args, check=True):
        if args[:3] == ["api", "-X", "PUT"]:  # mid-landing, another run takes the stale lock over
            monkeypatch.delenv("GIT_COMMITTER_DATE")
            taken.append(elsewhere(other, land.lock_take, KEYS, [9]))
        return fake_gh(args, check)

    monkeypatch.setattr(pr_state, "gh", github)
    released = spy_release(monkeypatch)
    assert run(monkeypatch) == 0
    (new, took), = taken
    assert took and lock_at(repo) == new
    assert [ok for _, ok in released] == [False]
    assert "(stale info)" in capsys.readouterr().err  # git's reason, from its stderr


def test_a_take_that_read_no_lock_is_refused_by_its_lease_when_another_clone_holds_one(
        repo, other, fake_gh, monkeypatch, capsys):
    fake_gh.head = branch_with(repo, ("g", "new"))
    theirs, _ = elsewhere(other, land.lock_take, KEYS, [5])
    real, reads = land.lock_read, []

    def read(keys):  # the first read misses the lock, as if the other take landed just after it
        reads.append(keys)
        return None if len(reads) == 1 else real(keys)

    monkeypatch.setattr(land, "lock_read", read)
    assert run(monkeypatch) == 6
    assert f"landing lock lock ({theirs[:12]}) is held by " in capsys.readouterr().out
    assert lock_at(repo) == theirs and fake_gh.puts() == []


@pytest.mark.parametrize("changes, code, says", [
    (1, 6, "landing lock lock ({new}) is held by {holder} landing #9 since "),
    (99, 4, "fetch failed: ")], ids=["once", "at every try"])
def test_a_lock_that_changes_hands_between_the_fetch_and_the_ls_remote_is_fetched_again(
        repo, other, monkeypatch, capsys, changes, code, says):
    locks = [elsewhere(other, land.lock_take, KEYS, [5])[0]]
    real, calls = land.git, []

    def racing(*args):
        calls.append(args[0])
        if calls.count("fetch") <= changes:
            monkeypatch.setattr(land, "git", real)  # the other run's own calls meet no race
            if args[0] == "fetch":
                assert elsewhere(other, land.lock_release, KEYS, locks[-1])
            if args[0] == "ls-remote":
                locks.append(elsewhere(other, land.lock_take, KEYS, [9])[0])
            monkeypatch.setattr(land, "git", racing)
        return real(*args)

    monkeypatch.setattr(land, "git", racing)
    with pytest.raises(SystemExit) as e:
        land.lock_take(KEYS, [7])
    assert e.value.code == code
    holder = f"{getpass.getuser()}@{socket.gethostname()}:{other.resolve()}"
    assert says.format(new=locks[-1][:12], holder=holder) in capsys.readouterr().out
    assert lock_at(repo) == locks[-1] and "push" not in calls


def test_a_lock_on_a_remote_that_cannot_be_read_exits_4(repo, other, monkeypatch, capsys):
    repo.remote.rename(repo.remote.with_name("gone.git"))
    with pytest.raises(SystemExit) as e:
        land.lock_take(KEYS, [7])
    assert e.value.code == 4 and capsys.readouterr().out.startswith("fetch failed: ")


SHORT_OVERLAY = LOCK_OVERLAY.replace(
    "gate_task: true\n", "gate_task: true\ngate_targeted: pytest\ngate_base_update: true\n")
ONE_KEY_OFF = [SHORT_OVERLAY.replace("landing_lock: lock", "landing_lock: false"),
                 SHORT_OVERLAY.replace("gate_base_update: true", "gate_base_update: false")]


@pytest.fixture
def short(repo, other, fake_gh, monkeypatch):
    """The short window on, #7 approved on an unmoved tip; `labels` are #7's, `paused` the open pauses."""
    (repo.work / ".claude" / "agent-team.md").write_text(SHORT_OVERLAY)
    fake_gh.head = branch_with(repo, ("g", "new"))
    fake_gh.labels, fake_gh.paused = [], []

    def github(args, check=True):
        if args[:2] == ["issue", "list"] and "agent-team/stop-landing" in args:
            fake_gh.calls.append(args)
            return json.dumps([{"number": n} for n in fake_gh.paused])
        if args[:2] == ["pr", "view"]:
            return json.dumps({"title": "Add it", "labels": [{"name": n} for n in fake_gh.labels]})
        if args[:2] == ["pr", "close"]:
            fake_gh.calls.append(args)
            return ""
        return fake_gh(args, check)

    monkeypatch.setattr(pr_state, "gh", github)
    return fake_gh


def test_short_window_refuses_an_approved_pr_landed_alone(repo, short, monkeypatch, capsys):
    released = spy_release(monkeypatch)
    assert run(monkeypatch) == 3
    assert "batch.py" in capsys.readouterr().out
    assert short.puts() == [] and released == [] and lock_at(repo) is None
    assert run(monkeypatch, "--expect-tree", short.head + "^{tree}") == 0
    assert len(short.puts()) == 1 and lock_at(repo) is None


@pytest.mark.parametrize("overlay", ONE_KEY_OFF, ids=["no lock", "no base update"])
def test_with_either_short_window_key_false_a_pr_lands_alone_and_no_stop_landing_issue_is_read(
        repo, short, monkeypatch, overlay):
    (repo.work / ".claude" / "agent-team.md").write_text(overlay)
    short.paused = [9]
    assert run(monkeypatch) == 0
    assert len(short.puts()) == 1
    assert not [c for c in short.calls if "agent-team/stop-landing" in c]


def test_an_open_stop_landing_issue_stops_a_batch_landing_before_the_lock(
        repo, short, monkeypatch, capsys):
    short.paused = [9]
    released = spy_release(monkeypatch)
    assert run(monkeypatch, "--expect-tree", short.head + "^{tree}") == 3
    assert "landing paused by #9" in capsys.readouterr().out
    assert short.puts() == [] and released == [] and lock_at(repo) is None


@pytest.mark.parametrize("paused", [[], [9]], ids=["short_window", "stop_landing"])
def test_a_spike_closes_without_an_expected_tree(repo, short, monkeypatch, paused):
    short.labels, short.paused = ["agent-team/spike"], paused
    assert run(monkeypatch) == 0
    assert [c[:3] for c in short.calls if c[:2] == ["pr", "close"]] == [["pr", "close", "7"]]
    assert short.puts() == [] and lock_at(repo) is None
