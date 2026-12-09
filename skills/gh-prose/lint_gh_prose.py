#!/usr/bin/env python3
"""Form checks for GitHub prose. Usage: lint_gh_prose.py --kind KIND FILE. Exit 1 on hits."""

import argparse
import re
import sys

BUDGET = {
    "issue": 150,
    "brief": 250,
    "pr": 300,
    "ruling": 150,
    "review": 200,
    "comment": 80,
    "inline": 60,
}
STATE = re.compile(
    r"\b(Closes|Fixes|Part of|Blocked|Claimed|Needs owner ruling|Needs ruling from @[\w-]+(?=:)|Ruling|Brief updated|Ready|No blocking|APPROVE|REQUEST CHANGES|Round \d+ pushed|Full gate passed|Narrowed gate (passed|failed))\b"
)
PATTERNS = {
    "private ref (link it or say it)": r"\u00a7|\b[DPTW]\d+(\.\d+)?\b|[Pp]rinciple \d|\bthe brief\b|\b[Dd]oc \d+",
    "line number (cite path + symbol)": r"\.(py|sh|json|md|ya?ml|toml|cpp|h)`?:\d+|`:\d+`",
    "process narration": r"(?i)md5|docker cp|git archive|__file__|tarball",
    "round history in body": r"(?i)\bround \d",
    "non-English text": r"[\u3040-\u30ff\u4e00-\u9fff\uac00-\ud7af]",
    "em dash": "\u2014",
    "emoji": r"[\U0001F300-\U0001FAFF\u2600-\u27BF]",
}
PR_HEADINGS = ["Why", "What changed", "Review focus", "Testing", "Follow-ups"]
MAX_SENTENCE = 35  # words in one visible sentence
MAX_MERMAID = 30  # lines in one mermaid fence


def visible(text, keep_lines=False):
    """Text outside <details> and fenced code: where budgets apply.

    keep_lines leaves each stripped block's newlines behind, so line numbers
    stay the file's; whole-text checks need the blocks deleted outright."""
    keep = lambda m: "\n" * m.group(0).count("\n") if keep_lines else ""
    # An inline code span matches first and stays, so a tag quoted in one opens no
    # block; a block's body steps over spans, so a tag quoted in one ends none. Its
    # alternatives are disjoint, so an unclosed block cannot backtrack exponentially.
    strip = lambda m: m.group(0) if m.group(0)[0] == "`" else keep(m)
    span = r"`[^`\n]*`"
    body = rf"(?:{span}|`(?![^`\n]*`)|[^`])*?"
    text = re.sub(rf"{span}|<details>{body}</details>", strip, text, flags=re.S)
    return re.sub(r"^```.*?^```", keep, text, flags=re.S | re.M)


def lint(text, kind):
    out = visible(text)
    lines = out.splitlines()
    hits = []
    words = len(out.split())
    if words > BUDGET[kind]:
        hits.append(f"{words} words outside <details>/code, budget {BUDGET[kind]}")
    bold = re.sub(r"`[^`]*`", "", out).count("**") // 2
    if bold > 3:
        hits.append(f"{bold} bold spans, max 3")
    first = next((l for l in lines if l.strip()), "")
    if kind not in ("issue", "brief", "inline") and not STATE.search(first):
        hits.append(f"first line states no state or ask: {first[:60]!r}")
    if re.match(r"\s*\*\*Ruling(\*\*|:)", first):
        hits.append("first line bolds Ruling, which pr_state.py ignores: open with plain 'Ruling:'")
    if re.match(r"\s*\*\*Needs owner ruling\*\*", first):
        hits.append("first line bolds Needs owner ruling, which ruler.py ignores: open with plain 'Needs owner ruling:'")
    verdict = r"[\s#>*_]*(APPROVE|REQUEST CHANGES)\b.*\b[0-9a-f]{7,40}\b"
    if kind == "review" and not re.match(verdict, first):
        hits.append(f"first line is no verdict naming its head sha: {first[:60]!r}")
    for n, line in enumerate(visible(text, keep_lines=True).splitlines(), 1):
        line = re.sub(r"\[[^\]]*\]\([^)]*\)", "", line)  # a linked ref is fine
        for name, pat in PATTERNS.items():
            if name == "round history in body" and kind in ("comment", "review"):
                continue
            if name.startswith("line number") and kind == "inline":
                continue  # GitHub pins an inline comment to a commit
            m = re.search(pat, line)
            if m:
                hits.append(f"line {n}: {name}: {m.group(0)!r}")
    for block in re.findall(r"(?m)(?:^[ \t]*(?:[-*] |\d+\. |\|).*\n?)+", out):
        run = sum(not re.match(r"\s*\|[-| :]+\|\s*$", l) for l in block.splitlines())
        if run > 6:  # ponytail: 5 items + a table header, lists get the same slack
            hits.append(f"list/table of {run} lines, max 5 items")
    if kind == "pr":
        hits += pr_shape(text, out)
    return hits


def pr_shape(text, out):
    """The PR body's headings, its Why section, sentence length and diagram size."""
    hits = []
    heads = re.findall(r"(?m)^##[ \t]+(.+?)[ \t]*$", out)
    missing = [h for h in PR_HEADINGS if h not in heads]
    if missing:
        hits.append(f"missing heading: {', '.join('## ' + h for h in missing)}")
    elif heads != PR_HEADINGS:
        hits.append(f"headings {heads}, want exactly {PR_HEADINGS} in that order")
    why = re.search(r"(?ms)^##[ \t]+Why[ \t]*$(.*?)(?=^#+[ \t]|\Z)", out)
    if why and re.search(r"`[^`\n]+`", why.group(1)):
        hits.append("code span under ## Why: say the behaviour in words")
    prose = re.sub(r"(?m)^#+[ \t].*$", "", out)  # a heading is no sentence
    for s in re.split(r"(?<=[.!?])\s+|\n\s*\n|\n(?=[ \t]*(?:[-*] |\d+\. |\|))", prose):
        if len(s.split()) > MAX_SENTENCE:
            hits.append(f"sentence of {len(s.split())} words, max {MAX_SENTENCE}: {s.strip()[:60]!r}")
    for body in re.findall(r"(?ms)^```[ \t]*mermaid[ \t]*\n(.*?)^```", text):
        n = body.count("\n")
        if n > MAX_MERMAID:
            hits.append(f"mermaid diagram of {n} lines, max {MAX_MERMAID}")
    return hits


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", choices=BUDGET, required=True)
    ap.add_argument("file")
    a = ap.parse_args()
    hits = lint(open(a.file, encoding="utf-8").read(), a.kind)
    print("\n".join(hits) or "clean")
    sys.exit(1 if hits else 0)
