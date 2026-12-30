"""Figures with no source and risky wording are shown before publishing, and can still be published."""
import pytest

from audit.models import AuditLog
from drafting import checks
from drafting.models import Draft
from drafting.test_publishing import claim, publish

pytestmark = pytest.mark.django_db


def test_a_figure_from_nowhere_is_shown_with_its_sentence(site, user, script):
    draft = claim(site, user, script, text="The slewing gearbox failed on 9 December and cost us AED 48,000 over 14 days.")
    response = publish(user, draft)
    assert response.status_code == 409
    assert [found["figure"] for found in response.json()["warnings"]["figures"]] == ["AED 48,000", "14 days"]
    assert publish(user, draft, override=True).status_code == 201
    entry = AuditLog.objects.get(action="draft.published")
    assert entry.before_after["warning_count"] == 2 and entry.before_after["private_details"]["figures"]


def test_what_threadline_holds_counts_as_a_source(site, user, script):
    from datetime import date

    from tracking import sending

    sending.mark_sent(user, site.event.project, kind="notice", title="Notice: crane", sent_on=date(2026, 12, 11), event=site.event)
    draft = claim(site, user, script, text="We refer to our notice of 11 December 2026.")
    assert checks.figures(draft) == []


@pytest.mark.parametrize("text,why", [
    ("We accept full responsibility for the delay.", "It may take the blame"),
    ("The delay was due to our error.", "It may take the blame"),
    ("We hereby waive any claim for this.", "It may give up a right"),
    ("This will be done at no extra cost to the Employer.", "It may give up a right"),
    ("We accept this in full and final settlement.", "It may close the matter for good"),
])
def test_wording_that_could_cost_you_is_shown(site, user, script, text, why):
    found = checks.wording(claim(site, user, script, text=text))
    assert found[0]["why"] == why and found[0]["words"].lower() in text.lower()


def test_ordinary_wording_is_left_alone(site, user, script):
    text = "We do not accept that we caused no delay to others, and we reserve all our rights."
    assert checks.wording(claim(site, user, script, text="The Engineer failed to answer, and we reserve all our rights.")) == []
    assert checks.wording(claim(site, user, script, text=text))  # Close enough to a mistake to look at.


def test_a_notice_with_no_clause_is_shown(site, user, script):
    draft = claim(site, user, script)
    assert checks.wording(draft) == []
    Draft.objects.filter(pk=draft.pk).update(kind="notice")
    draft.refresh_from_db()
    assert checks.wording(draft)[0]["why"] == "It doesn't name a clause"
