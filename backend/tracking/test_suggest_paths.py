"""What the AI may suggest at each point, and what's dropped because the records say otherwise."""
from datetime import date

import pytest
from django.utils import timezone

from conftest import api_client
from drafting.conftest import Script
from projects.models import MailboxConnection, ProjectMembership
from records import services
from records.models import AISuggestion, EmailDetail, Item
from tracking import disputes, issues, milestones, sending, suggestions, variations, whats_next
from tracking.models import SentRecord
from tracking.suggest_ai import suggest_for_event

TODAY = date(2026, 12, 26)


@pytest.fixture(autouse=True)
def setting(monkeypatch, project, user):
    monkeypatch.setattr(timezone, "localdate", lambda *args: TODAY)
    monkeypatch.setattr("tracking.suggest_ai.contract_strategy", lambda provider: type("None_", (), {"passages": lambda self, project, words: []})())
    ProjectMembership.objects.create(project=project, user=user, role="manager")


@pytest.fixture
def email(project, user):
    mailbox = MailboxConnection.objects.create(project=project, user=user, address="ruby@gulf.test", connected_at=timezone.now())

    def make(event, body, on=date(2026, 12, 24), sent=False):
        item = Item.objects.create(project=project, owner=user, type="email", title="An email", body=body, occurred_at=services._noon_utc(on))
        EmailDetail.objects.create(item=item, mailbox=mailbox, graph_message_id=str(item.pk), internet_message_id=f"{item.pk}@x", direction="sent" if sent else "received", from_to_cc={})
        services.file_item(user, item, [event])
        return item

    return make


@pytest.fixture
def variation(project, user):
    return variations.add(user, project, "Lobby stone", instructed_on=date(2026, 12, 3))


@pytest.fixture
def claim(project, user):
    event = services.create_event(user, project, title="Gate shut", type="access_delay", aware_on=date(2026, 11, 1))
    sending.mark_sent(user, project, kind="notice", title="Notice", sent_on=date(2026, 11, 5), event=event)
    issues.decide_claim(user, event.issues.get(), True)
    return event.issues.get()


def claim_sent(user, issue):
    sending.mark_sent(user, issue.project, kind="claim", title="Claim", sent_on=date(2026, 12, 1), event=issue.event)
    issue.refresh_from_db()
    return issue


def ask(event, quote, type, **more):
    """The AI's proposal about the newest record, and the cards it makes."""
    count = event.item_links.filter(unlinked_at__isnull=True).count()
    ai = Script({"suggestions": [{"type": type, "sources": [{"record": f"R{count}", "quote": quote}], "reason": "It says so.", **more}]})
    return suggest_for_event(event, ai), ai.prompts[0]


def cards(event, user):
    return {step["card"]["type"]: step["card"] for step in whats_next.for_event(event, user)["items"] if step["kind"] == "card"}


@pytest.mark.parametrize("answer", ["agreed", "less", "not_variation", "cancelled", "discussing", "other"])
def test_each_answer_is_read_and_waits_for_a_person(variation, user, email, answer):
    variations.record_price(user, variation, date(2026, 12, 10), "90000", 6)
    email(variation.event, "Here is our position on your price.")
    ask(variation.event, "Here is our position", "variation_answered", answer=answer)
    card = cards(variation.event, user)["variation_answered"]
    assert card["form"]["answer"] == answer and card["sources"][0]["quote"] == "Here is our position"
    variation.refresh_from_db()
    assert variation.answer == ""


def test_when_no_answer_clearly_fits_it_says_so(variation, user, email):
    email(variation.event, "Noted, thanks.")
    ask(variation.event, "Noted, thanks.", "variation_answered", answer="unclear")
    assert cards(variation.event, user)["variation_answered"]["form"]["answer"] == ""


def test_accepting_records_what_the_person_checked(variation, user, project, email):
    email(variation.event, "This is not a variation. Please proceed.")
    (card,), _ = ask(variation.event, "This is not a variation", "variation_answered", answer="not_variation")
    api_client(user).post(f"/api/projects/{project.pk}/suggestions/{card.pk}/accept/", {"form": {"answer": "not_variation", "on": "2026-12-24", "amount": None, "days": ""}}, format="json")
    variation.refresh_from_db()
    assert variation.answer == "not_variation" and "not_variation" in {s["kind"] for s in whats_next.for_event(variation.event, user)["items"]}


