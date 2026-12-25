import json
import re

import pytest

from accounts.models import Company
from core import practice_emails
from projects.models import Project
from records.triage_eval import run_once, summarise

pytestmark = pytest.mark.django_db


class Scripted:
    """Answers like a model that knows the practice answers, except where told to be wrong."""

    def __init__(self, wrong=(), limit=None):
        self.wrong = set(wrong)
        self.limit = limit  # Name at most this many events, to test partial credit.
        self.calls = 0

    def embed(self, texts):
        return [[0.0] * 1536 for _ in texts]

    def complete(self, instructions, input):
        self.calls += 1
        subject = re.search(r"^Subject: (.+)$", input, re.M).group(1)
        spec = next(s for s in practice_emails.EMAILS if s["subject"] == subject)
        keys = dict(re.findall(r"^\[(E\d+)\] ([^:]+):", input, re.M))
        keys = {key: title for key, title in keys.items()}
        expect = spec["expect"]
        if spec["key"] in self.wrong:
            return json.dumps({"decision": "new_event", "title": "Something else", "description": "", "reason": "Wrong."})
        if expect["type"] == "not_relevant":
            return json.dumps({"decision": "not_relevant", "reason": "Noise."})
        if expect["type"] == "new":
            return json.dumps({"decision": "new_event", "title": expect["title"], "description": "", "reason": "New."})
        if expect.get("need") == "all" and self.limit == 0:
            return json.dumps({"decision": "new_event", "title": "Progress Meeting No. 18 action items for BuildCo", "description": "", "reason": "Summary."})
        from core import practice_data
        wanted = expect["events"] if expect.get("need") == "all" else expect["events"][:1]
        titles = {e["key"]: e["title"] for e in practice_data.EVENTS}
        # IPC 7 is a payment: the only one open in this scenario, so it's P1.
        chosen = [next(k for k, t in keys.items() if t == titles[key]) if key in titles else "P1" for key in wanted][: self.limit]
        return json.dumps({"decision": "existing_event", "events": chosen, "reason": "Same issue."})


@pytest.fixture
def ai(monkeypatch):
    def use(provider):
        monkeypatch.setattr("records.triage._available_provider", lambda: provider)
        return provider
    return use


def test_a_model_that_knows_the_answers_scores_full_marks(ai):
    provider = ai(Scripted())
    outcomes = run_once()
    assert [o.key for o in outcomes] == [s["key"] for s in practice_emails.EMAILS]
    assert all(o.correct for o in outcomes), [o for o in outcomes if not o.correct]
    # E2 (EI-044) and E3 (IPC 7) share a reference with one seeded event, so they're filed without asking the AI.
    assert provider.calls == len(practice_emails.EMAILS) - 2
    assert {o.key for o in outcomes if o.by_rule} == {"E2", "E3", "E14"}


def test_wrong_answers_are_scored_wrong_and_do_not_derail_later_emails(ai):
    ai(Scripted(wrong={"E1", "E10"}))
    outcomes = {o.key: o for o in run_once()}
    assert not outcomes["E1"].correct and outcomes["E1"].got == "New event (Something else)"
    assert outcomes["E1"].expected == "Unforeseen groundwater at Building D"
    assert not outcomes["E10"].correct
    assert sum(o.correct for o in outcomes.values()) == len(outcomes) - 2


def test_nothing_is_kept(ai):
    ai(Scripted())
    projects, companies = Project.objects.count(), Company.objects.count()
    run_once()
    assert (Project.objects.count(), Company.objects.count()) == (projects, companies)


def test_an_unreachable_ai_is_flagged(ai):
    ai(None)
    outcomes = run_once([practice_emails.EMAILS[0], practice_emails.EMAILS[3]])
    assert not any(o.ai_available for o in outcomes)


def test_summary_counts_each_email_across_runs():
    from records.triage_eval import Outcome

    def run(e1, e2):
        return [Outcome("E1", "", "", "", e1, "", score=float(e1)), Outcome("E2", "", "", "", e2, "", score=float(e2))]

    assert summarise([run(True, False), run(True, True)]) == {
        "per_email": {"E1": 2, "E2": 1}, "correct": 3, "possible": 4, "accuracy": 75.0,
        "long_titles": 0, "new_event_titles": 0,
    }
