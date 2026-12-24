"""Sign in with Microsoft, beside username and password. Sign-in only: it never asks to read email.

The authorisation code flow runs on the server with Microsoft's MSAL library, which adds the state (stops a forged
callback), the nonce (stops a replayed sign-in) and PKCE (stops a stolen code being used). Only Microsoft's basic
sign-in permissions are asked for. Threadline reads who the person is from the ID token and keeps no Microsoft
tokens; the person stays signed in with Threadline's own session.

A person is identified by their organisation's tenant ID and their object ID together, never by email address,
so nobody can take over an account by using a matching email.
- Someone new chooses a username, because members are added to projects by username.
- People from the same organisation join the same company: the first is its administrator, later ones members.
- Personal Microsoft accounts all share one tenant ID, so each gets a company of their own.
- Someone with a username account connects Microsoft from Settings while signed in.
"""
import time

import msal
from django.conf import settings
from django.db import transaction

from accounts.models import Company, User
from audit.services import record_audit

# Every personal Microsoft account (outlook.com, hotmail.com and so on) has this tenant ID.
PERSONAL_TENANT = "9188040d-6c67-4c5b-b112-36a304b66dad"
AUTHORITY = "https://login.microsoftonline.com/common"  # Work, school and personal accounts.
SCOPES = []  # MSAL adds openid and profile: basic sign-in only, no mail.
PENDING_SECONDS = 10 * 60  # How long a new person has to choose a username.
FLOW_KEY, PENDING_KEY = "microsoft_flow", "microsoft_pending"


class SignInFailed(Exception):
    """Microsoft didn't confirm who the person is: cancelled, expired, or the state, nonce or code didn't check out."""


def enabled():
    return bool(settings.MICROSOFT_CLIENT_ID and settings.MICROSOFT_CLIENT_SECRET and settings.MICROSOFT_REDIRECT_URI)


def _app():
    return msal.ConfidentialClientApplication(
        settings.MICROSOFT_CLIENT_ID, client_credential=settings.MICROSOFT_CLIENT_SECRET, authority=AUTHORITY,
        exclude_scopes=["offline_access"],  # No long-lived access: Threadline only needs to know who signed in.
    )


def start(session, purpose, user=None):
    """Begin a sign-in, or connecting Microsoft to the signed-in user. Returns Microsoft's address to send them to."""
    flow = _app().initiate_auth_code_flow(SCOPES, redirect_uri=settings.MICROSOFT_REDIRECT_URI, prompt="select_account")
    session[FLOW_KEY] = {"flow": flow, "purpose": purpose, "user": str(user.pk) if user else None}
    return flow["auth_uri"]


def finish(session, params):
    """Check Microsoft's answer against the flow this browser started. Returns (purpose, user id, identity)."""
    started = session.pop(FLOW_KEY, None)
    if not started:
        raise SignInFailed("This sign-in wasn't started here, or has already been used.")
    try:
        result = _app().acquire_token_by_auth_code_flow(started["flow"], params)
    except ValueError as error:  # MSAL refuses a state that doesn't match.
        raise SignInFailed(str(error)) from error
    claims = result.get("id_token_claims") if isinstance(result, dict) else None
    if not claims or "error" in result or not claims.get("tid") or not claims.get("oid"):
        raise SignInFailed(result.get("error_description", "Microsoft didn't confirm the sign-in.") if isinstance(result, dict) else "")
    identity = {
        "tid": claims["tid"], "oid": claims["oid"], "name": str(claims.get("name") or "")[:200],
        "email": str(claims.get("preferred_username") or claims.get("email") or "")[:254],
    }
    return started["purpose"], started["user"], identity


def user_for(identity):
    return User.objects.filter(entra_tenant_id=identity["tid"], entra_user_id=identity["oid"], is_active=True).first()


def remember_pending(session, identity):
    session[PENDING_KEY] = {**identity, "at": time.time()}


def pending(session):
    data = session.get(PENDING_KEY)
    if not data or time.time() - data["at"] > PENDING_SECONDS:
        session.pop(PENDING_KEY, None)
        return None
    return data


def organisation_company(tenant_id):
    """The company Microsoft colleagues from this organisation join, if one exists. Never for personal accounts."""
    if tenant_id == PERSONAL_TENANT:
        return None
    return Company.objects.filter(entra_tenant_id=tenant_id).first()


@transaction.atomic
def create_user(identity, username, company_name):
    """A new person: they join their organisation's company as a member, or start a company as its administrator."""
    company = organisation_company(identity["tid"])
    role = User.Role.MEMBER
    if company is None:
        tenant = None if identity["tid"] == PERSONAL_TENANT else identity["tid"]
        company = Company.objects.create(name=company_name or f"{username}'s company", entra_tenant_id=tenant)
        role = User.Role.ADMIN
    user = User.objects.create_user(
        username, company, email=identity["email"], display_name=identity["name"], role=role,
        entra_tenant_id=identity["tid"], entra_user_id=identity["oid"],
    )  # No password: this person signs in with Microsoft.
    record_audit(user, "user.signed_up_with_microsoft", user, company_name=company.name, role=role)
    return user


class AlreadyConnected(Exception):
    pass


@transaction.atomic
def connect(user, identity):
    """Link a Microsoft account to a signed-in username account.

    The company becomes the one this organisation's people join only when this person administers it, it isn't
    linked to another organisation, and no other company already has this organisation.
    """
    other = user_for(identity)
    if other is not None and other.pk != user.pk:
        raise AlreadyConnected("This Microsoft account is already connected to another Threadline account.")
    user.entra_tenant_id, user.entra_user_id = identity["tid"], identity["oid"]
    user.save(update_fields=["entra_tenant_id", "entra_user_id"])
    company = user.company
    adopted = (
        user.role == User.Role.ADMIN and identity["tid"] != PERSONAL_TENANT and not company.entra_tenant_id
        and organisation_company(identity["tid"]) is None
    )
    if adopted:
        company.entra_tenant_id = identity["tid"]
        company.save(update_fields=["entra_tenant_id"])
    record_audit(user, "user.microsoft_connected", user, company_joins_organisation=adopted)
    return adopted
