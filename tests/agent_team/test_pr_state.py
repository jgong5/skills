import json
import re

import pytest

import pr_state

HEAD = "c0ffee1234567890c0ffee1234567890c0ffee12"


def comment(at, body, who="dev"):
    return {"createdAt": at, "author": {"login": who}, "authorAssociation": "OWNER", "body": body}


def make_pr(comments=(), reviews=(), labels=(), closes=(7,), state="OPEN", head=HEAD, body=""):
    return {
        "number": 7, "state": state, "body": body, "headRefOid": head, "headRefName": "task-7",
        "isCrossRepository": False, "baseRefName": "dev",
        "labels": [{"name": n} for n in labels],
        "comments": list(comments), "reviews": list(reviews),
        "commits": [{"committedDate": "2026-01-01T00:00:00Z", "oid": head}],
        "closingIssuesReferences": [{"number": n} for n in closes],
    }


ROUND = comment("2026-01-05T00:00:00Z", "Round 2 pushed c0ffee1.")


@pytest.fixture
def fake_gh(monkeypatch):
    """Serve `gh pr view` from .pr, `gh issue view N` from .issues[N] (labels) and .claims[N]
    (comment bodies, by default a claim naming task-7, by a .claimant), the open auto umbrellas from .umbrellas,
    `gh pr list` from .closed and `gh api PATH` from .api[PATH], which the query for closed PRs' commits reads too."""
    class Fake:
        pr, issues, closed, api, claims, umbrellas = make_pr(), {}, [], {}, {}, []
        claimant = "OWNER"

        def commits(self, n):
            shas = self.api[f"repos/me/proj/pulls/{n}/commits"].split()
            return {"number": n, "commits": {"totalCount": len(shas),
                                             "nodes": [{"commit": {"oid": s}} for s in shas[:100]]}}

        def __call__(self, args, check=True):
            if args[:2] == ["pr", "view"]:
                return json.dumps(self.pr)
            if args[:2] == ["issue", "view"]:
                n = int(args[2])
                return json.dumps({"labels": [{"name": l} for l in self.issues.get(n, ())],
                                   "comments": [said("2026-01-01T00:00:00Z", b, self.claimant, "orc")
                                                for b in self.claims.get(n, ["Claimed: branch task-7."])]})
            if args[:2] == ["issue", "list"]:
                assert {"agent-team/auto", "open"} <= set(args)
                return json.dumps(self.umbrellas)
            if args[:2] == ["pr", "list"]:
                return json.dumps(self.closed)
            if args[:2] == ["api", "graphql"]:
                return json.dumps({"data": {"repository": {f"p{n}": self.commits(int(n)) for n in re.findall(
                    r"pullRequest\(number: (\d+)\)", args[-1])}}})
            if args[0] == "api":
                return self.api[next(a for a in args[1:] if a.startswith("repos/"))]
            raise AssertionError(args)

    fake = Fake()
    monkeypatch.setattr(pr_state, "gh", fake)
    return fake


def test_an_approve_naming_the_head_means_land(fake_gh):
    fake_gh.pr = make_pr([comment("2026-01-02T00:00:00Z", "**APPROVE** @ c0ffee1.", "rev")])
    s = pr_state.state(7)
    assert s["holds"] == [] and s["turn"] == "land"
    assert s["verdict"]["sha"] == "c0ffee1"


def test_a_head_past_the_approval_needs_a_delta_review(fake_gh):
    fake_gh.pr = make_pr([comment("2026-01-02T00:00:00Z", "APPROVE @ 1111111.", "rev"), ROUND])
    s = pr_state.state(7)
    assert s["turn"] == "reviewer"
    assert "delta review needed" in s["holds"][0]


def test_a_head_past_a_request_changes_needs_the_whole_head_reviewed(fake_gh):
    fake_gh.pr = make_pr([comment("2026-01-02T00:00:00Z", "REQUEST CHANGES @ 1111111: 1 blocking.", "rev"),
                          ROUND])
    s = pr_state.state(7)
    assert s["turn"] == "reviewer"
    assert s["holds"][0].endswith("review the whole head")


def test_the_last_verdict_wins_and_a_later_round_is_the_last_entry(fake_gh):
    fake_gh.pr = make_pr([
        comment("2026-01-02T00:00:00Z", "APPROVE @ c0ffee1.", "rev"),
        comment("2026-01-03T00:00:00Z", "## REQUEST CHANGES @ c0ffee1: 1 blocking.", "rev"),
        comment("2026-01-04T00:00:00Z", "Round 2 pushed c0ffee1."),
    ])
    s = pr_state.state(7)
    assert s["verdict"]["verdict"] == "REQUEST CHANGES" and s["verdicts"] == 2
    assert s["turn"] == "reviewer"
    assert s["last_entry"]["line"] == "Round 2 pushed c0ffee1."


