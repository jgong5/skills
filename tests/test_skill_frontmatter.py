"""Every harness must read the same thing from a skill's frontmatter."""

import re
from pathlib import Path

import pytest

SKILLS = sorted((Path(__file__).resolve().parents[1] / "skills").glob("*/SKILL.md"))
each_skill = pytest.mark.parametrize("skill", SKILLS, ids=lambda p: p.parent.name)


def frontmatter(skill):
    return skill.read_text(encoding="utf-8").split("---\n")[1]


@each_skill
def test_no_plain_value_breaks_strict_yaml(skill):
    # dsh drops the skill with only a log line; Claude Code and Codex tolerate it.
    for key, value in re.findall(r"^([\w-]+): (?![>|'\"])(.*)$", frontmatter(skill), re.M):
        assert not re.search(r": |:$| #", value), f"{key}: quote or fold (>-) this value"


@each_skill
def test_codex_gets_the_same_invocation_policy(skill):
    # Codex ignores disable-model-invocation and reads agents/openai.yaml instead.
    flag = re.search(r"^disable-model-invocation: *(.*)$", frontmatter(skill), re.M)
    assert flag is None or flag.group(1) in ("true", "false")
    policy = skill.parent / "agents" / "openai.yaml"
    text = policy.read_text(encoding="utf-8") if policy.exists() else ""
    codex_user_only = text.endswith("\npolicy:\n  allow_implicit_invocation: false\n")
    assert codex_user_only == (flag is not None and flag.group(1) == "true")
