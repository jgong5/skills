"""post_land.py against real git repositories, with GitHub's commit statuses faked."""

import json
import re
from datetime import datetime, timedelta, timezone

import pytest

import post_land
import pr_state
from test_land import ONE_KEY_UNSET, SHORT_OVERLAY, Repo, busy_refs, commit, elsewhere, git

HOURS = 3  # not landing_lock_hours' default, so the overlay's value is what counts
OFF = SHORT_OVERLAY.replace("landing_lock: lock\n", f"landing_lock: lock\nlanding_lock_hours: {HOURS}\n")
SHORT = OFF.replace("landing_lock: lock\n", "landing_lock: lock\ngate_post_land: make slow\n")


class Statuses:
    """GitHub's commit statuses: each post adds one, a query reads a context's latest."""

    def __init__(self, remote):
        self.remote, self.posted = remote, []

    def __call__(self, args, check=True):
        if args[:3] == ["api", "-X", "POST"]:
            sha = re.fullmatch(r"repos/me/proj/statuses/([0-9a-f]{40})", args[3])[1]
            fields = dict(f.split("=", 1) for f in args[5::2])
            assert fields["state"] in ("pending", "success", "failure")
            self.posted.append((sha, fields["state"], fields["context"], datetime.now(timezone.utc)))
            return "{}"
        assert args[:3] == ["api", "graphql", "-f"]
        query = args[3]
        assert 'repository(owner: "me", name: "proj")' in query
        context = re.search(r'context\(name: "([^"]+)"\)', query)[1]
        found = {}
        for alias, sha in re.findall(r'(\w+): object\(oid: "([0-9a-f]{40})"\)', query):
            assert git(self.remote, "cat-file", "-t", sha) == "commit"
            mine = [p for p in self.posted if p[0] == sha]
            last = [p for p in mine if p[2] == context][-1:]
            found[alias] = {"status": {"context": {
                "state": last[0][1].upper(), "createdAt": f"{last[0][3]:%Y-%m-%dT%H:%M:%SZ}"}
                if last else None} if mine else None}
        return json.dumps({"data": {"repository": found}})

    def wait(self, hours):
        """Let `hours` pass: every status already posted is that much older."""
        self.posted = [(*p[:3], p[3] - timedelta(hours=hours)) for p in self.posted]


@pytest.fixture
def repo(tmp_path, monkeypatch):
    r = Repo(tmp_path)
    (r.work / ".claude" / "agent-team.md").write_text(SHORT)
    monkeypatch.chdir(r.work)
    return r


@pytest.fixture
def github(repo, monkeypatch):
    fake = Statuses(repo.remote)
    monkeypatch.setattr(pr_state, "gh", fake)
    return fake


@pytest.fixture
def second(repo, tmp_path):
    """Another run's clone of the same remote."""
    path = tmp_path / "second"
    git(tmp_path, "clone", "-q", str(repo.remote), str(path))
    (path / ".claude").mkdir()
    (path / ".claude" / "agent-team.md").write_text(SHORT)
    return path


@pytest.fixture
def run(capsys):
    def run(*args):
        """(exit code, what it printed)"""
        try:
            post_land.main(list(args))
            code = 0
        except SystemExit as e:
            code = e.code
        return code, capsys.readouterr().out.strip()
    return run


def states(github):
    return [(sha, state) for sha, state, *_ in github.posted]


def test_start_claims_the_fetched_tip(repo, github, second, run):
    tip = repo.land_on_tip(("g", "1"))  # landed after `second` was cloned
    assert elsewhere(second, run, "start") == (0, tip)
    assert [p[:3] for p in github.posted] == [(tip, "pending", "agent-team/post-land")]


def test_start_and_last_green_share_no_local_ref_with_another_call_in_the_clone(repo, github, run):
    busy_refs(repo)
    assert run("start") == (0, repo.base)
    run("finish", repo.base, "success")
    assert run("last-green") == (0, repo.base)
    assert git(repo.work, "for-each-ref", "refs/agent-team") == ""


@pytest.mark.parametrize("landed", [False, True], ids=["on the tip", "on an earlier commit"])
def test_a_second_clone_is_refused_while_a_gate_is_live_and_takes_over_a_stale_one(
        repo, github, second, run, landed):
    first = run("start")[1]
    tip = repo.land_on_tip(("g", "1")) if landed else first
    github.wait(HOURS - 0.1)
    code, out = elsewhere(second, run, "start")
    assert code == 6 and first[:12] in out
    assert states(github) == [(first, "pending")]
    github.wait(0.2)
    assert elsewhere(second, run, "start") == (0, tip)
    assert states(github) == [(first, "pending"), (tip, "pending")]