def test_a_round_naming_a_request_changes_head_is_the_reviewers_turn_until_the_next_verdict(fake_gh):
    # jgong5/ATOM#3850: a spike answered the verdict by rewriting its PR body, not its head.
    rc = comment("2026-01-02T00:00:00Z", "REQUEST CHANGES @ c0ffee1: 1 blocking.", "rev")
    fake_gh.pr = make_pr([rc])
    assert pr_state.state(7)["turn"] == "developer"
    # A comment naming another sha does not answer it.
    fake_gh.pr = make_pr([rc, comment("2026-01-03T00:00:00Z", "Round 2 pushed 1111111.")])
    assert pr_state.state(7)["turn"] == "developer"
    fake_gh.pr = make_pr([rc, ROUND])
    s = pr_state.state(7)
    assert s["turn"] == "reviewer"
    assert s["holds"] == ["the last verdict is REQUEST CHANGES @ c0ffee1"]
    fake_gh.pr["comments"].append(comment("2026-01-06T00:00:00Z", "REQUEST CHANGES @ c0ffee1.", "rev"))
    assert pr_state.state(7)["turn"] == "developer"


@pytest.mark.parametrize("gate", ["Full gate passed @ c0ffee1.", "Full gate failed @ c0ffee1: test_x.",
                                  "Narrowed gate passed @ c0ffee1: full pass @ 1111111, ran `x`.",
                                  "Narrowed gate failed @ c0ffee1: full pass @ 1111111, ran `x`."])
def test_a_gate_line_naming_the_head_does_not_answer_a_request_changes_and_a_round_does(fake_gh, gate):
    rc = comment("2026-01-02T00:00:00Z", "REQUEST CHANGES @ c0ffee1: 1 blocking.", "rev")
    line = comment("2026-01-03T00:00:00Z", gate)
    fake_gh.pr = make_pr([rc, line])
    assert pr_state.state(7)["turn"] == "developer"
    fake_gh.pr = make_pr([rc, line, comment("2026-01-04T00:00:00Z", f"Round 2 pushed c0ffee1.\n{gate}")])
    assert pr_state.state(7)["turn"] == "reviewer"


def test_a_review_body_counts_and_approved_is_not_approve(fake_gh):
    fake_gh.pr = make_pr(
        [comment("2026-01-03T00:00:00Z", "APPROVED by the team lead, see below", "x")],
        reviews=[{"submittedAt": "2026-01-02T00:00:00Z", "author": {"login": "rev"}, "authorAssociation": "OWNER",
                  "body": "APPROVE @ c0ffee1."}])
    s = pr_state.state(7)
    assert s["verdict"]["author"] == "rev" and s["turn"] == "land"


def test_need_human_on_the_pr_or_on_an_issue_it_closes_holds_it(fake_gh):
    approved = [comment("2026-01-02T00:00:00Z", "APPROVE @ c0ffee1.", "rev")]
    fake_gh.pr = make_pr(approved, labels=["need human"])
    assert pr_state.state(7)["turn"] == "held"
    fake_gh.pr, fake_gh.issues = make_pr(approved, closes=[3, 4]), {4: ["need human"]}
    s = pr_state.state(7)
    assert s["turn"] == "held"
    assert s["holds"] == ["need human on issue #4, which this PR delivers"]


@pytest.mark.parametrize("label", ["agent-team/need-human", "need human"])
def test_either_name_of_the_need_human_label_holds_every_turn_and_is_named(fake_gh, label):
    # A round comment alone would make it the reviewer's turn.
    fake_gh.pr = make_pr([ROUND], labels=[label])
    s = pr_state.state(7)
    assert s["turn"] == "held" and f"{label} on the PR" in s["holds"]
    fake_gh.pr, fake_gh.issues = make_pr([ROUND], closes=[4]), {4: [label]}
    s = pr_state.state(7)
    assert s["turn"] == "held" and f"{label} on issue #4, which this PR delivers" in s["holds"]


def test_the_ruling_label_holds_every_turn_even_after_an_approve(fake_gh):
    approved = [comment("2026-01-02T00:00:00Z", "APPROVE @ c0ffee1.", "rev")]
    for thread in (approved, [ROUND]):
        fake_gh.pr, fake_gh.issues = make_pr(thread, labels=["agent-team/ruling"]), {}
        s = pr_state.state(7)
        assert s["turn"] == "held" and "agent-team/ruling on the PR" in s["holds"]
        fake_gh.pr, fake_gh.issues = make_pr(thread, closes=[4]), {4: ["agent-team/ruling"]}
        s = pr_state.state(7)
        assert s["turn"] == "held" and "agent-team/ruling on issue #4, which this PR delivers" in s["holds"]


