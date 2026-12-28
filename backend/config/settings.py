from pathlib import Path
import os
import dj_database_url
from corsheaders.defaults import default_headers
from dotenv import load_dotenv

from config.env import required

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

# Core settings, all read from backend/.env (see backend/.env.example).
SECRET_KEY = required("DJANGO_SECRET_KEY")
DEBUG = os.environ.get("DJANGO_DEBUG", "").strip().lower() in ("1", "true", "yes")
ALLOWED_HOSTS = [h.strip() for h in required("DJANGO_ALLOWED_HOSTS").split(",") if h.strip()]
DATABASES = {
    "default": dj_database_url.parse(
        required("DATABASE_URL"), conn_max_age=60, conn_health_checks=True
    )
}

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "rest_framework",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LANGUAGE_CODE = "en-au"
# Every date is a day in this time zone, so an email at 1am in Dubai counts as that day, not the day before.
TIME_ZONE = os.environ.get("TIME_ZONE", "Asia/Dubai")
USE_TZ = True

REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "UNAUTHENTICATED_USER": None,
}

INSTALLED_APPS += ["core"]

INSTALLED_APPS += ["django.contrib.auth", "django.contrib.sessions", "accounts"]
AUTH_USER_MODEL = "accounts.User"

MIDDLEWARE += [
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
]

FRONTEND_URL = required("FRONTEND_URL")

# Optional: "Sign in with Microsoft". Without all three, the button is hidden and the app runs as usual.
# The redirect address is the callback as Microsoft calls it: through Vite locally, on the API's address when hosted.
MICROSOFT_CLIENT_ID = os.environ.get("MICROSOFT_CLIENT_ID", "").strip()
MICROSOFT_CLIENT_SECRET = os.environ.get("MICROSOFT_CLIENT_SECRET", "").strip()
MICROSOFT_REDIRECT_URI = os.environ.get("MICROSOFT_REDIRECT_URI", "").strip()

SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Production: the frontend (threadlinecm.com) calls the API (api.threadlinecm.com).
# Locally COOKIE_DOMAIN is unset and Vite forwards /api, so none of this changes development.
INSTALLED_APPS += ["corsheaders"]
MIDDLEWARE.insert(0, "corsheaders.middleware.CorsMiddleware")
CORS_ALLOWED_ORIGINS = [FRONTEND_URL]
CORS_ALLOW_CREDENTIALS = True
# Let the frontend read a download's file name, which the browser hides from other addresses by default.
# The app sends these again with a request a person has said yes to (core/confirm.py).
CORS_ALLOW_HEADERS = [*default_headers, "x-confirmed", "x-reason"]
CORS_EXPOSE_HEADERS = ["Content-Disposition"]
CSRF_TRUSTED_ORIGINS = [FRONTEND_URL]
SESSION_COOKIE_DOMAIN = os.environ.get("COOKIE_DOMAIN") or None
CSRF_COOKIE_DOMAIN = os.environ.get("COOKIE_DOMAIN") or None

REST_FRAMEWORK.pop("UNAUTHENTICATED_USER")
REST_FRAMEWORK["DEFAULT_AUTHENTICATION_CLASSES"] = ["accounts.authentication.SessionAuthentication401"]

INSTALLED_APPS += ["projects"]

INSTALLED_APPS += ["audit"]

INSTALLED_APPS += ["records"]

INSTALLED_APPS += ["django.contrib.postgres", "contracts"]

INSTALLED_APPS += ["assistant"]

# Security settings. See the Threadline Security Design document.
from django.utils.csp import CSP  # noqa: E402

MIDDLEWARE += [
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django.middleware.csp.ContentSecurityPolicyMiddleware",
]
X_FRAME_OPTIONS = "DENY"
# The API only returns JSON, so its responses never need to load anything.
SECURE_CSP = {"default-src": [CSP.NONE], "frame-ancestors": [CSP.NONE]}
SESSION_COOKIE_AGE = 12 * 60 * 60  # 12 hours
REST_FRAMEWORK["DEFAULT_THROTTLE_CLASSES"] = ["rest_framework.throttling.UserRateThrottle"]
REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"] = {"user": "600/min"}

# Passwords. PBKDF2-SHA256 with a random salt per password is Django's default.
# It's listed here so the choice is visible. Django adds iterations in newer versions
# and upgrades each stored hash the next time that user signs in.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.PBKDF2PasswordHasher"]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"].update({"auth": "20/min", "login_username": "5/min"})
# Each chat message costs money with the AI provider.
REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]["chat"] = "20/min"

# See projects/policy.py. False limits project members to the project's company.
PROJECT_MEMBERS_FROM_ANY_COMPANY = True

# AI service. See core/ai.py. The key is optional, and only the chatbot needs it.
AI_PROVIDER = os.environ.get("AI_PROVIDER", "openai")
# Run background AI work straight away instead of in a thread. Tests turn this on.
AI_INLINE = False
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")
OPENAI_CHAT_MODEL = os.environ.get("OPENAI_CHAT_MODEL", "gpt-6.2-astra")
OPENAI_EMBEDDING_MODEL = os.environ.get("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")

# "hybrid" searches for relevant clauses. "full" sends the whole contract. See contracts/search.py.
CONTRACT_CONTEXT_MODE = os.environ.get("CONTRACT_CONTEXT_MODE", "hybrid")

INSTALLED_APPS += ["reports"]

INSTALLED_APPS += ["drafting"]

INSTALLED_APPS += ["tracking"]

# Email attachments are kept here, outside anything the web server serves. They're downloaded only through the
# API, by project members. Never commit this folder.
MEDIA_ROOT = Path(os.environ.get("MEDIA_ROOT", BASE_DIR / "private_media"))
# Attachments larger than this are kept but not read.
ATTACHMENT_READ_MAX_BYTES = int(os.environ.get("ATTACHMENT_READ_MAX_BYTES", 15 * 1024 * 1024))
# Scanned pages are read with the AI, page by page; this caps the pages read per attachment.
OCR_MAX_PAGES = int(os.environ.get("OCR_MAX_PAGES", 10))

# Reading a mailbox over IMAP, for sync_mail. See records/mail_sync.py. The password stays in .env.
IMAP_HOST = os.environ.get("IMAP_HOST", "imap.gmail.com")
IMAP_USERNAME = os.environ.get("IMAP_USERNAME", "")
IMAP_PASSWORD = os.environ.get("IMAP_PASSWORD", "")
# Optional. Only emails to or from these addresses are imported, so the rest of a personal mailbox stays out.
IMAP_ONLY_ADDRESSES = [a.strip().lower() for a in os.environ.get("IMAP_ONLY_ADDRESSES", "").split(",") if a.strip()]
