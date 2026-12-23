#!/usr/bin/env python3
"""Who rules an item, read from its threads and assignees.

Usage: ruler.py N [--repo OWNER/NAME]

An item is an issue plus every open PR that delivers it: the PR's title names
#N, or its body does with a delivering verb, as pr_state.py reads it. N may be
a PR: the issue it delivers is the item, a PR delivering none is an item
alone, and a PR delivering several exits 2 naming them.

A request line is the first line of a member's body, comment or review
holding `Needs owner ruling:` or `Needs ruling from @<login>:` as a sentence:
at the line's start or after `.`, `!` or `?` and whitespace, outside a code
span. It counts only when its author's association is OWNER, MEMBER or
COLLABORATOR, since anyone can open an issue or comment on a public
repository. A body counts at its creation time, so any later comment request
wins, and only its first line is read: a request further down, as in
`<details>`, is history. When the latest one names a login, that login rules
(source `request`); otherwise the issue's, or the lone PR's, single assignee
does (`assignee`), and with none or several the ruler is null (`unassigned`,
`multiple-assignees`). `Ruling on #N affects this:` is a notice, not a request.

Prints JSON: item, ruler, source, assignees, and request, the URL of the
latest request line or null.
"""

import argparse
import json
import re
import sys

from pr_state import CODE, DELIVERS, TRUSTED, first_line, gh, trusted

REQUEST = re.compile(r"(?:^|[.!?]\s+)Needs (?:owner ruling|ruling from @([\w-]+)):")
TITLE_REF = re.compile(r"#(\d+)\b")
ITEM = "number,title,body,url,createdAt,assignees,comments"


def delivered(pr):
    return {int(n) for n in TITLE_REF.findall(pr["title"]) + DELIVERS.findall(pr.get("body") or "")}


def asks(body):
    """The request line's match on the body's first line, or None."""
    return REQUEST.search(CODE.sub("code", first_line(body)))


def entries(threads, prs, repo):
    """(time, url, body) by trusted authors: comments in `threads`, submitted reviews on `prs`, bodies that ask."""
    api = f"repos/{repo or '{owner}/{repo}'}"
    out = [(c["createdAt"], c["url"], c["body"]) for t in threads for c in trusted(t["comments"])]
    # gh's --json names no association for a body, so one that asks costs a REST read.
    out += [(t["createdAt"], t["url"], t["body"]) for t in threads if asks(t["body"])
            and json.loads(gh(["api", f"{api}/issues/{t['number']}"]))["author_association"] in TRUSTED]
    for pr in prs:
        # Reads the first 100 reviews per PR; a longer review list needs --paginate.
        reviews = json.loads(gh(["api", f"{api}/pulls/{pr['number']}/reviews?per_page=100"]))
        out += [(r["submitted_at"], r["html_url"], r["body"]) for r in reviews
                if r.get("submitted_at") and r["author_association"] in TRUSTED]
    return sorted(out)


def ruler(n, repo=None):
    r = ["-R", repo] if repo else []
    item = json.loads(gh(["issue", "view", str(n), "--json", ITEM, *r]))
    if "/pull/" in item["url"]:
        issues = sorted(delivered(item))
        if len(issues) > 1:
            print(f"#{n} delivers several issues: {', '.join(f'#{i}' for i in issues)}", file=sys.stderr)
            sys.exit(2)
        if issues:
            item = json.loads(gh(["issue", "view", str(issues[0]), "--json", ITEM, *r]))
    if "/pull/" in item["url"]:
        threads = prs = [item]
    else:
        open_prs = json.loads(gh(["pr", "list", "--state", "open", "--limit", "1000",
                                  "--json", "number,title,body,url,createdAt,comments", *r]))
        prs = [p for p in open_prs if item["number"] in delivered(p)]
        threads = [item, *prs]
    requests = [(url, m) for _, url, body in entries(threads, prs, repo) if (m := asks(body))]
    assignees = [a["login"] for a in item["assignees"]]
    request = requests[-1][0] if requests else None
    if requests and requests[-1][1].group(1):
        who, source = requests[-1][1].group(1), "request"
    elif len(assignees) == 1:
        who, source = assignees[0], "assignee"
    else:
        who, source = None, "multiple-assignees" if assignees else "unassigned"
    return {"item": item["number"], "ruler": who, "source": source, "assignees": assignees, "request": request}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("n", type=int)
    ap.add_argument("--repo")
    a = ap.parse_args()
    print(json.dumps(ruler(a.n, a.repo), indent=1))