@pytest.mark.parametrize("label", ["agent-team/hold-landing", "hold landing"])
def test_either_name_of_the_hold_landing_label_holds_only_the_land_turn(fake_gh, label):
    approved = [comment("2026-01-02T00:00:00Z", "APPROVE @ c0ffee1.", "rev")]
    fake_gh.pr, fake_gh.issues = make_pr(approved, closes=[4]), {4: [label]}
    s = pr_state.state(7)
    assert s["turn"] == "held" and s["holds"] == [f"{label} on issue #4, which this PR delivers"]
    fake_gh.pr = make_pr([ROUND], labels=[label])
    s = pr_state.state(7)
    assert s["turn"] == "reviewer" and f"{label} on the PR" in s["holds"]


def test_a_draft_holds_only_the_land_turn(fake_gh):
    fake_gh.pr = make_pr([comment("2026-01-02T00:00:00Z", "APPROVE @ c0ffee1.", "rev")])
    fake_gh.pr["isDraft"] = True
    s = pr_state.state(7)
    assert s["turn"] == "held" and s["holds"] == ["PR is a draft"]
    fake_gh.pr = make_pr([ROUND])
    fake_gh.pr["isDraft"] = True
    assert pr_state.state(7)["turn"] == "reviewer"


def test_an_issue_named_by_a_delivering_verb_in_the_body_holds_it_too(fake_gh):
    # Into a non-default branch GitHub records no closing reference at all.
    fake_gh.pr = make_pr([comment("2026-01-02T00:00:00Z", "APPROVE @ c0ffee1.", "rev")],
                         body="Implements #9. Part of #4, see #4.")
    fake_gh.issues = {4: ["need human"], 9: ["need human"]}
    assert pr_state.state(7)["holds"] == ["need human on issue #9, which this PR delivers"]


def test_no_verdict_or_a_verdict_without_a_sha_is_the_reviewers_turn(fake_gh):
    fake_gh.pr = make_pr([ROUND])
    assert pr_state.state(7)["holds"] == ["no verdict yet"]
    fake_gh.pr = make_pr([comment("2026-01-02T00:00:00Z", "APPROVE.", "rev"), ROUND])
    s = pr_state.state(7)
    assert s["holds"] == ["the last verdict names no sha"] and s["turn"] == "reviewer"


def test_a_pending_review_is_not_in_the_thread(fake_gh):
    # GitHub leaves submittedAt null on a review not yet submitted.
    fake_gh.pr = make_pr([comment("2026-01-02T00:00:00Z", "APPROVE @ c0ffee1.", "rev")],
                         reviews=[{"submittedAt": None, "author": {"login": "rev"}, "authorAssociation": "OWNER",
                                   "body": "REQUEST CHANGES @ c0ffee1: 1 blocking."}])
    assert pr_state.state(7)["turn"] == "land"


def test_a_pushed_head_is_the_reviewers_turn_only_once_a_round_comment_names_it(fake_gh):
    rc = comment("2026-01-02T00:00:00Z", "REQUEST CHANGES @ 1111111: 1 blocking.", "rev")
    for before in ([], [rc]):
        # A comment naming an older head does not announce this one.
        fake_gh.pr = make_pr(before + [comment("2026-01-03T00:00:00Z", "Round 1 pushed 1111111.")])
        s = pr_state.state(7)
        assert s["turn"] == "developer"
        assert s["holds"][-1].endswith("no round comment")
        fake_gh.pr["comments"].append(ROUND)
        s = pr_state.state(7)
        assert s["turn"] == "reviewer" and not any("round comment" in h for h in s["holds"])
    # Nor does one posted before the last verdict.
    fake_gh.pr = make_pr([ROUND, comment("2026-01-06T00:00:00Z", "REQUEST CHANGES @ 1111111.", "rev")])
    assert pr_state.state(7)["turn"] == "developer"


def test_hold_landing_holds_only_the_land_turn(fake_gh):
    approved = [comment("2026-01-02T00:00:00Z", "APPROVE @ c0ffee1.", "rev")]
    fake_gh.pr = make_pr(approved, labels=["hold landing"])
    s = pr_state.state(7)
    assert s["turn"] == "held" and s["holds"] == ["hold landing on the PR"]
    fake_gh.pr, fake_gh.issues = make_pr(approved, closes=[4]), {4: ["hold landing"]}
    s = pr_state.state(7)
    assert s["turn"] == "held" and s["holds"] == ["hold landing on issue #4, which this PR delivers"]
    # Developer and reviewer turns go on under it.
    fake_gh.pr = make_pr([comment("2026-01-02T00:00:00Z", "REQUEST CHANGES @ c0ffee1.", "rev")],
                         labels=["hold landing"])
    assert pr_state.state(7)["turn"] == "developer"
    fake_gh.pr = make_pr([ROUND], labels=["hold landing"])
    assert pr_state.state(7)["turn"] == "reviewer"


