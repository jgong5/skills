import json

import pytest

import ruler

URL = "https://github.com/o/r"


def comment(at, body, n, k, by="OWNER"):
    return {"createdAt": at, "body": body, "authorAssociation": by, "url": f"{URL}/issues/{n}#issuecomment-{k}"}


def issue(n, assignees=(), comments=()):
    return {"number": n, "title": "Brief", "body": "", "url": f"{URL}/issues/{n}",
            "createdAt": "2026-01-01T00:00:00Z", "assignees": [{"login": a} for a in assignees], "comments": list(comments)}


def pr(n, title="Work", body="", assignees=(), comments=()):
    return dict(issue(n, assignees, comments), title=title, body=body, url=f"{URL}/pull/{n}")


@pytest.fixture
def fake_gh(monkeypatch):
    """Serve `gh issue view N` from .items[N], `gh pr list` from the PRs there, reviews from .reviews[N],
    and the REST read of N, listed in .reads, with its author's association from .authors[N], else OWNER."""
    class Fake:
        items, reviews, authors, reads = {}, {}, {}, []

        def __call__(self, args, check=True):
            if args[:2] == ["issue", "view"]:
                return json.dumps(self.items[int(args[2])])
            if args[:2] == ["pr", "list"]:
                return json.dumps([i for i in self.items.values() if "/pull/" in i["url"]])
            if args[0] == "api" and "/issues/" in args[1]:
                n = int(args[1].split("/")[-1])
                self.reads.append(n)
                return json.dumps({"number": n, "author_association": self.authors.get(n, "OWNER")})
            if args[0] == "api":
                return json.dumps(self.reviews.get(int(args[1].split("/")[-2]), []))
            raise AssertionError(args)

    fake = Fake()
    monkeypatch.setattr(ruler, "gh", fake)
    return fake


def test_a_lone_assignee_rules_an_issue_with_no_request(fake_gh):
    fake_gh.items = {5: issue(5, ["alice"], [comment("2026-01-01T00:00:00Z", "Claimed: branch task-5.", 5, 1)])}
    assert ruler.ruler(5) == {"item": 5, "ruler": "alice", "source": "assignee",
                              "assignees": ["alice"], "request": None}


def test_no_assignee_or_several_leave_the_ruler_null(fake_gh):
    fake_gh.items = {5: issue(5)}
    assert ruler.ruler(5)["source"] == "unassigned" and ruler.ruler(5)["ruler"] is None
    fake_gh.items = {5: issue(5, ["alice", "bob"])}
    r = ruler.ruler(5)
    assert (r["ruler"], r["source"], r["assignees"]) == (None, "multiple-assignees", ["alice", "bob"])


def test_a_request_naming_a_login_overrides_the_assignee(fake_gh):
    ask = comment("2026-01-02T00:00:00Z", "**Needs ruling from @carol:** which API?", 5, 2)
    fake_gh.items = {5: issue(5, ["alice"], [ask])}
    assert ruler.ruler(5) == {"item": 5, "ruler": "carol", "source": "request",
                              "assignees": ["alice"], "request": ask["url"]}


def test_the_latest_request_wins_and_an_owner_request_falls_back_to_the_assignee(fake_gh):
    later = comment("2026-01-03T00:00:00Z", "Needs owner ruling: which API?", 5, 3)
    fake_gh.items = {5: issue(5, ["alice"], [
        later, comment("2026-01-02T00:00:00Z", "Needs ruling from @carol: which API?", 5, 2)])}
    r = ruler.ruler(5)
    assert (r["ruler"], r["source"], r["request"]) == ("alice", "assignee", later["url"])


def test_a_request_after_a_state_sentence_counts_and_one_in_a_code_span_does_not(fake_gh):
    ask = comment("2026-01-02T00:00:00Z", "Part of #3256. Needs ruling from @carol: which form?", 5, 2)
    fake_gh.items = {5: issue(5, ["alice"], [ask])}
    r = ruler.ruler(5)
    assert (r["ruler"], r["source"], r["request"]) == ("carol", "request", ask["url"])
    fake_gh.items[5]["comments"].append(
        comment("2026-01-03T00:00:00Z", "Quoting `Part of #1. Needs ruling from @dave:` as the form.", 5, 3))
    assert ruler.ruler(5)["ruler"] == "carol"


def test_a_body_request_counts_until_a_later_comment_request_and_one_in_details_does_not(fake_gh):
    fake_gh.items = {5: dict(issue(5, ["alice"]), body="Needs ruling from @carol: which form?\n\nWhy.")}
    assert (ruler.ruler(5)["ruler"], ruler.ruler(5)["request"]) == ("carol", f"{URL}/issues/5")
    fake_gh.items[5]["comments"] = [comment("2026-01-02T00:00:00Z", "Needs ruling from @dave: still?", 5, 2)]
    assert ruler.ruler(5)["ruler"] == "dave"
    fake_gh.items = {5: dict(issue(5, ["alice"]), body=(
        "Fixed by #7.\n\n<details><summary>History</summary>\n\nNeeds ruling from @carol: which?\n</details>"))}
    assert (ruler.ruler(5)["ruler"], ruler.ruler(5)["request"]) == ("alice", None)


