"""Sign in with Microsoft: identity by tenant and object ID, companies by organisation, never by email."""

import pytest

from accounts import microsoft
from accounts.models import Company, User
from conftest import api_client

pytestmark = pytest.mark.django_db
WORK_A, WORK_B = "11111111-aaaa-aaaa-aaaa-111111111111", "22222222-bbbb-bbbb-bbbb-222222222222"


class FakeMicrosoft:
    """Stands in for MSAL: hands out a flow, and answers the callback with the next person's ID token claims."""

    def __init__(self):
        self.people, self.flows = [], []

    def initiate_auth_code_flow(self, scopes, redirect_uri=None, prompt=None):
        self.flows.append({"scopes": scopes, "redirect_uri": redirect_uri, "prompt": prompt})
        return {"auth_uri": "https://login.microsoftonline.com/common/oauth2/v2.0/authorize?state=s1", "state": "s1"}

    def acquire_token_by_auth_code_flow(self, flow, params):
        if params.get("state") != flow["state"]:
            raise ValueError("state mismatch")  # What MSAL does.
        if params.get("error"):
            return {"error": params["error"], "error_description": "Cancelled."}
        return {"id_token_claims": self.people.pop(0), "access_token": "never-kept", "refresh_token": "never-kept"}


@pytest.fixture
def ms(settings, monkeypatch):
    settings.MICROSOFT_CLIENT_ID, settings.MICROSOFT_CLIENT_SECRET = "client-id", "client-secret"
    settings.MICROSOFT_REDIRECT_URI = "http://localhost:5173/api/auth/microsoft/callback/"
    settings.FRONTEND_URL = "http://frontend.test"
    fake = FakeMicrosoft()
    monkeypatch.setattr(microsoft, "_app", lambda: fake)
    return fake


def person(tid, oid, name="Sara Khan", email="sara@buildco.example"):
    return {"tid": tid, "oid": oid, "name": name, "preferred_username": email}


def sign_in(client, ms, claims, state="s1"):
    ms.people.append(claims)
    started = client.get("/api/auth/microsoft/login/")
    assert started.status_code == 302 and started["Location"].startswith("https://login.microsoftonline.com/")
    return client.get("/api/auth/microsoft/callback/", {"code": "c", "state": state})


def finish(client, username, company_name=""):
    return client.post("/api/auth/microsoft/pending/", {"username": username, "company_name": company_name}, content_type="application/json")


def test_the_button_appears_once_it_is_set_up(client, ms):
    assert client.get("/api/auth/options/").json() == {"microsoft": True}


def test_only_basic_sign_in_is_asked_for(client, ms):
    sign_in(client, ms, person(WORK_A, "oid-1"))
    assert ms.flows[0] == {"scopes": [], "redirect_uri": "http://localhost:5173/api/auth/microsoft/callback/", "prompt": "select_account"}


def test_a_new_person_chooses_a_username_and_starts_their_organisations_company(client, ms):
    answer = sign_in(client, ms, person(WORK_A, "oid-1"))
    assert answer["Location"] == "http://frontend.test/sign-in/microsoft"
    assert client.get("/api/auth/microsoft/pending/").json() == {"name": "Sara Khan", "email": "sara@buildco.example", "needs_company": True}
    created = finish(client, "sara", "BuildCo")
    assert created.status_code == 201 and created.json()["microsoft_connected"] is True
    sara = User.objects.get(username="sara")
    assert sara.role == "admin" and sara.company.name == "BuildCo" and sara.company.entra_tenant_id == WORK_A
    assert not sara.has_usable_password()
    assert client.get("/api/auth/me/").json()["username"] == "sara"


def test_colleagues_from_the_same_organisation_join_as_members(client, ms):
    sign_in(client, ms, person(WORK_A, "oid-1"))
    finish(client, "sara", "BuildCo")
    other = client.__class__()
    sign_in(other, ms, person(WORK_A, "oid-2", "Omar Ali", "omar@buildco.example"))
    assert other.get("/api/auth/microsoft/pending/").json()["needs_company"] is False
    finish(other, "omar")
    omar = User.objects.get(username="omar")
    assert omar.company == User.objects.get(username="sara").company and omar.role == "member"


def test_a_different_organisation_gets_its_own_company(client, ms):
    sign_in(client, ms, person(WORK_A, "oid-1"))
    finish(client, "sara", "BuildCo")
    other = client.__class__()
    sign_in(other, ms, person(WORK_B, "oid-1", "Lina", "lina@other.example"))  # Same object ID, other organisation.
    finish(other, "lina", "Other Co")
    assert User.objects.get(username="lina").company.entra_tenant_id == WORK_B
    assert Company.objects.filter(entra_tenant_id__in=[WORK_A, WORK_B]).count() == 2


def test_personal_accounts_are_never_grouped(client, ms):
    sign_in(client, ms, person(microsoft.PERSONAL_TENANT, "p-1", "A", "a@outlook.com"))
    finish(client, "anna", "Anna's firm")
    other = client.__class__()
    sign_in(other, ms, person(microsoft.PERSONAL_TENANT, "p-2", "B", "b@outlook.com"))
    assert other.get("/api/auth/microsoft/pending/").json()["needs_company"] is True
    finish(other, "ben", "Ben's firm")
    anna, ben = User.objects.get(username="anna"), User.objects.get(username="ben")
    assert anna.company != ben.company and anna.company.entra_tenant_id is None and ben.role == "admin"