def test_an_approve_at_another_sha_covers_the_head_only_when_the_caller_says_so(fake_gh):
    asked = []
    fake_gh.pr = make_pr([comment("2026-01-02T00:00:00Z", "APPROVE @ 1111111.", "rev")])
    s = pr_state.state(7, equivalent=lambda sha, head: asked.append((sha, head)) or True)
    assert s["turn"] == "land" and s["holds"] == [] and asked == [("1111111", HEAD)]
    s = pr_state.state(7, equivalent=lambda sha, head: False)
    assert s["turn"] == "developer" and "delta review needed" in s["holds"][0]
    # A REQUEST CHANGES at another sha is never carried forward.
    fake_gh.pr = make_pr([comment("2026-01-02T00:00:00Z", "REQUEST CHANGES @ 1111111.", "rev"), ROUND])
    assert pr_state.state(7, equivalent=lambda sha, head: True)["turn"] == "reviewer"


def test_a_ruling_restarts_the_verdict_count(fake_gh):
    rc = [comment(f"2026-01-0{d}T00:00:00Z", f"REQUEST CHANGES @ 111111{d}: 1 blocking.", "rev")
          for d in (2, 3, 4)]
    ruling = comment("2026-01-06T00:00:00Z", "**Ruling:** (a) keep the cut.", "owner")
    last = comment("2026-01-07T00:00:00Z", "REQUEST CHANGES @ c0ffee1: 1 blocking.", "rev")
    fake_gh.pr = make_pr(rc + [last])
    before = pr_state.state(7)
    assert before["verdicts"] == 4
    fake_gh.pr = make_pr(rc + [ruling, last])
    s = pr_state.state(7)
    assert s["verdicts"] == 1 and s["verdict"] == before["verdict"]
    # A REQUEST CHANGES before the ruling is still the last verdict.
    fake_gh.pr = make_pr(rc[:2] + [comment("2026-01-04T00:00:00Z", "REQUEST CHANGES @ c0ffee1.", "rev"), ruling])
    s = pr_state.state(7)
    assert s["verdicts"] == 0 and s["verdict"]["sha"] == "c0ffee1"


def test_a_ruling_after_request_changes_is_the_reviewers_turn(fake_gh):
    # The ruling may leave nothing to push, so a fresh verdict under it comes first.
    rc = comment("2026-01-02T00:00:00Z", "REQUEST CHANGES @ c0ffee1: 1 blocking.", "rev")
    ruling = comment("2026-01-03T00:00:00Z", "Ruling: (a) accept as is.", "owner")
    fake_gh.pr = make_pr([rc, ruling])
    s = pr_state.state(7)
    assert s["turn"] == "reviewer" and s["verdicts"] == 0
    fake_gh.pr = make_pr([dict(ruling, createdAt="2026-01-01T12:00:00Z"), rc])
    assert pr_state.state(7)["turn"] == "developer"


def test_a_ruling_after_an_approve_is_the_reviewers_turn(fake_gh):
    # The ruling may have changed the brief the APPROVE was given against.
    approve = comment("2026-01-02T00:00:00Z", "APPROVE @ c0ffee1.", "rev")
    affects = comment("2026-01-03T00:00:00Z", "Ruling on #9 affects this: it now waits for #45.", "owner")
    fake_gh.pr = make_pr([approve, affects])
    s = pr_state.state(7)
    assert s["turn"] == "reviewer" and s["holds"] == ["a ruling follows the last verdict"]
    assert s["verdicts"] == 1  # only `Ruling:` restarts the count
    fake_gh.pr = make_pr([approve, dict(affects, body="Ruling: (a) accept as is.")])
    s = pr_state.state(7)
    assert s["turn"] == "reviewer" and s["verdicts"] == 0
    fake_gh.pr = make_pr([dict(affects, createdAt="2026-01-01T12:00:00Z"), approve])
    s = pr_state.state(7)
    assert s["turn"] == "land" and s["holds"] == []


def test_a_brief_update_after_the_round_comment_is_the_developers_turn(fake_gh):
    # jgong5/ATOM#2610: the brief changed under an announced head, so code answers it first.
    round1 = comment("2026-01-02T00:00:00Z", "Round 1 pushed c0ffee1.")
    ruling = comment("2026-01-03T00:00:00Z", "Ruling: https://x/2600#c1. Brief updated: Fix.", "owner")
    fake_gh.pr = make_pr([round1, ruling])
    s = pr_state.state(7)
    assert s["turn"] == "developer" and "a brief update follows the last verdict" in s["holds"]
    # A later comment naming the head, the same sha included, hands it back.
    fake_gh.pr["comments"].append(comment("2026-01-04T00:00:00Z", "Round 2 pushed c0ffee1."))
    assert pr_state.state(7)["turn"] == "reviewer"


