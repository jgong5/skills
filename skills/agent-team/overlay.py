#!/usr/bin/env python3
"""Read a project's agent-team overlay.

Usage: overlay.py [--ref REV]
       (reads .claude/agent-team.md under the work tree's root, or as
        committed at REV with --ref, then .claude/agent-team.local.md beside
        the work tree's overlay when present)

Prints the resolved keys as JSON and exits 0, or prints every problem and
exits 1. The keys and their meaning are documented in overlay.md.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

DEFAULT_PATH = ".claude/agent-team.md"
LOCAL_NAME = "agent-team.local.md"
REQUIRED = ("repo", "integration_branch", "gate_task", "design_entry")
DEFAULTS = {"publish_language": "English", "max_tasks": "5", "split_loc": "1000",
            "landing_lock_hours": "2"}
OPTIONAL = ("remote", "never_touch", "gate_targeted", "gate_post_land", "new_tests_dir",
            "import_check", "worktree_root", "task_label", "prose_tests",
            "conversation_language", "test_files", "gate_jobs", "landing_lock",
            "gate_base_update")
INTEGER = ("max_tasks", "split_loc", "gate_jobs", "landing_lock_hours")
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


def load(path=DEFAULT_PATH, ref=None):
    """Resolved keys, the body, and a list of problems (empty when usable).

    With `ref`, the overlay is read as committed at that revision instead of
    from `path`. Keys in the local file beside `path` override the overlay's;
    its body follows the overlay's.
    """
    if path == DEFAULT_PATH:
        path = Path(git("rev-parse", "--show-toplevel")) / DEFAULT_PATH
    local = Path(path).parent / LOCAL_NAME
    first = f"{ref}:{DEFAULT_PATH}" if ref else path
    keys, bodies, problems = {}, [], []
    for p in [first] + ([local] if local.exists() else []):
        if p is first and ref:
            r = subprocess.run(["git", "show", p], capture_output=True, text=True)
            if r.returncode:
                return {}, "", [f"no overlay at {ref}: {r.stderr.strip()}"]
            text = r.stdout
        else:
            try:
                text = Path(p).read_text(encoding="utf-8")
            except OSError as e:
                return {}, "", [f"cannot read {p}: {e.strerror}"]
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
    for k in INTEGER:
        if not keys[k].isdigit() or int(keys[k]) < 1:
            problems.append(f"{k} must be a positive integer, got {keys[k]!r}")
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
