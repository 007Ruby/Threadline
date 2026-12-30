import pytest

from accounts.models import Company, User
from projects.models import Project


@pytest.fixture
def company(db):
    return Company.objects.create(name="Gulf Contracting", entra_tenant_id="tenant-1")


@pytest.fixture
def user(company):
    return User.objects.create_user("oid-1", company, "ruby@gulf.test")


@pytest.fixture
def project(user):
    return Project.objects.create(owner=user, name="Marina Heights")


@pytest.fixture
def other_project(db):
    other = Company.objects.create(name="Other Co", entra_tenant_id="tenant-2")
    owner = User.objects.create_user("oid-2", other, "x@other.test")
    return Project.objects.create(owner=owner, name="Other Project")


@pytest.fixture
def colleague(company):
    """In the same company as user, but with no project access until added."""
    return User.objects.create_user("oid-colleague", company, "colleague@gulf.test")


def api_client(user, sure=True):
    """A signed-in client. sure says yes to anything the app asks about, as most tests use dates well away from today."""
    from rest_framework.test import APIClient

    class Sure(APIClient):
        def generic(self, method, path, data="", content_type="application/octet-stream", secure=False, **extra):
            for _ in range(5):
                response = super().generic(method, path, data, content_type, secure, **extra)
                asked = getattr(response, "data", None)
                if response.status_code != 409 or not isinstance(asked, dict) or "confirm" not in asked:
                    return response
                keys = extra.get("HTTP_X_CONFIRMED", "").split(",") + [question["key"] for question in asked["confirm"]]
                extra = {**extra, "HTTP_X_CONFIRMED": ",".join(keys), "HTTP_X_REASON": "Testing"}
            return response

    client = Sure() if sure else APIClient()
    client.force_login(user)
    return client


@pytest.fixture
def manager_api(project, user):
    from projects.models import ProjectMembership

    ProjectMembership.objects.create(project=project, user=user, role="manager")
    return api_client(user)


@pytest.fixture(autouse=True)
def private_media(settings, tmp_path):
    """Attachments saved by a test go to a throwaway folder, never the real one."""
    settings.MEDIA_ROOT = tmp_path / "media"