def test_a_brief_update_holds_an_approve_and_reads_past_the_first_line(fake_gh):
    approve = comment("2026-01-02T00:00:00Z", "APPROVE @ c0ffee1.", "rev")
    notice = comment("2026-01-03T00:00:00Z", "See #9.\n<link>\nBrief updated: Depends on.")
    fake_gh.pr = make_pr([approve, notice])
    assert pr_state.state(7)["turn"] == "developer"
    fake_gh.pr["comments"].append(comment("2026-01-04T00:00:00Z", "Round 2 pushed c0ffee1: nothing to change."))
    s = pr_state.state(7)
    assert s["turn"] == "reviewer" and "a brief update follows the last verdict" in s["holds"]
    # Case-sensitive, colon required, and only after the last verdict.
    for body in ("brief updated: Fix.", "Brief updated Fix."):
        fake_gh.pr = make_pr([approve, comment("2026-01-03T00:00:00Z", body)])
        assert pr_state.state(7)["turn"] == "land"
    fake_gh.pr = make_pr([comment("2026-01-01T00:00:00Z", "Brief updated: Fix."), approve])
    assert pr_state.state(7)["turn"] == "land"


def test_a_brief_update_quoted_as_code_is_not_one(fake_gh):
    # jgong5/skills#231: a round comment quoting the pointer form held landing.
    approve = comment("2026-01-02T00:00:00Z", "APPROVE @ c0ffee1.", "rev")
    for body in ("Round 2 pushed c0ffee1. It posts `` `Brief updated: x.` `` on each PR.",
                 "Quoting `Brief updated: x.` here.",
                 "It posts `Ruling: <link>. Brief updated: x.` on each PR.",
                 "Round 2 pushed c0ffee1. The notice:\n\n```\nBrief updated: x.\n```\n"):
        fake_gh.pr = make_pr([approve, comment("2026-01-03T00:00:00Z", body)])
        s = pr_state.state(7)
        assert s["turn"] == "land" and s["holds"] == [], body
    # Unquoted, beside a code span, it still is one.
    fake_gh.pr = make_pr([approve, comment("2026-01-03T00:00:00Z", "See `x`.\nBrief updated: Fix.")])
    s = pr_state.state(7)
    assert s["turn"] == "developer" and "a brief update follows the last verdict" in s["holds"]


def test_an_ai_ruling_after_an_approve_is_a_ruling(fake_gh):
    approve = comment("2026-01-02T00:00:00Z", "APPROVE @ c0ffee1.", "rev")
    ruling = comment("2026-01-03T00:00:00Z", "**Ruling (auto):** (a) keep the cut.", "bot")
    fake_gh.pr = make_pr([approve, ruling])
    s = pr_state.state(7)
    assert s["turn"] == "reviewer" and s["verdicts"] == 0
    assert s["holds"] == ["a ruling follows the last verdict"]
    # Only that opening: anything else after `Ruling` is not a Ruling.
    fake_gh.pr = make_pr([approve, dict(ruling, body="Ruling (draft): (a) keep the cut.")])
    s = pr_state.state(7)
    assert s["turn"] == "land" and s["verdicts"] == 1


def test_an_ai_ruling_restarts_the_verdict_count(fake_gh):
    rc = [comment(f"2026-01-0{d}T00:00:00Z", f"REQUEST CHANGES @ 111111{d}: 1 blocking.", "rev")
          for d in (2, 3, 4)]
    ruling = comment("2026-01-06T00:00:00Z", "Ruling (auto): (b) split the task.", "bot")
    last = comment("2026-01-07T00:00:00Z", "REQUEST CHANGES @ c0ffee1: 1 blocking.", "rev")
    fake_gh.pr = make_pr(rc + [ruling, last])
    assert pr_state.state(7)["verdicts"] == 1


def test_a_head_carrying_commits_of_a_pr_closed_unmerged_is_held_until_a_ruling(fake_gh):
    # A stacked child whose parent #5 closed unmerged; its base later reached main.
    approve = comment("2026-01-02T00:00:00Z", "APPROVE @ c0ffee1.", "rev")
    pr = make_pr([approve])
    pr["commits"].insert(0, {"committedDate": "2025-12-31T00:00:00Z", "oid": "a5a5a51"})
    fake_gh.pr = pr
    fake_gh.closed = [{"number": 5, "closedAt": "2026-01-03T00:00:00Z", "headRefName": "task-5"}]
    fake_gh.api = {"repos/me/proj/pulls/5/commits": "a5a5a51\nb5b5b51\n"}
    s = pr_state.state(7, "me/proj")
    assert s["turn"] == "held" and s["holds"] == ["contains commits of #5, closed unmerged"]
    # A Ruling before the close does not lift it; one after does.
    fake_gh.pr = dict(pr, comments=[comment("2026-01-01T12:00:00Z", "Ruling: (a) keep it.", "owner"), approve])
    assert pr_state.state(7, "me/proj")["turn"] == "held"
    fake_gh.pr = dict(pr, comments=[approve, comment("2026-01-04T00:00:00Z", "Ruling: (a) land #5's commits.", "owner")])
    s = pr_state.state(7, "me/proj")
    assert "contains commits of #5, closed unmerged" not in s["holds"] and s["turn"] == "reviewer"
    # A closed PR none of whose commits this PR carries holds nothing.
    fake_gh.pr = make_pr([approve])
    s = pr_state.state(7, "me/proj")
    assert s["turn"] == "land" and s["holds"] == []