def test_renew_keeps_an_old_pending_live(repo, github, second, run):
    tip = run("start")[1]
    github.wait(HOURS + 1)
    assert run("renew", tip)[0] == 0
    github.wait(HOURS - 0.1)
    assert elsewhere(second, run, "start")[0] == 6
    assert states(github) == [(tip, "pending")] * 2


@pytest.mark.parametrize("result", ["success", "failure"])
def test_a_finished_tip_is_not_gated_again_and_the_next_tip_is(repo, github, second, run, result):
    tip = run("start")[1]
    assert run("finish", tip, result)[0] == 0
    code, out = elsewhere(second, run, "start")
    assert code == 3 and result in out
    assert states(github) == [(tip, "pending"), (tip, result)]
    after = repo.land_on_tip(("g", "1"))
    assert elsewhere(second, run, "start") == (0, after)


def test_last_green_is_the_newest_success_past_a_newer_failure(repo, github, run):
    assert run("last-green")[0] == 3
    run("finish", repo.base, "success")
    green = repo.land_on_tip(("g", "1"))
    run("finish", green, "success")
    red = repo.land_on_tip(("g", "2"))
    run("finish", red, "failure")
    repo.land_on_tip(("g", "3"))
    assert run("last-green") == (0, green)


def test_a_green_second_parent_of_a_landed_merge_is_not_read(repo, github, run):
    git(repo.work, "checkout", "-q", "-b", "side", repo.base)
    side = commit(repo.work, "s", "1")
    git(repo.work, "checkout", "-q", "dev")
    git(repo.work, "merge", "-q", "--no-ff", "-m", "landed", side)
    git(repo.work, "push", "-q", "origin", "dev")
    run("finish", side, "success")
    assert run("last-green")[0] == 3
    run("finish", repo.base, "success")
    assert run("last-green") == (0, repo.base)


def test_another_context_on_the_tip_is_no_result(repo, github, run):
    github.posted.append((repo.base, "success", "ci/build", datetime.now(timezone.utc)))
    assert run("last-green")[0] == 3
    assert run("start") == (0, repo.base)


@pytest.mark.parametrize("overlay", ONE_KEY_UNSET, ids=["no lock", "no base update"])
@pytest.mark.parametrize("args", [
    ["start"], ["renew", "SHA"], ["finish", "SHA", "success"], ["last-green"]], ids=lambda a: a[0])
def test_with_either_key_unset_every_command_exits_2_and_asks_github_nothing(
        repo, monkeypatch, run, overlay, args):
    def refused(args, check=True):
        raise AssertionError(args)

    monkeypatch.setattr(pr_state, "gh", refused)
    (repo.work / ".claude" / "agent-team.md").write_text(overlay)
    assert run(*[repo.base if a == "SHA" else a for a in args])[0] == 2


def test_post_land_off_starts_nothing_until_the_gate_is_set(repo, github, monkeypatch, run):
    overlay = repo.work / ".claude" / "agent-team.md"
    overlay.write_text(OFF)
    with monkeypatch.context() as m:
        m.setattr(pr_state, "gh", None)  # any call to GitHub raises
        code, out = run("start")
    assert code == 3 and "gate_post_land is not set" in out
    assert not (repo.work / ".git" / "FETCH_HEAD").exists()  # nothing was fetched
    overlay.write_text(SHORT)
    assert run("start") == (0, repo.base)
    assert states(github) == [(repo.base, "pending")]


def test_post_land_off_counts_the_alias_gate_wave_as_set(repo, github, run):
    (repo.work / ".claude" / "agent-team.md").write_text(SHORT.replace("gate_post_land", "gate_wave"))
    assert run("start") == (0, repo.base)
    assert states(github) == [(repo.base, "pending")]


def test_ref_reads_the_overlay_as_committed(repo, github, run):
    git(repo.work, "add", ".claude")
    git(repo.work, "commit", "-qm", "overlay")
    (repo.work / ".claude" / "agent-team.md").write_text("no frontmatter")
    assert run("start")[0] == 2 and github.posted == []
    assert run("start", "--ref", "HEAD") == (0, repo.base)
