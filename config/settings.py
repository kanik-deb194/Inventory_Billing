"""
Django settings for the Inventory & Billing System.

Works out of the box for local development: no .env file is required.
Optional values (secret key, debug, Cloudinary) can be put in a `.env` file next to manage.py
(see `.env.example`).
"""

import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# Tiny .env loader (no extra package needed)
# ---------------------------------------------------------------------------
def _load_env_file(path):
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip()
        if value[:1] in {'"', "'"} and value[:1] in value[1:]:
            value = value[1:value.index(value[0], 1)]      # "quoted value"  # comment
        elif " #" in value:
            value = value.split(" #", 1)[0].strip()        # value  # comment
        os.environ.setdefault(key.strip(), value)


_load_env_file(BASE_DIR / ".env")


def env(key, default=""):
    return os.environ.get(key, default)


def env_bool(key, default=False):
    return env(key, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def env_list(key, default=""):
    return [item.strip() for item in env(key, default).split(",") if item.strip()]


# ---------------------------------------------------------------------------
# Core
# ---------------------------------------------------------------------------
# A development key is used when SECRET_KEY is not set. Set your own in .env for deployment.
SECRET_KEY = env("SECRET_KEY", "django-insecure-dev-only-9g_iq*hrk&&2$pyk&$#9_h!kd%6wcujjw!i3#=4&k@2!r_an9f")

# Vercel sets VERCEL=1 on every build and request. On Vercel, DEBUG is off unless you turn it on.
ON_VERCEL = bool(env("VERCEL"))
DEBUG = env_bool("DEBUG", not ON_VERCEL)

ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "127.0.0.1,localhost,0.0.0.0")
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS", "")
if ON_VERCEL:
    # Every Vercel address (production + preview links) works without extra settings.
    ALLOWED_HOSTS += [".vercel.app"]
    CSRF_TRUSTED_ORIGINS += ["https://*.vercel.app"]
    for host in (env("VERCEL_PROJECT_PRODUCTION_URL"), env("VERCEL_URL")):
        if host:
            ALLOWED_HOSTS.append(host)
            CSRF_TRUSTED_ORIGINS.append(f"https://{host}")
    # Vercel serves HTTPS and forwards requests to Django; trust its "this was HTTPS" header.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    # Project apps
    "apps.core",
    "apps.accounts",
    "apps.inventory",
    "apps.billing",
    "apps.reports",
    "apps.reorders",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.gzip.GZipMiddleware",  # smaller pages, faster loads
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.core.middleware.SecurityHeadersMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.core.context_processors.site",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"


# ---------------------------------------------------------------------------
# Database
# * DATABASE_URL set (Supabase Postgres on Vercel)  -> PostgreSQL
# * DATABASE_URL not set (your own computer)          -> the SQLite file shipped with demo data
# Django's ORM prevents SQL injection either way.
# ---------------------------------------------------------------------------
DATABASE_URL = env("DATABASE_URL", "").strip()

if DATABASE_URL:
    from urllib.parse import parse_qsl, unquote, urlparse

    _db = urlparse(DATABASE_URL)
    _db_options = dict(parse_qsl(_db.query))
    _db_options.setdefault("sslmode", "require")  # Supabase only accepts encrypted connections
    _db_port = _db.port or 5432
    if _db_port == 6543:
        # Transaction pooler: no prepared statements (psycopg would otherwise prepare repeated queries).
        _db_options["prepare_threshold"] = None
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": unquote(_db.path.lstrip("/")) or "postgres",
            "USER": unquote(_db.username or ""),
            "PASSWORD": unquote(_db.password or ""),
            "HOST": _db.hostname,
            "PORT": str(_db_port),
            "OPTIONS": _db_options,
            # Serverless: open a fresh connection per request; Supabase's pooler keeps them cheap.
            "CONN_MAX_AGE": int(env("DB_CONN_MAX_AGE", "0")),
            "CONN_HEALTH_CHECKS": True,
            # Supabase "Transaction pooler" (port 6543) does not support server-side cursors.
            "DISABLE_SERVER_SIDE_CURSORS": _db_port == 6543 or env_bool("DB_DISABLE_SERVER_SIDE_CURSORS", False),
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
            "CONN_MAX_AGE": 60,  # reuse the connection between requests
            "OPTIONS": {
                # WAL mode: readers never wait for writers, so pages stay fast during sales.
                "init_command": "PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL; PRAGMA foreign_keys=ON;",
                "transaction_mode": "IMMEDIATE",
            },
        }
    }

CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "stockease"}}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# ---------------------------------------------------------------------------
# Authentication (passwords are stored as PBKDF2 hashes by Django, never plain text)
# ---------------------------------------------------------------------------
AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "core:home"
LOGOUT_REDIRECT_URL = "accounts:login"


# ---------------------------------------------------------------------------
# Internationalisation
# ---------------------------------------------------------------------------
LANGUAGE_CODE = "en-us"
TIME_ZONE = env("TIME_ZONE", "Asia/Dhaka")
USE_I18N = True
USE_TZ = True


# ---------------------------------------------------------------------------
# Static files and uploaded images
# ---------------------------------------------------------------------------
STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