def test_a_later_email_can_change_the_answer_but_not_repeat_it(variation, user, email):
    variations.record_answer(user, variation, "not_variation", date(2026, 12, 20))
    email(variation.event, "On review, we accept this as a variation.")
    assert ask(variation.event, "On review, we accept", "variation_answered", answer="not_variation")[0] == []
    assert "not_variation" in {step["kind"] for step in whats_next.for_event(variation.event, user)["items"]}
    assert len(ask(variation.event, "On review, we accept", "variation_answered", answer="agreed")[0]) == 1
    assert "not_variation" not in {step["kind"] for step in whats_next.for_event(variation.event, user)["items"]}  # The new answer comes first.
    variations.record_answer(user, variation, "agreed", date(2026, 12, 24))
    assert "variation_answered" not in cards(variation.event, user)  # Someone recorded it by hand.


def test_your_own_email_is_never_the_engineers_answer(variation, email):
    email(variation.event, "We think this is agreed.", sent=True)
    assert ask(variation.event, "this is agreed", "variation_answered", answer="agreed")[0] == []


def test_the_ai_fills_in_a_card_code_already_made(variation, user, email):
    variations.record_price(user, variation, date(2026, 12, 10), "90000", 6)
    email(variation.event, "We cannot accept this as a variation, so please carry on.")
    assert cards(variation.event, user)["variation_answered"]["form"]["answer"] == "less"
    ask(variation.event, "We cannot accept this as a variation", "variation_answered", answer="not_variation")
    assert cards(variation.event, user)["variation_answered"]["form"]["answer"] == "not_variation"


def test_a_written_instruction_ends_the_wait_for_one(project, user, email):
    told = variations.add(user, project, "Nosings", instructed_on=date(2026, 12, 20), in_writing=False)
    email(told.event, "As discussed, please change the nosings to yellow.")
    (card,), prompt = ask(told.event, "please change the nosings to yellow", "in_writing")
    assert "verbally only" in prompt and "instruction" not in {s["kind"] for s in whats_next.for_event(told.event, user)["items"]}
    suggestions.accept(user, card)
    told.refresh_from_db()
    assert told.in_writing and ask(told.event, "please change the nosings to yellow", "in_writing")[0] == []


@pytest.mark.parametrize(("document", "fits"), [("notice", False), ("claim", True), ("interim_claim", False), ("final_claim", False), ("rfi", True), ("suspension", False), ("termination", False)])
def test_what_you_sent_has_to_be_what_the_event_is_waiting_for(claim, email, document, fits):
    email(claim.event, "Please find our document attached.", sent=True)
    made, prompt = ask(claim.event, "find our document attached", "mark_sent", document=document)
    assert bool(made) is fits and "Email you sent" in prompt


def test_a_claim_you_sent_moves_the_event_on(claim, user, email):
    email(claim.event, "Our fully detailed claim is attached.", sent=True)
    (card,), _ = ask(claim.event, "Our fully detailed claim", "mark_sent", document="claim")
    assert suggestions.card(card, user)["title"] == "Is this your claim?"
    suggestions.accept(user, card)
    claim.refresh_from_db()
    assert claim.detailed_claim.sent_on == date(2026, 12, 24)


def test_a_received_email_is_never_marked_as_sent(claim, email):
    email(claim.event, "Your claim is attached.")
    assert ask(claim.event, "Your claim is attached", "mark_sent", document="claim")[0] == []


def test_a_price_opens_the_form_with_its_figures(variation, user, email):
    email(variation.event, "Our price is AED 42,500, with 3 additional days.", sent=True)
    ask(variation.event, "Our price is AED 42,500", "mark_sent", document="price")
    form = cards(variation.event, user)["variation_priced"]["form"]
    assert (form["amount"], form["days"]) == ("42500.00", 3) and not SentRecord.objects.exists()


