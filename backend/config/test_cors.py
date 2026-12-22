"""The hosted frontend calls the API from another address, so CORS must let it, and only it, in."""
import pytest
from django.conf import settings

pytestmark = pytest.mark.django_db


def test_the_frontend_may_call_the_api_with_its_login_cookie_and_read_download_names(client):
    response = client.get("/api/auth/csrf/", HTTP_ORIGIN=settings.FRONTEND_URL)
    assert response["Access-Control-Allow-Origin"] == settings.FRONTEND_URL
    assert response["Access-Control-Allow-Credentials"] == "true"
    assert response["Access-Control-Expose-Headers"] == "Content-Disposition"


def test_other_sites_get_no_cors_permission(client):
    response = client.get("/api/auth/csrf/", HTTP_ORIGIN="https://evil.example")
    assert "Access-Control-Allow-Origin" not in response
