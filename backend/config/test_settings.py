"""Settings for pytest. Tests always use the local database, never Supabase."""
import os

import dj_database_url

from config.settings import *  # noqa: F403

DATABASES = {
    "default": dj_database_url.parse(
        os.environ.get("TEST_DATABASE_URL", "postgres://postgres:postgres@localhost:5433/app")
    )
}

FRONTEND_URL = "http://frontend.test"
# Settings built from FRONTEND_URL follow it, as they do in production.
CORS_ALLOWED_ORIGINS = CSRF_TRUSTED_ORIGINS = [FRONTEND_URL]

# Tests make many requests quickly. Throttling tests set their own low limits.
REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"] = {  # noqa: F405
    "user": "100000/min",
    "auth": "100000/min",
    "login_username": "100000/min",
    "chat": "100000/min",
}
# Hashing is deliberately slow. Tests use one fast round, never production.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# Tests never call a real AI service.
AI_PROVIDER = "fake"
AI_INLINE = True
