"""The old development sign-in stays gone. Microsoft sign-in is back, and optional: see test_microsoft.py."""
import pytest


@pytest.mark.django_db
def test_the_dev_sign_in_route_is_still_gone(client):
    assert client.post("/api/auth/dev-sign-in/").status_code == 404
    assert client.get("/api/auth/dev-sign-in/").status_code == 404


@pytest.mark.django_db
def test_microsoft_routes_are_hidden_until_it_is_set_up(client, settings):
    settings.MICROSOFT_CLIENT_ID = settings.MICROSOFT_CLIENT_SECRET = settings.MICROSOFT_REDIRECT_URI = ""
    assert client.get("/api/auth/microsoft/login/").status_code == 404
    assert client.get("/api/auth/microsoft/callback/").status_code == 404
    assert client.get("/api/auth/options/").json() == {"microsoft": False}
