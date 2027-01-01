import re
from pathlib import Path

from assistant.app_guide import APP_GUIDE
from assistant.prompts import build_instructions

STAFF_ONLY = {"Review"}
SHELL = Path(__file__).resolve().parents[2] / "frontend" / "src" / "app" / "AppShell.tsx"


def test_every_menu_page_is_described():
    # A menu item may carry an icon before its label and a count after it.
    labels = re.findall(r"<NavLink[^>]*>(?:<\w+ />)?\s*([A-Z]\w+)(?:<Count[^>]*/>)?</NavLink>", SHELL.read_text())
    # Staff pages aren't for customers, so the chatbot doesn't describe them.
    labels = [label for label in labels if label not in STAFF_ONLY]
    assert len(labels) == 9
    for label in labels:
        assert f"\n{label}\n" in APP_GUIDE, f"{label} isn't described in the app guide"


def test_guide_covers_the_confirm_steps_and_limits():
    for phrase in ["nothing is filed until", "Nothing is ever sent", "Move back to Action required", "Not available yet"]:
        assert phrase in APP_GUIDE


def test_instructions_include_the_guide_and_say_when_to_use_it():
    text = build_instructions()
    assert "THREADLINE APP GUIDE" in text and "answer from the APP GUIDE" in text


def test_guide_explains_due_date_sources_and_reports():
    for phrase in ["Why?", "Contract dates", "This source is wrong", "Escalate"]:
        assert phrase in APP_GUIDE


def test_guide_says_where_the_other_buttons_are():
    assert '"More" opens the rest' in APP_GUIDE and "Change when the IPA was received" in APP_GUIDE


def test_guide_covers_drafting_and_publishing():
    for phrase in ["Write the claim", "Or write your own", "Draft response", "Redraft", "stayed inside your company", "Keep private", "Publish anyway", "Add the sent version", "never sends anything", "Download claim", "Word file"]:
        assert phrase in APP_GUIDE


def test_guide_covers_event_types():
    for phrase in ["Access delay", "Information delay", "Site conditions", "Change when you became aware", "Ask me again"]:
        assert phrase in APP_GUIDE


def test_guide_covers_variations_and_disputes():
    for phrase in ["Get this instruction in writing", "send a proposal", "Starting before it arrives may risk time or money", "Protect your right to", "It's in this IPA", "Mark as in dispute", "doesn't track dispute deadlines"]:
        assert phrase in APP_GUIDE


def test_guide_says_how_to_add_a_contract():
    for phrase in ["Upload the contract", "Use this contract", "Changes to the contract", "Add a signed amendment", "Scans can't be read yet"]:
        assert phrase in APP_GUIDE


def test_guide_says_how_to_start_and_delete_a_project():
    for phrase in ['"New project"', '"Delete project"', '"Deleted projects"']:
        assert phrase in APP_GUIDE


def test_guide_keeps_project_details_out_of_settings():
    settings = APP_GUIDE.split("\nSettings\n")[1]
    assert "Project details (a tab)" in APP_GUIDE.split("\nContract\n")[1].split("\nSettings\n")[0]
    assert "project members" not in settings and "Deleted projects" in settings
