"""The Microsoft sign-in routes. Browsers visit login/ and callback/ directly; the screens call the rest."""
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth import login
from django.http import Http404, HttpResponseRedirect
from django.views.decorators.http import require_GET
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts import microsoft
from accounts.api import CurrentUserSerializer, PublicAuthView, SignUpSerializer

BACKEND = "django.contrib.auth.backends.ModelBackend"


def _to_frontend(path, **query):
    return HttpResponseRedirect(f"{settings.FRONTEND_URL}{path}" + (f"?{urlencode(query)}" if query else ""))


@require_GET
def login_view(request):
    """Send the browser to Microsoft. ?purpose=connect links Microsoft to the signed-in account instead."""
    if not microsoft.enabled():
        raise Http404
    purpose = "connect" if request.GET.get("purpose") == "connect" else "signin"
    if purpose == "connect" and not request.user.is_authenticated:
        return _to_frontend("/sign-in")
    return HttpResponseRedirect(microsoft.start(request.session, purpose, request.user if purpose == "connect" else None))


@require_GET
def callback_view(request):
    """Microsoft sends the browser back here. Nothing is trusted until MSAL has checked state, nonce and code."""
    if not microsoft.enabled():
        raise Http404
    try:
        purpose, user_id, identity = microsoft.finish(request.session, request.GET.dict())
    except microsoft.SignInFailed:
        return _to_frontend("/sign-in", microsoft="failed")
    if purpose == "connect":
        # Only the account that started connecting can finish it.
        if not request.user.is_authenticated or str(request.user.pk) != user_id:
            return _to_frontend("/sign-in", microsoft="failed")
        try:
            microsoft.connect(request.user, identity)
        except microsoft.AlreadyConnected:
            return _to_frontend("/settings", microsoft="taken")
        return _to_frontend("/settings", microsoft="connected")
    user = microsoft.user_for(identity)
    if user is not None:
        login(request, user, backend=BACKEND)  # A fresh session ID, as with a password sign-in.
        return _to_frontend("/")
    microsoft.remember_pending(request.session, identity)
    return _to_frontend("/sign-in/microsoft")


class OptionsView(APIView):
    """What the sign-in page offers. Microsoft appears only when it's set up in .env."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"microsoft": microsoft.enabled()})


class FinishSerializer(SignUpSerializer):
    """A new Microsoft person chooses a username (and names their company, if they're starting one). No password."""

    password = None

    def validate(self, attrs):
        return attrs  # No password to check.


class PendingView(PublicAuthView):
    """The new Microsoft person waiting to choose a username, kept in their session for 10 minutes."""

    authentication_classes = []

    def get(self, request):
        data = microsoft.pending(request.session)
        if data is None:
            raise Http404
        return Response({
            "name": data["name"], "email": data["email"],
            "needs_company": microsoft.organisation_company(data["tid"]) is None,
        })

    def post(self, request):
        data = microsoft.pending(request.session)
        if data is None:
            return Response({"detail": "This sign-in has expired. Sign in with Microsoft again."}, status=400)
        serializer = FinishSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if microsoft.user_for(data) is not None:  # Finished in another tab already.
            return Response({"detail": "This Microsoft account already has a Threadline account. Sign in again."}, status=400)
        user = microsoft.create_user(data, serializer.validated_data["username"], serializer.validated_data.get("company_name", ""))
        request.session.pop(microsoft.PENDING_KEY, None)
        login(request, user, backend=BACKEND)
        return Response(CurrentUserSerializer(user).data, status=201)
