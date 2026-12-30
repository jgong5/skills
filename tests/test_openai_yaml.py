"""A user-invoked skill says so twice: SKILL.md for Claude Code and dsh, agents/openai.yaml for Codex."""

import re
from pathlib import Path

import pytest

SKILLS = sorted((Path(__file__).resolve().parents[1] / "skills").glob("*/SKILL.md"))


@pytest.mark.parametrize("skill", SKILLS, ids=lambda p: p.parent.name)
def test_codex_gets_the_same_invocation_policy(skill):
    frontmatter = skill.read_text(encoding="utf-8").split("---\n")[1]
    user_only = re.search(r"^disable-model-invocation: true$", frontmatter, re.M)
    policy = skill.parent / "agents" / "openai.yaml"
    text = policy.read_text(encoding="utf-8") if policy.exists() else ""
    codex_user_only = re.search(r"^policy:\n  allow_implicit_invocation: false$", text, re.M)
    assert bool(user_only) == bool(codex_user_only)
