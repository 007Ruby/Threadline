"""The chatbot's guide explains Today, contract dates, issues, the trail, payments and the two serious notices."""
from assistant.app_guide import APP_GUIDE


def test_guide_covers_today_and_cards():
    for phrase in ["Opens first", "Accept all", "Remind me later", "never suggests a notice of suspension or termination"]:
        assert phrase in APP_GUIDE


def test_guide_covers_contract_dates_issues_and_the_trail():
    for phrase in ["Contract dates (a tab)", "Ask a manager", "Not found", "Do you want", "Mark as sent", "Milestones come from a fixed list"]:
        assert phrase in APP_GUIDE


def test_guide_covers_payments_inboxes_and_serious_notices():
    for phrase in ["Refused by the Engineer", "Choose a project", "Get legal advice before sending", "never says you\n  can terminate"]:
        assert phrase in APP_GUIDE
