import json
import subprocess
import sys
from pathlib import Path

import pytest

import overlay

GOOD = """---
repo: me/proj
integration_branch: dev
# a comment
gate_task: pytest -q && ruff check .
design_entry: docs/design.md
max_tasks: 3
---
Project rules: run as the container user.
"""


def git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def repo_with(tmp_path, monkeypatch, text, remotes=(("fork", "git@github.com:me/proj.git"),)):
    main = tmp_path / "proj"
    main.mkdir()
    git(main, "init", "-q")
    for name, url in remotes:
        git(main, "remote", "add", name, url)
    (main / ".claude").mkdir()
    (main / ".claude" / "agent-team.md").write_text(text)
    monkeypatch.chdir(main)
    return main


def test_parse_splits_keys_from_body():
    keys, body, problems = overlay.parse(GOOD)
    assert problems == []
    assert keys["gate_task"] == "pytest -q && ruff check ."
    assert body.startswith("Project rules")


def test_parse_reports_typos_and_shape():
    _, _, problems = overlay.parse("---\nrepo: a/b\ngate_tsk: x\nremote\n---\n")
    assert any("unknown key 'gate_tsk'" in p for p in problems)
    assert any("not `key: value`" in p for p in problems)
    assert overlay.parse("repo: a/b\n")[2] == ["no frontmatter: the file must open with a --- block"]


def test_remotes_for_matches_https_and_ssh_forms_only_for_that_repo():
    remote_v = "\n".join([
        "origin\thttps://github.com/Upstream/Proj (fetch)",
        "origin\thttps://github.com/Upstream/Proj (push)",
        "fork\tgit@github.com:me/proj.git (fetch)",
        "mirror\thttps://github.com/me/proj/ (fetch)",
        "other\thttps://github.com/me/project (fetch)",
    ])
    assert overlay.remotes_for("me/proj", remote_v) == ["fork", "mirror"]
    assert overlay.remotes_for("upstream/proj", remote_v) == ["origin"]


def test_load_resolves_remote_defaults_and_worktree_root(tmp_path, monkeypatch):
    main = repo_with(tmp_path, monkeypatch, GOOD, remotes=(
        ("origin", "https://github.com/upstream/proj"), ("fork", "git@github.com:me/proj.git")))
    keys, _, problems = overlay.load()
    assert problems == []
    assert keys["remote"] == "fork"
    assert keys["max_tasks"] == "3" and keys["split_loc"] == "1000"
    assert keys["publish_language"] == "English"
    assert Path(keys["worktree_root"]) == main.parent.resolve() / "proj-worktrees"


def test_load_lists_every_problem(tmp_path, monkeypatch):
    repo_with(tmp_path, monkeypatch, "---\nrepo: me/proj\nsplit_loc: lots\n---\n",
              remotes=(("a", "https://github.com/me/proj"), ("b", "git@github.com:me/proj")))
    _, _, problems = overlay.load()
    assert "missing required key 'gate_task'" in problems
    assert any(p.startswith("split_loc must be a positive integer") for p in problems)
    assert any(p.startswith("2 remotes point at me/proj") for p in problems)


def test_the_default_path_is_found_from_a_subdirectory(tmp_path, monkeypatch):
    main = repo_with(tmp_path, monkeypatch, GOOD)
    (main / "src").mkdir()
    monkeypatch.chdir(main / "src")
    assert overlay.load()[2] == []


def test_an_explicit_remote_wins(tmp_path, monkeypatch):
    repo_with(tmp_path, monkeypatch, GOOD.replace("max_tasks: 3", "remote: origin"), remotes=())
    keys, _, problems = overlay.load()
    assert problems == [] and keys["remote"] == "origin"


def test_a_missing_file_is_a_problem_not_a_crash(tmp_path):
    assert overlay.load(str(tmp_path / "nope.md"))[2][0].startswith("cannot read")


def test_the_script_takes_no_path(tmp_path, monkeypatch):
    repo_with(tmp_path, monkeypatch, GOOD)
    r = subprocess.run([sys.executable, overlay.__file__, ".claude/agent-team.md"],
                       capture_output=True, text=True)
    assert r.returncode == 1 and "takes no arguments" in r.stderr