def test_signing_in_again_finds_the_person_by_tenant_and_object_id(client, ms):
    sign_in(client, ms, person(WORK_A, "oid-1"))
    finish(client, "sara", "BuildCo")
    again = client.__class__()
    answer = sign_in(again, ms, person(WORK_A, "oid-1", email="renamed@buildco.example"))
    assert answer["Location"] == "http://frontend.test/"
    assert again.get("/api/auth/me/").json()["username"] == "sara"


def test_an_email_match_never_signs_anyone_in(client, ms, user):
    user.email = "sara@buildco.example"
    user.save()
    answer = sign_in(client, ms, person(WORK_A, "oid-9", email="sara@buildco.example"))
    assert answer["Location"] == "http://frontend.test/sign-in/microsoft"
    assert client.get("/api/auth/me/").status_code in (401, 403)


def test_a_forged_or_cancelled_callback_is_refused(client, ms):
    assert sign_in(client, ms, person(WORK_A, "oid-1"), state="forged")["Location"] == "http://frontend.test/sign-in?microsoft=failed"
    fresh = client.__class__()
    fresh.get("/api/auth/microsoft/login/")
    cancelled = fresh.get("/api/auth/microsoft/callback/", {"error": "access_denied", "state": "s1"})
    assert cancelled["Location"] == "http://frontend.test/sign-in?microsoft=failed"
    # A callback this browser never started is refused too.
    assert client.__class__().get("/api/auth/microsoft/callback/", {"code": "c", "state": "s1"})["Location"].endswith("microsoft=failed")


def test_tokens_are_never_kept(client, ms):
    sign_in(client, ms, person(WORK_A, "oid-1"))
    finish(client, "sara", "BuildCo")
    assert "never-kept" not in str(dict(client.session))


def test_the_chosen_username_must_be_free(client, ms, user):
    sign_in(client, ms, person(WORK_A, "oid-1"))
    taken = finish(client, user.username, "BuildCo")
    assert taken.status_code == 400 and "taken" in str(taken.json())


def test_the_pending_sign_in_expires(client, ms, monkeypatch):
    sign_in(client, ms, person(WORK_A, "oid-1"))
    session = client.session
    session[microsoft.PENDING_KEY] = {**session[microsoft.PENDING_KEY], "at": 0}
    session.save()
    assert finish(client, "sara", "BuildCo").status_code == 400


def connect(client, ms, claims):
    ms.people.append(claims)
    client.get("/api/auth/microsoft/login/", {"purpose": "connect"})
    return client.get("/api/auth/microsoft/callback/", {"code": "c", "state": "s1"})


def test_an_administrator_connecting_makes_their_company_the_organisations(ms, user):
    user.role = "admin"
    user.save()
    user.company.entra_tenant_id = None
    user.company.save()
    client = api_client(user)
    assert connect(client, ms, person(WORK_A, "oid-1"))["Location"] == "http://frontend.test/settings?microsoft=connected"
    user.refresh_from_db()
    assert user.entra_user_id == "oid-1" and user.company.entra_tenant_id == WORK_A


def test_a_member_connecting_links_only_their_identity(ms, colleague):
    colleague.company.entra_tenant_id = None
    colleague.company.save()
    connect(api_client(colleague), ms, person(WORK_A, "oid-2"))
    colleague.refresh_from_db()
    assert colleague.entra_user_id == "oid-2" and colleague.company.entra_tenant_id is None


def test_an_organisation_already_claimed_isnt_moved(ms, user):
    user.role = "admin"
    user.save()
    user.company.entra_tenant_id = None
    user.company.save()
    Company.objects.create(name="Claimed", entra_tenant_id=WORK_A)
    connect(api_client(user), ms, person(WORK_A, "oid-1"))
    user.company.refresh_from_db()
    assert user.company.entra_tenant_id is None


def test_a_microsoft_account_connects_to_one_threadline_account_only(ms, user, colleague):
    connect(api_client(user), ms, person(WORK_A, "oid-1"))
    assert connect(api_client(colleague), ms, person(WORK_A, "oid-1"))["Location"] == "http://frontend.test/settings?microsoft=taken"


def test_connecting_needs_a_signed_in_user(client, ms):
    assert client.get("/api/auth/microsoft/login/", {"purpose": "connect"})["Location"] == "http://frontend.test/sign-in"


def test_identity_is_unique_per_tenant_and_object_id(user, colleague):
    from django.db import IntegrityError, transaction

    User.objects.filter(pk=user.pk).update(entra_tenant_id=WORK_A, entra_user_id="oid-1")
    User.objects.filter(pk=colleague.pk).update(entra_tenant_id=WORK_B, entra_user_id="oid-1")  # Fine: other tenant.
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.filter(pk=colleague.pk).update(entra_tenant_id=WORK_A)
