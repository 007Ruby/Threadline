import uuid

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.postgres.fields import ArrayField
from django.db import models


class Company(models.Model):
    """The business that owns project records, even when it has only one user."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=200)
    # Kept for a later return to Microsoft sign-in. Empty for username accounts.
    entra_tenant_id = models.CharField(max_length=64, unique=True, null=True, blank=True)
    # The email domains that are the company's own, such as buildco.example. A record that only these domains sent
    # and received is internal. Empty means suggested from members' addresses; see accounts/domains.py.
    email_domains = ArrayField(models.CharField(max_length=253), default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = "companies"

    def __str__(self):
        return self.name


def normalize_username(username):
    """Usernames are case-insensitive, so "Ruby" and "ruby" are the same account."""
    return username.strip().lower()


class UserManager(BaseUserManager):
    def create_user(self, username, company, email="", password=None, **extra_fields):
        user = self.model(username=normalize_username(username), company=company, email=email, **extra_fields)
        # set_password stores a salted PBKDF2 hash. No password means the account can't sign in.
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def get_by_natural_key(self, username):
        return self.get(username=normalize_username(username))


class User(AbstractBaseUser):
    class Role(models.TextChoices):
        ADMIN = "admin", "Administrator"
        MEMBER = "member", "Member"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey(Company, on_delete=models.PROTECT, related_name="users")
    username = models.CharField(max_length=30, unique=True)
    # Kept for a later return to Microsoft sign-in. Empty for username accounts.
    entra_user_id = models.CharField(max_length=64, unique=True, null=True, blank=True)
    email = models.EmailField(blank=True)
    display_name = models.CharField(max_length=200, blank=True)
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.MEMBER)
    is_active = models.BooleanField(default=True)
    # Threadline's own team. Staff can read escalated AI reports from every company. Set with make_staff.
    is_staff = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = UserManager()

    USERNAME_FIELD = "username"

    def __str__(self):
        return self.username