def test_a_new_price_is_noticed_only_after_an_answer(variation, email, user):
    variations.record_price(user, variation, date(2026, 12, 10), "90000", 6)
    email(variation.event, "Our revised price is AED 80,000.", sent=True)
    assert ask(variation.event, "Our revised price is AED 80,000", "mark_sent", document="price")[0] == []
    variations.record_answer(user, variation, "less", date(2026, 12, 20))
    assert len(ask(variation.event, "Our revised price is AED 80,000", "mark_sent", document="price")[0]) == 1


def test_a_rejected_claim_and_a_request_for_more(claim, user, email):
    item = email(claim.event, "We need your labour records before we can assess this.")
    assert ask(claim.event, "We need your labour records", "claim_rejected", issue="S1")[0] == []  # No claim has gone out.
    claim_sent(user, claim)
    (card,), _ = ask(claim.event, "We need your labour records", "details_asked", issue="S1")
    assert suggestions.accept(user, card)["link"] == f"/?item={item.pk}"
    email(claim.event, "Your request is turned down.")
    (card,), _ = ask(claim.event, "Your request is turned down", "claim_rejected", issue="S1")
    suggestions.accept(user, card)
    assert disputes.dates(claim)["rejected"] == date(2026, 12, 24)


def test_a_dispute_is_suggested_once_the_claim_is_out(claim, user, email):
    email(claim.event, "We refer this dispute to the board.", sent=True)
    assert ask(claim.event, "We refer this dispute", "in_dispute", issue="S1")[0] == []  # Nothing has been claimed yet.
    disputes.reject(user, claim_sent(user, claim), date(2026, 12, 20))
    (card,), _ = ask(claim.event, "We refer this dispute", "in_dispute", issue="S1")
    assert suggestions.card(card, user)["title"] == "Is this claim now in dispute?"
    assert "rejected" not in {s["kind"] for s in whats_next.for_event(claim.event, user)["items"]}  # The question answers it.
    suggestions.accept(user, card)
    claim.refresh_from_db()
    assert disputes.stage(claim) == "in_dispute"
    assert ask(claim.event, "We refer this dispute", "in_dispute", issue="S1")[0] == []  # Never asked twice.


def test_settling_says_how_it_ended(claim, user, email):
    email(claim.event, "We withdraw our claim.", sent=True)
    (card,), _ = ask(claim.event, "We withdraw our claim", "settled_check", issue="S1", outcome="dropped")
    assert card.ai_values == {"outcome": "dropped"}
    card.delete()
    assert ask(claim.event, "We withdraw our claim", "settled_check", issue="S1", outcome="dispute_settled")[0] == []


def test_the_day_you_became_aware_can_be_corrected_before_any_notice(project, user, email):
    event = services.create_event(user, project, title="Ramp shut", type="access_delay", aware_on=date(2026, 12, 20))
    email(event, "The ramp was closed on 17 December.", sent=True)
    (card,), _ = ask(event, "closed on 17 December", "out_of_date", field="aware_on", date="2026-12-17")
    suggestions.accept(user, card)
    event.refresh_from_db()
    assert event.aware_on == date(2026, 12, 17)


def test_something_that_ended_with_nothing_open_can_be_closed(project, user, email):
    event = services.create_event(user, project, title="Ramp shut", type="access_delay", aware_on=date(2026, 12, 20), first_step_not_needed=True, notice_not_needed=True)
    assert whats_next.for_event(event, user)["items"] == []
    email(event, "The ramp is open again.")
    (card,), _ = ask(event, "The ramp is open again", "effects_ended")
    suggestions.accept(user, card)
    (step,) = whats_next.for_event(event, user)["items"]
    assert step["kind"] == "close" and "nothing is open" in step["text"] and milestones.current(event, "effects_ended").on_date == date(2026, 12, 24)


def test_a_made_up_quote_is_dropped(variation, email):
    email(variation.event, "Thanks for your price.")
    assert ask(variation.event, "We reject your price", "variation_answered", answer="less")[0] == [] and not AISuggestion.objects.filter(event=variation.event).exists()