def test_the_script_prints_prose_tests(tmp_path, monkeypatch):
    globs = "tests/*/test_skill_md.py, tests/*/test_reference_docs.py"
    repo_with(tmp_path, monkeypatch, GOOD.replace("max_tasks: 3", f"prose_tests: {globs}"))
    r = subprocess.run([sys.executable, overlay.__file__], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout
    assert json.loads(r.stdout)["prose_tests"] == globs


def write_local(main, text):
    (main / ".claude" / "agent-team.local.md").write_text(text)


def test_a_local_file_overrides_the_overlay(tmp_path, monkeypatch):
    main = repo_with(tmp_path, monkeypatch, GOOD.replace("max_tasks: 3", "max_tasks: 5"))
    write_local(main, "---\nmax_tasks: 2\nconversation_language: Chinese\n---\nLocal notes.\n")
    keys, body, problems = overlay.load()
    assert problems == []
    assert keys["max_tasks"] == "2" and keys["conversation_language"] == "Chinese"
    assert body.startswith("Project rules") and body.endswith("Local notes.\n")


def test_a_required_key_set_only_locally_counts(tmp_path, monkeypatch):
    main = repo_with(tmp_path, monkeypatch, GOOD.replace("gate_task: pytest -q && ruff check .\n", ""))
    assert "missing required key 'gate_task'" in overlay.load()[2]
    write_local(main, "---\ngate_task: make test\n---\n")
    keys, _, problems = overlay.load()
    assert problems == [] and keys["gate_task"] == "make test"


def test_no_local_file_changes_nothing(tmp_path, monkeypatch):
    repo_with(tmp_path, monkeypatch, GOOD)
    keys, body, problems = overlay.load()
    assert problems == [] and body == overlay.parse(GOOD)[1]
    assert keys["max_tasks"] == "3" and "conversation_language" not in keys


def test_a_keyless_local_file_adds_only_its_body(tmp_path, monkeypatch):
    main = repo_with(tmp_path, monkeypatch, GOOD)
    write_local(main, "---\n---\nLocal notes.\n---\nmore.\n")
    r = subprocess.run([sys.executable, overlay.__file__], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout
    assert json.loads(r.stdout)["max_tasks"] == "3"
    keys, body, problems = overlay.load()
    assert problems == [] and body.endswith("Local notes.\n---\nmore.\n")


def test_an_unknown_local_key_names_the_local_file(tmp_path, monkeypatch):
    main = repo_with(tmp_path, monkeypatch, GOOD)
    write_local(main, "---\nmax_task: 2\n---\n")
    r = subprocess.run([sys.executable, overlay.__file__], capture_output=True, text=True)
    assert r.returncode == 1
    assert "agent-team.local.md: line 2: unknown key 'max_task'" in r.stdout


def test_gate_wave_loads_as_gate_post_land_with_a_warning(tmp_path, monkeypatch):
    main = repo_with(tmp_path, monkeypatch, GOOD.replace("max_tasks: 3", "gate_wave: make slow"))
    r = subprocess.run([sys.executable, overlay.__file__], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout
    keys = json.loads(r.stdout)
    assert keys["gate_post_land"] == "make slow" and "gate_wave" not in keys
    assert str(main / ".claude" / "agent-team.md") in r.stderr and "gate_post_land" in r.stderr


def test_gate_post_land_alone_loads_with_no_warning(tmp_path, monkeypatch):
    repo_with(tmp_path, monkeypatch, GOOD.replace("max_tasks: 3", "gate_post_land: make slow"))
    r = subprocess.run([sys.executable, overlay.__file__], capture_output=True, text=True)
    assert r.returncode == 0 and r.stderr == ""
    assert json.loads(r.stdout)["gate_post_land"] == "make slow"


def test_one_file_setting_both_gate_keys_is_a_problem(tmp_path, monkeypatch):
    repo_with(tmp_path, monkeypatch, GOOD.replace("max_tasks: 3", "gate_wave: a\ngate_post_land: b"))
    problems = overlay.load()[2]
    assert any(p.endswith("agent-team.md: gate_wave and gate_post_land both set; "
                          "gate_wave is a deprecated alias, keep gate_post_land") for p in problems)


def test_the_local_gate_wins_whichever_name_each_file_uses(tmp_path, monkeypatch):
    main = repo_with(tmp_path, monkeypatch, GOOD.replace("max_tasks: 3", "gate_wave: shared"))
    write_local(main, "---\ngate_post_land: local\n---\n")
    keys, _, problems = overlay.load()
    assert problems == [] and keys["gate_post_land"] == "local"
    (main / ".claude" / "agent-team.md").write_text(GOOD.replace("max_tasks: 3", "gate_post_land: shared"))
    write_local(main, "---\ngate_wave: local\n---\n")
    keys, _, problems = overlay.load()
    assert problems == [] and keys["gate_post_land"] == "local" and "gate_wave" not in keys


def commit_all(main, msg):
    git(main, "add", "-A")
    git(main, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", msg)


def overlay_script(*args):
    r = subprocess.run([sys.executable, overlay.__file__, *args], capture_output=True, text=True)
    return r.returncode, r.stdout


def two_lines(tmp_path, monkeypatch):
    """A checkout whose overlay names branch `a`, and a branch `b` whose overlay names `b`;
    `before` is a commit with no overlay at all."""
    main = repo_with(tmp_path, monkeypatch, GOOD.replace("dev", "a"))
    overlay_file = main / ".claude" / "agent-team.md"
    overlay_file.rename(tmp_path / "held")
    commit_all(main, "before the overlay")
    git(main, "tag", "before")
    (tmp_path / "held").rename(overlay_file)
    commit_all(main, "overlay")
    git(main, "checkout", "-q", "-b", "b")
    overlay_file.write_text(GOOD.replace("dev", "b"))
    commit_all(main, "line b")
    git(main, "checkout", "-q", "-")
    return main


def test_ref_reads_the_overlay_committed_at_a_revision(tmp_path, monkeypatch):
    main = two_lines(tmp_path, monkeypatch)
    rc, out = overlay_script()
    assert rc == 0 and json.loads(out)["integration_branch"] == "a"
    rc, out = overlay_script("--ref", "b")
    assert rc == 0, out
    keys = json.loads(out)
    assert keys["integration_branch"] == "b"
    assert keys["remote"] == "fork" and keys["publish_language"] == "English"
    assert Path(keys["worktree_root"]) == main.parent.resolve() / "proj-worktrees"
    sha = subprocess.run(["git", "rev-parse", "b"], capture_output=True, text=True).stdout.strip()
    git(main, "update-ref", "refs/remotes/fork/b", sha)
    for rev in (sha, "fork/b"):
        assert overlay.load(ref=rev)[0]["integration_branch"] == "b"


def test_ref_still_reads_the_checkouts_local_file(tmp_path, monkeypatch):
    main = two_lines(tmp_path, monkeypatch)
    write_local(main, "---\nmax_tasks: 2\n---\nLocal notes.\n")
    keys, body, problems = overlay.load(ref="b")
    assert problems == []
    assert keys["integration_branch"] == "b" and keys["max_tasks"] == "2"
    assert body.endswith("Local notes.\n")


def test_no_overlay_at_the_ref_is_a_problem_naming_it(tmp_path, monkeypatch):
    two_lines(tmp_path, monkeypatch)
    for rev in ("before", "nope"):
        rc, out = overlay_script("--ref", rev)
        assert rc == 1 and out.startswith(f"no overlay at {rev}: ")
        assert ("no such commit" in out) == (rev == "nope")
    rc, _ = overlay_script("--ref")
    assert rc == 1


def test_gate_targeted_loads_when_set_and_is_absent_when_not(tmp_path, monkeypatch):
    main = repo_with(tmp_path, monkeypatch, GOOD.replace("max_tasks: 3", "gate_targeted: pytest -q -k x"))
    keys, _, problems = overlay.load()
    assert problems == [] and keys["gate_targeted"] == "pytest -q -k x"
    (main / ".claude" / "agent-team.md").write_text(GOOD)
    keys, _, problems = overlay.load()
    assert problems == [] and "gate_targeted" not in keys


def test_gate_jobs_defaults_to_max_tasks_and_must_be_positive(tmp_path, monkeypatch):
    main = repo_with(tmp_path, monkeypatch, GOOD)
    keys, _, problems = overlay.load()
    assert problems == [] and keys["gate_jobs"] == "3"
    (main / ".claude" / "agent-team.md").write_text(GOOD.replace("max_tasks: 3", "gate_jobs: 0"))
    keys, _, problems = overlay.load()
    assert problems == ["gate_jobs must be a positive integer, got '0'"]
    assert keys["max_tasks"] == "5"


def test_landing_lock_is_on_unless_false_and_its_hours_default_to_2_and_must_be_positive(
        tmp_path, monkeypatch):
    main = repo_with(tmp_path, monkeypatch, GOOD)
    keys, _, problems = overlay.load()
    assert problems == [] and keys["landing_lock"] == "agent-team-lock/dev"
    assert keys["landing_lock_hours"] == "2"
    write_local(main, "---\nlanding_lock: false\n---\n")
    keys, _, problems = overlay.load()
    assert problems == [] and keys["landing_lock"] == "false"
    (main / ".claude" / "agent-team.local.md").unlink()
    (main / ".claude" / "agent-team.md").write_text(
        GOOD.replace("max_tasks: 3", "landing_lock: lock\nlanding_lock_hours: 0"))
    keys, _, problems = overlay.load()
    assert problems == ["landing_lock_hours must be a positive integer, got '0'"]
    assert keys["landing_lock"] == "lock"


def test_gate_base_update_defaults_to_whether_gate_targeted_is_set(tmp_path, monkeypatch):
    main = repo_with(tmp_path, monkeypatch, GOOD.replace(
        "max_tasks: 3", "gate_targeted: pytest -q -k x"))
    keys, _, problems = overlay.load()
    assert problems == [] and keys["gate_base_update"] == "true"
    write_local(main, "---\ngate_base_update: false\n---\n")
    keys, _, problems = overlay.load()
    assert problems == [] and keys["gate_base_update"] == "false"
    (main / ".claude" / "agent-team.local.md").unlink()
    (main / ".claude" / "agent-team.md").write_text(GOOD)
    keys, _, problems = overlay.load()
    assert problems == [] and keys["gate_base_update"] == "false"


def test_gate_base_update_true_without_gate_targeted_is_a_problem(tmp_path, monkeypatch):
    repo_with(tmp_path, monkeypatch, GOOD.replace("max_tasks: 3", "gate_base_update: true"))
    rc, out = overlay_script()
    assert rc == 1 and "gate_base_update" in out and "gate_targeted" in out


def test_gate_base_update_takes_only_true_or_false(tmp_path, monkeypatch):
    repo_with(tmp_path, monkeypatch, GOOD.replace(
        "max_tasks: 3", "gate_targeted: pytest -q -k x\ngate_base_update: yes"))
    problems = overlay.load()[2]
    assert problems == ["gate_base_update must be true or false, got 'yes'"]


def test_gate_base_update_is_checked_after_the_local_file_overrides(tmp_path, monkeypatch):
    main = repo_with(tmp_path, monkeypatch, GOOD.replace("max_tasks: 3", "gate_targeted: pytest -q -k x"))
    write_local(main, "---\ngate_base_update: true\n---\n")
    keys, _, problems = overlay.load()
    assert problems == [] and keys["gate_base_update"] == "true"
    (main / ".claude" / "agent-team.md").write_text(GOOD.replace("max_tasks: 3", "gate_base_update: yes"))
    write_local(main, "---\ngate_base_update: false\n---\n")
    keys, _, problems = overlay.load()
    assert problems == [] and keys["gate_base_update"] == "false"


def overlay_in(main, directory, text=GOOD, name="agent-team.md"):
    (main / directory).mkdir(exist_ok=True)
    (main / directory / name).write_text(text)


def test_agents_dir_is_read_and_an_overlay_in_each_dir_is_a_problem(tmp_path, monkeypatch):
    main = repo_with(tmp_path, monkeypatch, GOOD)
    overlay_in(main, ".agents", GOOD.replace("dev", "neutral"))
    keys, _, problems = overlay.load()
    assert keys == {} and len(problems) == 1 and problems[0].endswith("exist and differ; keep one")
    (main / ".claude" / "agent-team.md").unlink()
    keys, _, problems = overlay.load()
    assert problems == [] and keys["integration_branch"] == "neutral"


def test_no_overlay_in_either_dir_names_both(tmp_path, monkeypatch):
    main = repo_with(tmp_path, monkeypatch, GOOD)
    (main / ".claude" / "agent-team.md").unlink()
    problem, = overlay.load()[2]
    assert ".agents/agent-team.md" in problem and ".claude/agent-team.md" in problem


def test_a_local_file_left_in_the_old_dir_still_applies_and_two_are_a_problem(tmp_path, monkeypatch):
    main = repo_with(tmp_path, monkeypatch, GOOD)
    write_local(main, "---\nmax_tasks: 2\n---\n")
    (main / ".claude" / "agent-team.md").unlink()
    overlay_in(main, ".agents")
    keys, _, problems = overlay.load()
    assert problems == [] and keys["max_tasks"] == "2"
    overlay_in(main, ".agents", "---\n---\n", "agent-team.local.md")
    assert overlay.load()[2][0].endswith("exist and differ; keep one")


def test_ref_reads_either_dir_whatever_the_checkout_holds(tmp_path, monkeypatch):
    main = two_lines(tmp_path, monkeypatch)
    git(main, "checkout", "-q", "b")
    git(main, "checkout", "-q", "-b", "moved")
    (main / ".agents").mkdir()
    git(main, "mv", ".claude/agent-team.md", ".agents/agent-team.md")
    commit_all(main, "move")
    overlay_in(main, ".claude")
    commit_all(main, "both")
    git(main, "tag", "both")
    git(main, "checkout", "-q", "b")
    keys, _, problems = overlay.load(ref="both~1")
    assert problems == [] and keys["integration_branch"] == "b"
    assert overlay.load(ref="both")[2] == [
        "both both:.agents/agent-team.md and both:.claude/agent-team.md exist and differ; keep one"]


def test_check_minutes_defaults_to_30_and_must_divide_60(tmp_path, monkeypatch):
    main = repo_with(tmp_path, monkeypatch, GOOD)
    assert overlay.load()[0]["check_minutes"] == "30"
    write_local(main, "---\ncheck_minutes: 15\n---\n")
    assert overlay.load()[0]["check_minutes"] == "15"
    for bad in ("45", "120"):
        write_local(main, f"---\ncheck_minutes: {bad}\n---\n")
        problem, = overlay.load()[2]
        assert problem.startswith("check_minutes must divide 60")
    write_local(main, "---\ncheck_minutes: 0\n---\n")
    assert overlay.load()[2] == ["check_minutes must be a positive integer, got '0'"]


def test_a_link_between_the_two_places_is_one_overlay(tmp_path, monkeypatch):
    main = repo_with(tmp_path, monkeypatch, GOOD)
    write_local(main, "---\nmax_tasks: 2\n---\n")
    (main / ".agents").symlink_to(".claude")
    assert overlay.load()[0]["max_tasks"] == "2"
    (main / ".agents").unlink()
    (main / ".agents").mkdir()
    (main / ".agents" / "agent-team.md").symlink_to("../.claude/agent-team.md")
    commit_all(main, "linked")
    for ref in (None, "HEAD"):
        keys, body, problems = overlay.load(ref=ref)
        assert problems == [] and keys["integration_branch"] == "dev"
        assert body.startswith("Project rules: run as the container user.\n")


def test_an_unreadable_dir_is_a_problem_not_a_crash(tmp_path, monkeypatch):
    repo_with(tmp_path, monkeypatch, GOOD)

    def denied(self, encoding=None):
        raise PermissionError(13, "Permission denied", str(self))
    monkeypatch.setattr(Path, "read_text", denied)
    problem, = overlay.load()[2]
    assert problem.startswith("cannot read") and problem.endswith("Permission denied")


@pytest.mark.parametrize("value", ["true", "False", '"false"', "no"])
def test_a_switch_word_is_no_landing_lock_branch(tmp_path, monkeypatch, value):
    repo_with(tmp_path, monkeypatch, GOOD.replace("max_tasks: 3", f"landing_lock: {value}"))
    problem, = overlay.load()[2]
    assert problem.startswith("landing_lock must be a branch name or false")


def test_a_gate_targeted_that_contains_gate_task_does_not_turn_the_short_window_on(tmp_path, monkeypatch):
    whole = "gate_targeted: pytest -q && ruff check . --quiet"
    main = repo_with(tmp_path, monkeypatch, GOOD.replace("max_tasks: 3", whole))
    keys, _, problems = overlay.load()
    assert problems == [] and keys["gate_base_update"] == "false"
    write_local(main, "---\ngate_base_update: true\n---\n")
    problem, = overlay.load()[2]
    assert problem.startswith("gate_targeted contains gate_task")
    write_local(main, "---\ngate_base_update: true\nlanding_lock: false\n---\n")
    assert overlay.load()[2] == []
