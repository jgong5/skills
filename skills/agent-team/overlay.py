#!/usr/bin/env python3
"""Read a project's agent-team overlay.

Usage: overlay.py [--ref REV]
       (reads .agents/agent-team.md under the work tree's root, else
        .claude/agent-team.md, or as committed at REV with --ref; then the
        work tree's agent-team.local.md from either directory when present)

Prints the resolved keys as JSON and exits 0, or prints every problem and
exits 1. The keys and their meaning are documented in overlay.md.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

DIRS = (".agents", ".claude")  # .claude is where overlays lived before other harnesses
NAME = "agent-team.md"
LOCAL_NAME = "agent-team.local.md"
REQUIRED = ("repo", "integration_branch", "gate_task", "design_entry")
DEFAULTS = {"publish_language": "English", "max_tasks": "5", "split_loc": "1000",
            "landing_lock_hours": "2", "check_minutes": "30"}
OPTIONAL = ("remote", "never_touch", "gate_targeted", "gate_post_land", "new_tests_dir",
            "import_check", "worktree_root", "task_label", "prose_tests",
            "conversation_language", "test_files", "gate_jobs", "landing_lock",
            "gate_base_update")
INTEGER = ("max_tasks", "split_loc", "gate_jobs", "landing_lock_hours", "check_minutes")
SWITCHES = ("true", "false", "yes", "no", "on", "off")
KEYS = REQUIRED + OPTIONAL + tuple(DEFAULTS) + ("gate_wave",)  # gate_wave: deprecated alias


def parse(text):
    """Split an overlay into its flat `key: value` frontmatter and its body."""
    m = re.match(r"---\n(.*?\n)??---\n?(.*)", text, re.S)
    if not m:
        return {}, text, ["no frontmatter: the file must open with a --- block"]
    keys, problems = {}, []
    for n, line in enumerate((m.group(1) or "").splitlines(), 2):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, sep, value = line.partition(":")
        key, value = key.strip(), value.strip()
        if not sep or not value:
            problems.append(f"line {n}: not `key: value`: {line!r}")
        elif key not in KEYS:
            problems.append(f"line {n}: unknown key {key!r}")
        else:
            keys[key] = value
    return keys, m.group(2), problems


def remotes_for(repo, remote_v):
    """Names of the remotes whose URL points at `repo` (OWNER/NAME), from `git remote -v`."""
    names = []
    for line in remote_v.splitlines():
        parts = line.split()
        if len(parts) < 2:
            continue
        url = parts[1].lower().removesuffix("/").removesuffix(".git")
        if re.search(r"github\.com[:/]" + re.escape(repo.lower()) + "$", url) and parts[0] not in names:
            names.append(parts[0])
    return names


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout.strip()


def read(path):
    """The file's text, or None when there is no such file."""
    try:
        return Path(path).read_text(encoding="utf-8")
    except (FileNotFoundError, NotADirectoryError):
        return None


def committed(name):
    """The text of `REV:path`, following links inside the tree, or None when it is not there."""
    r = subprocess.run(["git", "cat-file", "--batch-check", "--follow-symlinks"],
                       input=name + "\n", capture_output=True, text=True)
    found = re.match(r"(\w+) blob \d+\n", r.stdout)
    if not found:
        return None
    return subprocess.run(["git", "cat-file", "blob", found.group(1)],
                          capture_output=True, text=True, check=True).stdout


def sources(path, ref):
    """The files to read as (name, text), the overlay first, and what stops the reading.

    Two overlays, or two local files, are a problem once they differ: each
    session could follow another one. A link from one place to the other is fine.
    """
    try:
        if path:
            dirs = [Path(path).parent]
            overlays = [(path, Path(path).read_text(encoding="utf-8"))]
        else:
            dirs = [Path(git("rev-parse", "--show-toplevel")) / d for d in DIRS]
            if ref:
                if subprocess.run(["git", "rev-parse", "-q", "--verify", f"{ref}^{{commit}}"],
                                  capture_output=True).returncode:
                    return [], f"no overlay at {ref}: no such commit here; fetch it, or fix the name"
                overlays = [(n, committed(n)) for n in (f"{ref}:{d}/{NAME}" for d in DIRS)]
            else:
                overlays = [(d / NAME, read(d / NAME)) for d in dirs]
        locals_ = [(d / LOCAL_NAME, read(d / LOCAL_NAME)) for d in dirs]
    except OSError as e:
        return [], f"cannot read {e.filename}: {e.strerror}"
    texts = []
    for files in (overlays, locals_):
        found = [f for f in files if f[1] is not None]
        if len({text for _, text in found}) > 1:
            return [], f"both {found[0][0]} and {found[1][0]} exist and differ; keep one"
        texts += found[:1]
        if not texts:
            return [], f"no overlay at {ref or dirs[0].parent}: looked for {' and '.join(f'{d}/{NAME}' for d in DIRS)}"
    return texts, None


