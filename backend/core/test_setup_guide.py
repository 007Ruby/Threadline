from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent


def test_setup_guide_mentions_every_environment_variable():
    guide = (ROOT / "SETUP.md").read_text()
    example = (ROOT / "backend" / ".env.example").read_text()
    names = [line.split("=")[0] for line in example.splitlines() if "=" in line and not line.startswith("#")]
    assert names
    for name in names:
        assert name in guide, f"{name} is missing from SETUP.md"


def test_setup_guide_explains_the_chatbot_without_a_key():
    guide = (ROOT / "SETUP.md").read_text()
    assert "AI_PROVIDER=fake" in guide and "Nothing is ever sent" in guide


def test_setup_guide_explains_receiving_emails():
    guide = (ROOT / "SETUP.md").read_text()
    assert "load_emails records/fixtures/test_emails --demo" in guide
    assert "Include raw email content" in guide


def test_setup_guide_explains_how_emails_are_sorted():
    guide = (ROOT / "SETUP.md").read_text()
    assert "## How emails are sorted" in guide and "Move back to Action required" in guide


def test_setup_guide_says_events_are_optional_and_the_chatbot_only_answers():
    guide = (ROOT / "SETUP.md").read_text()
    assert "Attaching an event is optional" in guide and "how Threadline itself works" in guide
    assert "only answers and links" in guide and "skill" not in guide.lower()


def test_setup_guide_explains_sources_reports_and_review():
    guide = (ROOT / "SETUP.md").read_text()
    assert "make_staff <your-username>" in guide and "Escalate" in guide and "Why?" in guide
