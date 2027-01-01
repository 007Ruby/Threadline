"""All changes to projects and members, each recorded in the audit history."""
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from audit.services import record_audit
from projects.models import Project, ProjectMembership


@transaction.atomic
def create_project(actor, **fields):
    project = Project.objects.create(owner=actor, **fields)
    ProjectMembership.objects.create(project=project, user=actor, role=ProjectMembership.Role.MANAGER)
    record_audit(actor, "project.created", project)
    return project


@transaction.atomic
def update_project(actor, project, **fields):
    changes = {key: {"from": getattr(project, key), "to": value} for key, value in fields.items()}
    for key, value in fields.items():
        setattr(project, key, value)
    project.save()
    record_audit(actor, "project.updated", project, **changes)
    return project


@transaction.atomic
def delete_project(actor, project):
    """Close the project to everyone. Every record is kept, so a manager can restore it."""
    from records.project_placement import rehome_waiting

    project.deleted_at, project.deleted_by = timezone.now(), actor
    project.save(update_fields=["deleted_at", "deleted_by", "updated_at"])
    rehome_waiting(project)
    record_audit(actor, "project.deleted", project)
    return project


@transaction.atomic
def restore_project(actor, project):
    project.deleted_at, project.deleted_by = None, None
    project.save(update_fields=["deleted_at", "deleted_by", "updated_at"])
    record_audit(actor, "project.restored", project)
    return project


@transaction.atomic
def add_member(actor, project, user, role):
    if project.memberships.filter(user=user).exists():
        raise ValidationError({"user_id": "This person is already a member."})
    membership = ProjectMembership.objects.create(project=project, user=user, role=role)
    record_audit(actor, "project.member_added", project, user=str(user.pk), role=role)
    return membership


@transaction.atomic
def remove_member(actor, membership):
    project = membership.project
    managers = project.memberships.filter(role=ProjectMembership.Role.MANAGER)
    if membership.role == ProjectMembership.Role.MANAGER and managers.count() == 1:
        raise ValidationError({"detail": "A project needs at least one manager."})
    record_audit(actor, "project.member_removed", project, user=str(membership.user_id))
    membership.delete()
