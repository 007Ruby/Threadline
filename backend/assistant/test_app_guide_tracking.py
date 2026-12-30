"""The chatbot's guide explains Today, contract dates, issues, the trail, payments and the two serious notices."""
from assistant.app_guide import APP_GUIDE


def test_guide_covers_today_and_cards():
    for phrase in ["Opens first", "Accept all", "Remind me later", "never suggests a notice of suspension or termination"]:
        assert phrase in APP_GUIDE


def test_guide_covers_contract_dates_issues_and_the_trail():
    for phrase in ["Contract dates (a tab)", "Ask a manager", "Not found", "Do you want", "Mark as sent", "Milestones come from a fixed list"]:
        assert phrase in APP_GUIDE


def test_guide_covers_whats_next_and_payments_of_their_own():
    for phrase in ["What's next\n", "Is this your notice?", "not to an event", "What's happened", "Read the\n  contract again"]:
        assert phrase in APP_GUIDE
    for gone in ["progress line", "Choose records", "Record an action"]:
        assert gone not in APP_GUIDE


def test_guide_covers_payments_inboxes_and_serious_notices():
    for phrase in ["Refused by the Engineer", "Choose a project", "Legal advice recommended before you send this", "never says you\n  can terminate"]:
        assert phrase in APP_GUIDE


def test_guide_covers_checking_correcting_and_moving_payments():
    for words in ('"Check and record it"', "Nothing is recorded until the person saves it", "total with VAT", '"Reopen payment"',
                  "asks managers \"Is this a payment, not an event?\"", "With the Engineer", "its own risk"):
        assert words in APP_GUIDE
