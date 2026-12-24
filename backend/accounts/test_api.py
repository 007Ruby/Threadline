import pytest
from django.test import Client

from accounts.models import Company, User


@pytest.fixture
def user(db):
    company = Company.objects.create(name="Gulf Contracting", entra_tenant_id="tenant-1")
    return User.objects.create_user("oid-1", company, "ruby@gulf.test", display_name="Ruby", role="admin")


def signed_in(user, **kwargs):
    client = Client(**kwargs)
    client.force_login(user, backend="django.contrib.auth.backends.ModelBackend")
    return client


@pytest.mark.django_db
def test_me_returns_401_when_signed_out(client):
    assert client.get("/api/auth/me/").status_code == 401


def test_me_returns_the_current_user_and_csrf_cookie(user):
    response = signed_in(user).get("/api/auth/me/")
    assert response.status_code == 200
    assert response.json() == {
        "id": str(user.id),
        "username": "oid-1",
        "email": "ruby@gulf.test",
        "display_name": "Ruby",
        "role": "admin",
        "company_name": "Gulf Contracting",
        "is_staff": False,
        "microsoft_connected": False,
    }
    assert "csrftoken" in response.cookies


def test_logout_ends_the_session(user):
    client = signed_in(user)
    assert client.post("/api/auth/logout/").status_code == 204
    assert client.get("/api/auth/me/").status_code == 401


def test_logout_requires_a_csrf_token(user):
    client = signed_in(user, enforce_csrf_checks=True)
    assert client.post("/api/auth/logout/").status_code == 403
