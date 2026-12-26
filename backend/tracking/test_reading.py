"""Figures read from payment emails, each with the sentence it came from. Nothing unclear is guessed."""
from datetime import date

import pytest

from records import services
from tracking.reading import number_in, read


@pytest.fixture
def email(project, user):
    return lambda body, title="Interim Payment Certificate No. 7": services.create_manual_item(user, project, title, body, date(2026, 12, 10))


def test_a_certificate_gives_the_amount_and_what_was_left_out(email):
    found = read(email(
        "IPC 7 is certified at AED 3,920,000. Deducted: AED 610,000 of preliminaries not supported by the agreed breakdown, "
        "and AED 320,000 of materials on site without delivery notes."), "ipc")
    assert found["amount"] == "3920000.00" and found["quote"] == "IPC 7 is certified at AED 3,920,000."
    assert [(line["kind"], line["amount"]) for line in found["lines"]] == [("refused", "610000.00"), ("refused", "320000.00")]


@pytest.mark.parametrize("body", [
    "We certify AED 2,470,000 after AED 290,000 retention and AED 140,000 advance payment recovery.",
    "We certify AED 2,470,000, less retention of AED 290,000 and advance recovery of AED 140,000.",
])
def test_retention_and_advance_recovery_are_normal_deductions(email, body):
    found = read(email(body), "ipc")
    assert found["amount"] == "2470000.00"
    assert [(line["kind"], line["amount"]) for line in found["lines"]] == [("retention", "290000.00"), ("advance_recovery", "140000.00")]


@pytest.mark.parametrize("body, step, amount", [
    ("Payment of AED 1,000,000 was made today against IPC 5.", "receipt", "1000000.00"),
    ("Please find attached Interim Statement No. 7 for AED 4,850,000, with the measurement.", "statement", "4850000.00"),
    ("Interim Payment Certificate\nNet amount certified   3,920,000.50", "ipc", "3920000.50"),
    ("Please find attached Interim Payment Certificate No. 6 for AED 3,100,000 against your Statement 6 of AED 4,400,000.", "ipc", "3100000.00"),
    ("The certified sum is Dhs. 1.5 million.", "ipc", "1500000.00"),
])
def test_the_usual_ways_an_amount_is_written(email, body, step, amount):
    assert read(email(body), step)["amount"] == amount


def test_an_unclear_amount_is_left_blank(email):
    assert read(email("The certificate is attached."), "ipc") == {"amount": None, "quote": "", "lines": []}
    assert read(email("Pump hire is AED 2,400 a day and the tank is AED 900."), "receipt")["amount"] is None


def test_the_number_comes_from_the_title():
    assert number_in("Interim Payment Certificate No. 7") == number_in("RE: IPC 7 deductions") == number_in("Interim Statement No. 7") == 7
    assert number_in("Minutes of Progress Meeting No. 18") is None and number_in("Statement for October 2026") is None
