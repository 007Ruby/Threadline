import pytest
from django.db import IntegrityError
from django.utils import timezone

from projects.models import MailboxConnection, Project


def test_project_inherits_its_owners_company(project, company):
    assert project.company == company


def test_for_company_hides_other_companies(project, other_project, company):
    assert list(Project.objects.for_company(company)) == [project]


def test_mailbox_inherits_the_projects_company(project, user, company):
    mailbox = MailboxConnection.objects.create(project=project, user=user, connected_at=timezone.now())
    assert mailbox.company == company


def test_each_member_has_their_own_mailbox_but_only_one(project, user, colleague):
    MailboxConnection.objects.create(project=project, user=user, connected_at=timezone.now())
    MailboxConnection.objects.create(project=project, user=colleague, connected_at=timezone.now())
    assert project.mailboxes.count() == 2
    with pytest.raises(IntegrityError):
        MailboxConnection.objects.create(project=project, user=user, connected_at=timezone.now())


def test_one_person_can_set_up_mailboxes_for_two_projects(project, user, other_project):
    MailboxConnection.objects.create(project=project, user=user, connected_at=timezone.now())
    MailboxConnection.objects.create(project=other_project, user=user, connected_at=timezone.now())
    assert user.mailboxes.count() == 2