# Ground rule: images live in an outside bucket. Put CLOUDINARY_URL in .env and product
# images go to Cloudinary. Without it, the app still works and stores images locally in
# MEDIA_ROOT so nothing ever breaks during development.
CLOUDINARY_URL = env("CLOUDINARY_URL", "")
USE_CLOUDINARY = False
if CLOUDINARY_URL:
    try:
        import cloudinary  # noqa: F401

        USE_CLOUDINARY = True
    except ImportError:  # package not installed: fall back to local storage
        USE_CLOUDINARY = False

STORAGES = {
    "default": {
        "BACKEND": (
            "apps.core.storage.CloudinaryMediaStorage"
            if USE_CLOUDINARY
            else "django.core.files.storage.FileSystemStorage"
        ),
    },
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}

FILE_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
MAX_IMAGE_UPLOAD_MB = 2


# ---------------------------------------------------------------------------
# Security
# ---------------------------------------------------------------------------
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_AGE = 60 * 60 * 24 * 30  # "Remember me" lasts 30 days; otherwise the session ends with the browser
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_HTTPONLY = False
CSRF_FAILURE_VIEW = "apps.core.views.csrf_failure"
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
if not DEBUG and env_bool("SECURE_COOKIES", ON_VERCEL):  # turn on when served over HTTPS
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30
PASSWORD_RESET_TIMEOUT = 60 * 60 * 2  # reset links work for 2 hours


# ---------------------------------------------------------------------------
# Email (real SMTP) — verification links, password resets and supplier reorder emails.
# Put your SMTP details in .env (see README, e.g. a Gmail App Password).
# Without them the app still works: emails are saved in the "dev inbox" (/dev/inbox/)
# and printed in the terminal, so you can click the links while testing.
# ---------------------------------------------------------------------------
EMAIL_HOST = env("EMAIL_HOST", "smtp.gmail.com")
EMAIL_PORT = int(env("EMAIL_PORT", "587"))
EMAIL_HOST_USER = env("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", "").replace(" ", "")  # Gmail shows app passwords with spaces
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", EMAIL_PORT == 587)
EMAIL_USE_SSL = env_bool("EMAIL_USE_SSL", EMAIL_PORT == 465)
EMAIL_TIMEOUT = 15
EMAIL_CONFIGURED = bool(EMAIL_HOST_USER and EMAIL_HOST_PASSWORD)
EMAIL_BACKEND = env(
    "EMAIL_BACKEND",
    "apps.core.mail.LoggingSMTPBackend" if EMAIL_CONFIGURED else "apps.core.mail.NotConfiguredBackend",
)
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", f"StockEase <{EMAIL_HOST_USER or 'no-reply@stockease.local'}>")
SHOP_EMAIL = env("SHOP_EMAIL", EMAIL_HOST_USER or "orders@stockease.local")
# Send emails/SMS in the background so pages never wait for the mail server.
# On Vercel a background thread can be frozen as soon as the page is sent, so send right away there.
MESSAGING_ASYNC = env_bool("MESSAGING_ASYNC", not ON_VERCEL)

# SMS (real) — phone verification codes and SMS to suppliers without email.
# Uses Twilio when these are set; otherwise SMS also go to the dev inbox.
TWILIO_ACCOUNT_SID = env("TWILIO_ACCOUNT_SID", "")
TWILIO_AUTH_TOKEN = env("TWILIO_AUTH_TOKEN", "")
TWILIO_FROM_NUMBER = env("TWILIO_FROM_NUMBER", "")
SMS_CONFIGURED = bool(TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN and TWILIO_FROM_NUMBER)

# Automated tests never send real messages and never run them in the background.
TESTING = len(sys.argv) > 1 and sys.argv[1] == "test"
if TESTING:
    SMS_CONFIGURED = False
    MESSAGING_ASYNC = False
DEFAULT_PHONE_REGION = env("DEFAULT_PHONE_REGION", "BD")  # local numbers like 017... become +8801...

# Verification rules
EMAIL_VERIFICATION_MAX_AGE = 60 * 60 * 24   # verification links work for 24 hours
PHONE_CODE_TTL = 10 * 60                    # phone codes work for 10 minutes
PHONE_CODE_MAX_ATTEMPTS = 5
RESEND_COOLDOWN = 60                        # seconds between "resend" clicks


# ---------------------------------------------------------------------------
# Shop details shown in the header and on printed invoices
# ---------------------------------------------------------------------------
SITE_NAME = env("SITE_NAME", "StockEase")
CURRENCY = env("CURRENCY", "৳")
SHOP_ADDRESS = env("SHOP_ADDRESS", "United City, Madani Avenue, Badda, Dhaka 1212")
SHOP_PHONE = env("SHOP_PHONE", "+880 1700-000000")


# ---------------------------------------------------------------------------
# Logging (emails, SMS and supplier notifications are also written to the console)
# ---------------------------------------------------------------------------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"simple": {"format": "[{levelname}] {name}: {message}", "style": "{"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "simple"}},
    "loggers": {
        "apps": {"handlers": ["console"], "level": "INFO", "propagate": False},
    },
}
