from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.db import models

from core.models import CompanyOwnedModel, CompanyQuerySet, ProjectOwnedModel


class ProjectQuerySet(CompanyQuerySet):
    def live(self):
        """Every project except deleted ones. Anything a person sees or an email is sorted into starts here."""
        return self.filter(deleted_at__isnull=True)


class Project(CompanyOwnedModel):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="projects")
    name = models.CharField(max_length=200)
    employer_name = models.CharField(max_length=200, blank=True)
    contractor_name = models.CharField(max_length=200, blank=True)
    engineer_name = models.CharField(max_length=200, blank=True)
    # Codes that only this project's emails carry, such as a contract number. A new email quoting one goes here.
    mail_references = ArrayField(models.CharField(max_length=60), default=list, blank=True)
    # Payments are shown in this currency. One per project.
    currency = models.CharField(max_length=3, default="AED")
    # Set when a manager deletes the project: closed to everyone, but kept with all its records until restored.
    deleted_at = models.DateTimeField(null=True, blank=True)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    objects = ProjectQuerySet.as_manager()

    def save(self, *args, **kwargs):
        self.company_id = self.owner.company_id
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class MailboxConnection(ProjectOwnedModel):
    """One member's personal mailbox, connected to a project. Each member has at most one per project."""

    class Status(models.TextChoices):
        ACTIVE = "active", "Connected"
        EXPIRED = "expired", "Needs reconnecting"
        DISCONNECTED = "disconnected", "Disconnected"

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="mailboxes")
    # Whose mailbox it is. Every email that arrives in it belongs to this person.
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="mailboxes")
    # The person's address. Emails sent from it are recorded as sent rather than received.
    address = models.EmailField(blank=True)
    # SHA-256 of the secret in the forwarding URL. The secret itself is never stored.
    inbound_token_hash = models.CharField(max_length=64, unique=True, null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    connected_at = models.DateTimeField()
    subscription_id = models.CharField(max_length=200, blank=True)
    delta_token = models.TextField(blank=True)
    # Where sync_mail got to in each IMAP folder: {"INBOX": {"uidvalidity": 1, "last_uid": 42}}.
    sync_state = models.JSONField(default=dict, blank=True)
    # For a later Outlook connection, a separate step from sign-in with its own Mail.Read permission. The refresh
    # token will never be stored here in plain text: it's encrypted with a key kept outside the database (AWS KMS),
    # and this field only points at the encrypted copy. Empty until then.
    token_ref = models.CharField(max_length=500, blank=True, help_text="Reference to the encrypted Outlook token.")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["project", "user"], name="one_mailbox_per_member")]


class ProjectMembership(CompanyOwnedModel):
    """The only thing that gives a user access to a project's records."""

    company_parent = "project"

    class Role(models.TextChoices):
        MANAGER = "manager", "Manager"
        MEMBER = "member", "Member"

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="memberships")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="project_memberships")
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.MEMBER)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["project", "user"], name="one_membership_per_user")]

    def save(self, *args, **kwargs):
        from projects.policy import can_join

        if not can_join(self.user, self.project):
            raise ValueError("Project members must belong to the project's company.")
        super().save(*args, **kwargs)