def load(path=None, ref=None):
    """Resolved keys, the body, and a list of problems (empty when usable).

    Without `path`, the overlay is the one in DIRS under the work tree's root;
    with `ref`, the one committed at that revision. Keys in the work tree's
    local file override the overlay's; its body follows the overlay's.
    """
    texts, problem = sources(path, ref)
    if problem:
        return {}, "", [problem]
    keys, bodies, problems = {}, [], []
    for p, text in texts:
        k, b, found = parse(text)
        if "gate_wave" in k:
            if "gate_post_land" in k:
                found.append("gate_wave and gate_post_land both set; "
                             "gate_wave is a deprecated alias, keep gate_post_land")
            else:
                print(f"{p}: gate_wave is deprecated; rename it gate_post_land", file=sys.stderr)
            k.setdefault("gate_post_land", k.pop("gate_wave"))
        keys.update(k)
        bodies.append(b)
        problems += [f"{p}: {f}" for f in found]
    body = "\n".join(bodies)
    problems += [f"missing required key {k!r}" for k in REQUIRED if k not in keys]
    for k, v in DEFAULTS.items():
        keys.setdefault(k, v)
    keys.setdefault("gate_jobs", keys["max_tasks"])
    # One lock per integration branch, and not under agent-team/: a branch named agent-team blocks that.
    keys.setdefault("landing_lock", f"agent-team-lock/{keys.get('integration_branch')}")
    if keys["landing_lock"] != "false" and keys["landing_lock"].strip("'\"").lower() in SWITCHES:
        problems.append(f"landing_lock must be a branch name or false, unquoted, got {keys['landing_lock']!r}")
    whole = keys.get("gate_task", "\n") in keys.get("gate_targeted", "")  # in the short window, no PR could land
    keys.setdefault("gate_base_update", "true" if "gate_targeted" in keys and not whole else "false")
    if whole and keys["landing_lock"] != "false" and keys["gate_base_update"] == "true":
        problems.append("gate_targeted contains gate_task, so with gate_base_update and landing_lock on "
                        "no PR lands: narrow it, or set gate_base_update: false, or landing_lock: false")
    for k in INTEGER:
        if not keys[k].isdigit() or int(keys[k]) < 1:
            problems.append(f"{k} must be a positive integer, got {keys[k]!r}")
        elif k == "check_minutes" and 60 % int(keys[k]):
            problems.append(f"check_minutes must divide 60, so checks are evenly spaced, got {keys[k]!r}")
    flag = keys.get("gate_base_update")
    if flag not in (None, "true", "false"):
        problems.append(f"gate_base_update must be true or false, got {flag!r}")
    elif flag == "true" and "gate_targeted" not in keys:
        problems.append("gate_base_update: true needs gate_targeted, the command it narrows to")
    if "repo" in keys and "remote" not in keys:
        found = remotes_for(keys["repo"], git("remote", "-v"))
        if len(found) == 1:
            keys["remote"] = found[0]
        else:
            problems.append(f"{len(found)} remotes point at {keys['repo']}: {found}; "
                            "name one with the `remote` key")
    if "worktree_root" not in keys:
        main = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir")).parent
        keys["worktree_root"] = str(main.parent / f"{main.name}-worktrees")
    return keys, body, problems


if __name__ == "__main__":
    args = sys.argv[1:]
    ref = args[1] if len(args) == 2 and args[0] == "--ref" else None
    if args and not ref:
        sys.exit("usage: overlay.py [--ref REV] (takes no arguments but --ref)")
    keys, body, problems = load(ref=ref)
    if problems:
        print("\n".join(problems))
        sys.exit(1)
    print(json.dumps(keys, indent=1))