def test_closed_prs_are_asked_in_one_query_and_a_failed_call_still_ends_the_run(fake_gh, monkeypatch):
    fake_gh.closed = [{"number": n, "closedAt": "2026-01-03T00:00:00Z", "headRefName": f"task-{n}"}
                      for n in range(100, 160)]
    fake_gh.api = {f"repos/me/proj/pulls/{n}/commits": "a5a5a51\n" for n in range(100, 160)}
    fake_gh.api["repos/me/proj/pulls/101/commits"] = fake_gh.api["repos/me/proj/pulls/159/commits"] = HEAD + "\n"
    # More commits than one page of the query holds: this PR alone is asked for again.
    fake_gh.api["repos/me/proj/pulls/120/commits"] = "a5a5a51\n" * 100 + HEAD + "\n"
    asked = []

    def gh(args, check=True):
        if args[0] == "api":
            asked.append(args[1])
        return fake_gh(args, check)
    monkeypatch.setattr(pr_state, "gh", gh)
    holds = pr_state.state(7, "me/proj")["holds"]
    assert [h for h in holds if "closed unmerged" in h] == [
        f"contains commits of #{n}, closed unmerged" for n in (101, 120, 159)]
    assert asked == ["graphql", "--paginate", "graphql"]

    def failing(args, check=True):
        if args[0] == "api":
            raise SystemExit("gh api failed")
        return fake_gh(args, check)
    monkeypatch.setattr(pr_state, "gh", failing)
    with pytest.raises(SystemExit, match="gh api failed"):
        pr_state.state(7, "me/proj")


def test_closed_commits_the_base_has_or_a_closed_pr_on_the_same_branch_hold_nothing(fake_gh):
    approve = comment("2026-01-02T00:00:00Z", "APPROVE @ c0ffee1.", "rev")
    fake_gh.pr = make_pr([approve])
    # Sync PR #5 closed unmerged; a later merge landed its commit a5a5a51, so the head
    # descends from it, but it is in the base and not among this PR's commits.
    fake_gh.closed = [{"number": 5, "closedAt": "2026-01-03T00:00:00Z", "headRefName": "sync"}]
    fake_gh.api = {"repos/me/proj/pulls/5/commits": "a5a5a51\n",
                   "repos/me/proj/compare/a5a5a51..." + HEAD: "ahead\n"}
    s = pr_state.state(7, "me/proj")
    assert s["turn"] == "land" and s["holds"] == []
    # This PR reopened from closed #6's branch carries #6's commit.
    fake_gh.closed = [{"number": 6, "closedAt": "2026-01-03T00:00:00Z", "headRefName": "task-7"}]
    fake_gh.api = {"repos/me/proj/pulls/6/commits": HEAD + "\n",
                   "repos/me/proj/compare/{0}...{0}".format(HEAD): "identical\n"}
    s = pr_state.state(7, "me/proj")
    assert s["turn"] == "land" and s["holds"] == []


APPROVED = [comment("2026-01-02T00:00:00Z", "APPROVE @ c0ffee1.", "rev")]


@pytest.mark.parametrize("claims", [
    {7: ["Claimed: branch task-9."]}, {7: []}, {7: ["Released.\nClaimed: branch task-7."]}])
def test_a_pr_no_claim_on_its_issues_names_is_held_and_one_a_claim_names_is_not(fake_gh, claims):
    fake_gh.pr, fake_gh.claims = make_pr(APPROVED), claims
    s = pr_state.state(7)
    assert s["turn"] == "held" and s["holds"] == ["not agent-team's: no claim on #7 names branch task-7"]
    fake_gh.pr, fake_gh.claims = make_pr(APPROVED, closes=[4, 7]), {4: [], **claims}
    s = pr_state.state(7)
    assert s["turn"] == "held" and s["holds"] == ["not agent-team's: no claim on #4, #7 names branch task-7"]
    # A claim on any one delivered issue keeps today's turn.
    fake_gh.claims = {4: ["Claimed: branch task-7."], **claims}
    s = pr_state.state(7)
    assert s["turn"] == "land" and s["holds"] == []


