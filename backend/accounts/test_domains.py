"""Company email domains: suggested from members' mailboxes, set by admins, and used to label records internal."""
from types import SimpleNamespace

import pytest
from django.utils import timezone

from accounts.domains import company_domains, is_internal, suggested_domains
from audit.models import AuditLog
from conftest import api_client
from projects.models import MailboxConnection

pytestmark = pytest.mark.django_db
URL = "/api/auth/company/domains/"


def email(**people):
    return SimpleNamespace(email=SimpleNamespace(from_to_cc=people))


def test_suggestions_come_from_members_mailboxes_without_public_providers(project, user, colleague):
    MailboxConnection.objects.create(project=project, user=user, address="ruby@BuildCo.example", connected_at=timezone.now())
    MailboxConnection.objects.create(project=project, user=colleague, address="noor@gmail.com", connected_at=timezone.now())
    assert suggested_domains(user.company) == ["buildco.example"]
    assert company_domains(user.company) == ["buildco.example"]  # Used until a list is saved.


def test_internal_means_only_company_people_or_typed_into_threadline():
    domains = ["buildco.example"]
    assert is_internal(email(**{"from": "Hamad <h@buildco.example>", "to": ["r@buildco.example"]}), domains)
    assert not is_internal(email(**{"from": "ops@craneserv.example", "to": ["r@buildco.example"]}), domains)
    assert not is_internal(email(**{"from": "r@buildco.example", "to": ["r@buildco.example"], "cc": ["e@engineer.example"]}), domains)
    assert is_internal(SimpleNamespace(), domains)  # A note or upload typed into Threadline.
    assert is_internal(email(**{"from": "ops@craneserv.example"}), [])  # Can't tell: internal.


def test_admins_set_the_domains_and_it_is_audited(user):
    user.role = "admin"
    user.save()
    client = api_client(user)
    body = client.put(URL, {"domains": ["@BuildCo.example", "buildco-me.example"]}, format="json").json()
    assert body["domains"] == ["buildco-me.example", "buildco.example"] and body["can_edit"] is True
    assert AuditLog.objects.filter(action="company.domains_changed").exists()
    assert client.put(URL, {"domains": ["not a domain"]}, format="json").status_code == 400


def test_members_can_see_but_not_change_them(colleague):
    client = api_client(colleague)
    assert client.get(URL).json()["can_edit"] is False
    assert client.put(URL, {"domains": ["x.example"]}, format="json").status_code == 403


def test_members_own_addresses_count_as_the_company_even_at_a_public_provider():
    domains, addresses = ["buildco.example"], {"ruby@gmail.com"}
    assert is_internal(email(**{"from": "Hamad <h@buildco.example>", "to": ["Ruby <ruby@gmail.com>"]}), domains, addresses)
    assert not is_internal(email(**{"from": "someone@gmail.com", "to": ["ruby@gmail.com"]}), domains, addresses)


def test_a_public_provider_is_refused_and_never_counts(user):
    user.role = "admin"
    user.save()
    response = api_client(user).put(URL, {"domains": ["buildco.example", "gmail.com"]}, format="json")
    assert response.status_code == 400 and "gmail.com is a public email provider" in str(response.json())
    user.company.email_domains = ["gmail.com"]  # Saved before public providers were refused.
    user.company.save()
    assert company_domains(user.company) == []
    assert is_internal(email(**{"from": "x@gmail.com", "to": ["y@gmail.com"]}), company_domains(user.company))  # Can't tell: internal.
