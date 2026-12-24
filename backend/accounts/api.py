from django.contrib.auth import authenticate, login, logout, password_validation
from django.db import transaction
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.domains import PUBLIC_DOMAINS, suggested_domains
from accounts.models import Company, User, normalize_username
from audit.services import record_audit
from accounts.throttles import AuthAddressThrottle, LoginUsernameThrottle

SIGN_IN_FAILED = "Username or password is incorrect."


class CurrentUserSerializer(serializers.ModelSerializer):
    company_name = serializers.CharField(source="company.name")

    class Meta:
        model = User
        fields = ["id", "username", "email", "display_name", "role", "company_name", "is_staff", "microsoft_connected"]

    microsoft_connected = serializers.SerializerMethodField()

    def get_microsoft_connected(self, user):
        return bool(user.entra_user_id)


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CurrentUserView(APIView):
    def get(self, request):
        return Response(CurrentUserSerializer(request.user).data)


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CsrfView(APIView):
    """Gives a signed-out browser the CSRF cookie it needs to sign in."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response(status=204)


class PublicAuthView(APIView):
    """Base for sign-in and sign-up: open to signed-out users, but rate limited and CSRF checked."""

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [AuthAddressThrottle]
    throttle_scope = "auth"

    # DRF skips CSRF checks for signed-out requests. This prevents login CSRF,
    # where another site signs your browser into the attacker's account.
    @method_decorator(csrf_protect)
    def dispatch(self, request, *args, **kwargs):
        return super().dispatch(request, *args, **kwargs)


class SignUpSerializer(serializers.Serializer):
    username = serializers.RegexField(
        r"^[a-z0-9._-]{3,30}$",
        error_messages={"invalid": "Use 3 to 30 letters, numbers, dots, dashes or underscores."},
    )
    password = serializers.CharField(write_only=True)
    company_name = serializers.CharField(max_length=200, required=False, allow_blank=True)

    def to_internal_value(self, data):
        data = {**data, "username": normalize_username(str(data.get("username", "")))}
        return super().to_internal_value(data)

    def validate_username(self, value):
        if User.objects.filter(username=value).exists():
            raise serializers.ValidationError("This username is taken.")
        return value

    def validate(self, attrs):
        # Django's validators check length, common passwords and similarity to the username.
        password_validation.validate_password(attrs["password"], User(username=attrs["username"]))
        return attrs


class SignUpView(PublicAuthView):
    @transaction.atomic
    def post(self, request):
        serializer = SignUpSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        company = Company.objects.create(name=data.get("company_name") or f"{data['username']}'s company")
        # The first person in a company administers it.
        user = User.objects.create_user(data["username"], company, password=data["password"], role=User.Role.ADMIN)
        login(request, user)
        return Response(CurrentUserSerializer(user).data, status=201)


class LoginView(PublicAuthView):
    throttle_classes = [AuthAddressThrottle, LoginUsernameThrottle]

    def post(self, request):
        username = normalize_username(str(request.data.get("username", "")))
        user = authenticate(request, username=username, password=str(request.data.get("password", "")))
        if user is None:
            # One message for every failure, so it doesn't reveal which usernames exist.
            return Response({"detail": SIGN_IN_FAILED}, status=400)
        login(request, user)  # Also issues a new session ID and CSRF token.
        return Response(CurrentUserSerializer(user).data)


class LogoutView(APIView):
    def post(self, request):
        logout(request)
        return Response(status=204)


class CompanyDomainsView(APIView):
    """The company's own email domains, used to label records internal. Company administrators change them."""

    def get(self, request):
        company = request.user.company
        return Response({
            "domains": list(company.email_domains), "suggested": suggested_domains(company),
            "can_edit": request.user.role == User.Role.ADMIN,
        })

    def put(self, request):
        if request.user.role != User.Role.ADMIN:
            raise PermissionDenied("Only company administrators can change the company's email domains.")
        serializer = DomainsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        company = request.user.company
        company.email_domains = sorted({d.strip().lower().lstrip("@") for d in serializer.validated_data["domains"] if d.strip()})
        company.save(update_fields=["email_domains"])
        record_audit(request.user, "company.domains_changed", company, domains=company.email_domains)
        return self.get(request)


class DomainsSerializer(serializers.Serializer):
    domains = serializers.ListField(
        child=serializers.RegexField(r"^@?[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$", max_length=253), max_length=20, allow_empty=True,
    )

    def validate_domains(self, value):
        # A public provider such as gmail.com isn't any company's own: it would make strangers count as colleagues.
        public = sorted({d.strip().lower().lstrip("@") for d in value} & PUBLIC_DOMAINS)
        if public:
            raise serializers.ValidationError(f"{', '.join(public)} is a public email provider, not your company's own domain.")
        return value