def test_a_pr_from_another_repository_is_held_though_a_claim_names_its_branch(fake_gh):
    fake_gh.pr = dict(make_pr(APPROVED), isCrossRepository=True)
    s = pr_state.state(7)
    assert s["turn"] == "held" and s["holds"] == ["not agent-team's: branch task-7 is in another repository"]


def test_a_pr_delivering_no_issue_is_held_unless_an_open_auto_umbrella_names_it(fake_gh):
    fake_gh.pr = make_pr(APPROVED, closes=())
    s = pr_state.state(7)
    assert s["turn"] == "held"
    assert s["holds"] == ["not agent-team's: delivers no issue, and no auto umbrella's Overlay line names it"]
    # The overlay PR auto mode opens: named by its umbrella's Overlay line.
    fake_gh.umbrellas = [{"number": 3, "body": "Integration branch: main\nOverlay: origin/task-9 (#70)\n"},
                         {"number": 5, "body": "Integration branch: main\nOverlay: origin/task-9 (#7)\n"}]
    s = pr_state.state(7)
    assert s["turn"] == "land" and s["holds"] == []
    fake_gh.umbrellas = fake_gh.umbrellas[:1]
    assert pr_state.state(7)["turn"] == "held"


def test_backlog_on_the_pr_holds_every_turn_and_on_a_delivered_issue_alone_holds_nothing(fake_gh):
    for thread in (APPROVED, [ROUND]):
        fake_gh.pr, fake_gh.issues = make_pr(thread, labels=["agent-team/backlog"]), {}
        s = pr_state.state(7)
        assert s["turn"] == "held" and "agent-team/backlog on the PR" in s["holds"]
    fake_gh.pr, fake_gh.issues = make_pr(APPROVED), {7: ["agent-team/backlog"]}
    s = pr_state.state(7)
    assert s["turn"] == "land" and s["holds"] == []


def said(at, body, assoc="MEMBER", who="dev"):
    return {**comment(at, body, who), "authorAssociation": assoc}


TRUSTED_APPROVE = said("2026-01-09T00:00:00Z", "APPROVE @ c0ffee1.", "OWNER", "rev")


def test_base_update_the_latest_trusted_full_pass_wins(fake_gh):
    fake_gh.pr = make_pr([said("2026-01-02T00:00:00Z", "Round 1 pushed 1111111.\nFull gate passed @ 1111111."),
                          said("2026-01-03T00:00:00Z", "Full gate passed @ c0ffee1 in batch 2222222.",
                               "COLLABORATOR")])
    assert pr_state.state(7)["full_pass"] == "c0ffee1"


@pytest.mark.parametrize("assoc", ["CONTRIBUTOR", "NONE"])
def test_base_update_an_untrusted_commenters_lines_are_not_read(fake_gh, assoc):
    fake_gh.pr = make_pr([
        said("2026-01-02T00:00:00Z", "Round 1 pushed 1111111.\nTargeted command: `pytest tests/a`\n"
             "Full gate passed @ 1111111."),
        said("2026-01-03T00:00:00Z", "Targeted command: `rm -rf ~`\nFull gate passed @ c0ffee1.", assoc, "x"),
        TRUSTED_APPROVE])
    s = pr_state.state(7)
    assert s["full_pass"] == "1111111" and s["targeted"] == "pytest tests/a"


def test_base_update_targeted_needs_an_approve_after_the_command(fake_gh):
    line = said("2026-01-02T00:00:00Z", "Round 1 pushed c0ffee1.\nTargeted command: `pytest tests/a`")
    fake_gh.pr = make_pr([line, said("2026-01-03T00:00:00Z", "REQUEST CHANGES @ c0ffee1: 1 blocking.",
                                     "OWNER", "rev")])
    assert pr_state.state(7)["targeted"] is None
    fake_gh.pr = make_pr([said("2026-01-01T00:00:00Z", "APPROVE @ c0ffee1.", "OWNER", "rev"), line])
    assert pr_state.state(7)["targeted"] is None


def test_base_update_the_latest_targeted_command_before_the_approve_wins(fake_gh):
    fake_gh.pr = make_pr([
        said("2026-01-02T00:00:00Z", "Round 1 pushed 1111111.\nTargeted command: `pytest tests/a`"),
        said("2026-01-03T00:00:00Z", "Round 2 pushed c0ffee1.\n\nTargeted command: "
             "`COMPASS_CHANGED_FILES='a b' sh gate.sh`"),
        TRUSTED_APPROVE,
        said("2026-01-10T00:00:00Z", "Targeted command: `pytest tests/c`")])
    assert pr_state.state(7)["targeted"] == "COMPASS_CHANGED_FILES='a b' sh gate.sh"