def test_a_request_in_a_delivering_prs_thread_counts_and_a_notice_does_not(fake_gh):
    fake_gh.items = {
        5: issue(5, ["alice"]),
        8: pr(8, body="Closes #5.", comments=[
            comment("2026-01-02T00:00:00Z", "Needs ruling from @carol: keep it?", 8, 2),
            comment("2026-01-04T00:00:00Z", "Ruling on #5 affects this: re-review.", 8, 4)]),
        9: pr(9, title="Something else (#6)", comments=[
            comment("2026-01-05T00:00:00Z", "Needs ruling from @dave: unrelated", 9, 5)]),
    }
    r = ruler.ruler(5)
    assert (r["ruler"], r["request"]) == ("carol", f"{URL}/issues/8#issuecomment-2")
    # A review counts, and a PR named in the title delivers as much as one named in the body.
    fake_gh.items[9]["title"] = "agent-team: add a thing (#5)"
    fake_gh.reviews = {9: [{"submitted_at": "2026-01-03T00:00:00Z", "html_url": f"{URL}/pull/9#r1", "author_association": "OWNER",
                            "body": "Needs ruling from @erin: merge or split?"},
                           {"submitted_at": None, "html_url": f"{URL}/pull/9#r2", "author_association": "OWNER",
                            "body": "Needs ruling from @frank: pending, not posted"}]}
    fake_gh.items[9]["comments"] = []
    assert ruler.ruler(5)["ruler"] == "erin"


def test_a_pr_stands_for_the_issue_it_delivers_or_for_itself(fake_gh):
    fake_gh.items = {5: issue(5, ["alice"]), 8: pr(8, body="Fixes #5.", assignees=["bob"])}
    assert ruler.ruler(8)["item"] == 5 and ruler.ruler(8)["ruler"] == "alice"
    fake_gh.items = {8: pr(8, body="Part of #5.", assignees=["bob"])}
    assert ruler.ruler(8) == {"item": 8, "ruler": "bob", "source": "assignee",
                              "assignees": ["bob"], "request": None}


def test_a_pr_delivering_several_issues_exits_2_naming_them(fake_gh, capsys):
    fake_gh.items = {8: pr(8, title="Fix #4", body="Closes #5. Resolves #6.")}
    with pytest.raises(SystemExit) as e:
        ruler.ruler(8)
    assert e.value.code == 2
    assert "#4, #5, #6" in capsys.readouterr().err


OUTSIDERS = pytest.mark.parametrize("by", ["NONE", "CONTRIBUTOR"])
ASK = "Needs ruling from @x: which form?"


@OUTSIDERS
def test_an_outsiders_comment_never_names_the_ruler(fake_gh, by):
    ask = comment("2026-01-02T00:00:00Z", "Needs ruling from @carol: which form?", 5, 2, "MEMBER")
    fake_gh.items = {5: issue(5, ["alice"], [ask, comment("2026-01-03T00:00:00Z", ASK, 5, 3, by)])}
    assert (ruler.ruler(5)["ruler"], ruler.ruler(5)["request"]) == ("carol", ask["url"])


@OUTSIDERS
def test_an_outsiders_review_never_names_the_ruler(fake_gh, by):
    fake_gh.items = {5: issue(5, ["alice"]), 8: pr(8, body="Closes #5.")}
    review = {"submitted_at": "2026-01-03T00:00:00Z", "html_url": f"{URL}/pull/8#r1", "body": ASK}
    fake_gh.reviews = {8: [dict(review, author_association=by)]}
    assert (ruler.ruler(5)["ruler"], ruler.ruler(5)["request"]) == ("alice", None)
    fake_gh.reviews = {8: [dict(review, author_association="MEMBER")]}
    assert ruler.ruler(5)["ruler"] == "x"


@OUTSIDERS
def test_an_outsiders_issue_body_never_names_the_ruler(fake_gh, by):
    fake_gh.items = {5: dict(issue(5, ["alice"]), body=ASK)}
    fake_gh.authors = {5: by}
    assert (ruler.ruler(5)["ruler"], ruler.ruler(5)["request"]) == ("alice", None)
    fake_gh.authors = {5: "MEMBER"}
    assert (ruler.ruler(5)["ruler"], ruler.ruler(5)["request"]) == ("x", f"{URL}/issues/5")


@OUTSIDERS
def test_an_outsiders_delivering_pr_body_never_names_the_ruler(fake_gh, by):
    fake_gh.items = {5: issue(5, ["alice"]), 8: pr(8, body=f"Closes #5. {ASK}")}
    fake_gh.authors = {8: by}
    assert (ruler.ruler(5)["ruler"], ruler.ruler(5)["request"]) == ("alice", None)
    fake_gh.authors = {8: "MEMBER"}
    assert (ruler.ruler(5)["ruler"], ruler.ruler(5)["request"]) == ("x", f"{URL}/pull/8")


def test_only_a_body_that_asks_is_checked_for_an_outsider(fake_gh):
    fake_gh.reads = []
    fake_gh.items = {5: dict(issue(5, ["alice"]), body=f"Why.\n\n{ASK}"), 8: pr(8, body="Closes #5.")}
    assert ruler.ruler(5)["ruler"] == "alice" and fake_gh.reads == []
    fake_gh.items[5]["body"] = ASK
    assert ruler.ruler(5)["ruler"] == "x" and fake_gh.reads == [5]
