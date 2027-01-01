"""The single place that decides whether a user can reach a project's records."""
from django.db import models
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.views import APIView

from accounts.models import User
from core import confirm
from projects.models import Project, ProjectMembership


def get_member_project(user, project_id):
    """Return the project if the user is a member. Non-members get 404 so it stays hidden.

    Membership alone decides access, because members may come from other companies.
    """
    project = Project.objects.live().filter(pk=project_id, memberships__user=user).first()
    if project is None:
        raise NotFound
    return project


def get_manageable_project(user, project_id, deleted=False):
    """Return the project if the user can manage it: a project manager or company administrator.

    A deleted project is "not found" too, unless it's being restored.
    """
    project = Project.objects.filter(pk=project_id, deleted_at__isnull=not deleted).filter(
        models.Q(company=user.company) | models.Q(memberships__user=user)
    ).distinct().first()
    if project is None:
        raise NotFound
    if not can_manage(user, project):
        if not project.memberships.filter(user=user).exists() and user.role != User.Role.ADMIN:
            raise NotFound
        raise PermissionDenied
    return project


def can_manage(user, project):
    if user.role == User.Role.ADMIN and user.company_id == project.company_id:
        return True
    return project.memberships.filter(user=user, role=ProjectMembership.Role.MANAGER).exists()


class ProjectAPIView(APIView):
    """Base view for project records. Subclasses read self.project and inherit the access rule."""

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)  # Authenticates the user first.
        self.project = get_member_project(request.user, kwargs["project_id"])

    def dispatch(self, request, *args, **kwargs):
        # What the person has already said yes to, for anything in this request that asks (core/confirm.py).
        token = confirm.begin(request)
        try:
            return super().dispatch(request, *args, **kwargs)
        finally:
            confirm.end(token)