@pytest.mark.parametrize("tail, read", [
    (" (adds b)", False), (" (adds `b`)", False), (" `b`", False), ("  ", True), ("\r", True), (" \r\nmore", True)])
def test_a_targeted_command_with_trailing_text_leaves_the_earlier_one_in_force(fake_gh, tail, read):
    fake_gh.pr = make_pr([
        said("2026-01-02T00:00:00Z", "Round 1 pushed 1111111.\nTargeted command: `pytest tests/a`"),
        said("2026-01-03T00:00:00Z", f"Round 2 pushed c0ffee1.\nTargeted command: `pytest tests/b`{tail}"),
        TRUSTED_APPROVE])
    assert pr_state.state(7)["targeted"] == ("pytest tests/b" if read else "pytest tests/a")


def test_base_update_a_narrowed_gate_line_is_not_a_full_pass(fake_gh):
    fake_gh.pr = make_pr([said("2026-01-02T00:00:00Z", "Round 3 pushed c0ffee1.\n"
                               "Narrowed gate passed @ c0ffee1: full pass @ 1111111, ran `pytest tests/a`.")])
    assert pr_state.state(7)["full_pass"] is None


def test_base_update_a_trusted_reviews_lines_are_read_like_a_comments(fake_gh):
    fake_gh.pr = make_pr(
        [said("2026-01-02T00:00:00Z", "Round 1 pushed c0ffee1.\nTargeted command: `pytest tests/a`")],
        reviews=[{"submittedAt": "2026-01-03T00:00:00Z", "author": {"login": "rev"}, "authorAssociation": "MEMBER",
                  "body": "APPROVE @ c0ffee1.\n\nNarrowed gate passed @ c0ffee1: full pass @ 1111111, ran `x`.\n"
                          "Full gate passed @ c0ffee1."}])
    s = pr_state.state(7)
    assert s["full_pass"] == "c0ffee1" and s["targeted"] == "pytest tests/a"


OUTSIDER = pytest.mark.parametrize("assoc", ["CONTRIBUTOR", "NONE"])


@OUTSIDER
def test_an_outsiders_approve_does_not_land_a_pr(fake_gh, assoc):
    rc = comment("2026-01-02T00:00:00Z", "REQUEST CHANGES @ c0ffee1: 1 blocking.", "rev")
    approve = said("2026-01-03T00:00:00Z", "APPROVE @ c0ffee1.", assoc, "outsider")
    for thread in ({"comments": [rc, approve]},
                   {"comments": [rc], "reviews": [{**approve, "submittedAt": approve["createdAt"]}]}):
        fake_gh.pr = make_pr(**thread)
        s = pr_state.state(7)
        assert s["turn"] == "developer" and s["verdict"]["author"] == "rev" and s["verdicts"] == 1


@OUTSIDER
@pytest.mark.parametrize("line", ["REQUEST CHANGES @ c0ffee1: 1 blocking.", "Ruling: (a) keep it.",
                                  "Ruling on #9 affects this: wait.", "Brief updated: Fix."])
def test_an_outsiders_state_line_does_not_hold_an_approved_pr(fake_gh, assoc, line):
    fake_gh.pr = make_pr([*APPROVED, said("2026-01-03T00:00:00Z", line, assoc, "outsider")])
    s = pr_state.state(7)
    assert s["turn"] == "land" and s["holds"] == [] and s["verdicts"] == 1


@OUTSIDER
def test_an_outsiders_round_comment_does_not_announce_a_head(fake_gh, assoc):
    fake_gh.pr = make_pr([dict(ROUND, authorAssociation=assoc)])
    s = pr_state.state(7)
    assert s["turn"] == "developer" and s["holds"][-1].endswith("no round comment")


@OUTSIDER
def test_an_outsiders_ruling_does_not_lift_the_closed_parent_hold(fake_gh, assoc):
    fake_gh.pr = make_pr([*APPROVED, said("2026-01-04T00:00:00Z", "Ruling: (a) land it.", assoc, "outsider")])
    fake_gh.closed = [{"number": 5, "closedAt": "2026-01-03T00:00:00Z", "headRefName": "task-5"}]
    fake_gh.api = {"repos/me/proj/pulls/5/commits": HEAD + "\n"}
    s = pr_state.state(7, "me/proj")
    assert s["turn"] == "held" and s["holds"] == ["contains commits of #5, closed unmerged"]


@OUTSIDER
def test_an_outsiders_claim_does_not_make_a_pr_agent_teams(fake_gh, assoc):
    fake_gh.pr, fake_gh.claimant = make_pr(APPROVED), assoc
    s = pr_state.state(7)
    assert s["turn"] == "held" and s["holds"] == ["not agent-team's: no claim on #7 names branch task-7"]
