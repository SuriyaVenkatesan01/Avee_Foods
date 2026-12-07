"""Django settings for avee_foods project (Vercel + Supabase)."""

from decimal import Decimal
from pathlib import Path
import os
import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent


# Local .env loader (only used when running on your own machine)

_ENV_FILE = BASE_DIR / ".env"
if _ENV_FILE.exists():
    for _line in _ENV_FILE.read_text(encoding="utf-8").splitlines():
        _line = _line.strip()
        if not _line or _line.startswith("#") or "=" not in _line:
            continue
        _k, _, _v = _line.partition("=")
        os.environ.setdefault(_k.strip(), _v.strip().strip("\"'"))


DEBUG = os.environ.get("DJANGO_DEBUG", "").lower() in ("1", "true", "yes")

# Set DJANGO_SECRET_KEY in Vercel -> Settings -> Environment Variables
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY") or (
    "dev-only-insecure-key" if DEBUG else None
)
if not SECRET_KEY:
    raise RuntimeError("DJANGO_SECRET_KEY is not set in the environment.")


ALLOWED_HOSTS = [
    ".aveefoods.in",
    ".vercel.app",
    "localhost",
    "127.0.0.1",
]

for _var in (
    "VERCEL_URL",
    "VERCEL_BRANCH_URL",
    "VERCEL_PROJECT_PRODUCTION_URL",
):
    _host = os.environ.get(_var, "").strip()
    _host = _host.split("://", 1)[-1].split("/", 1)[0]
    if _host and _host not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append(_host)


CSRF_TRUSTED_ORIGINS = [
    "https://*.aveefoods.in",
    "https://aveefoods.in",
    "https://*.vercel.app",
]


if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True


# Application definition

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sitemaps",
    "website",
    "dashboard",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "avee_foods.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "website.context_processors.storefront",
            ],
        },
    },
]

WSGI_APPLICATION = "avee_foods.wsgi.application"


# Database (Supabase Postgres via the Vercel integration)

_SERVERLESS = bool(os.environ.get("VERCEL"))

_DATABASE_URL = (
    os.environ.get("POSTGRES_URL_NON_POOLING", "").strip()
    or os.environ.get("POSTGRES_URL", "").strip()
    or os.environ.get("DATABASE_URL", "").strip()
)

if _DATABASE_URL:
    DATABASES = {
        "default": dj_database_url.parse(
            _DATABASE_URL,
            conn_max_age=0 if _SERVERLESS else 600,
            ssl_require=True,
        )
    }
elif DEBUG:
    # Local fallback when no database URL is set
    DATABASES = {
        "default": dj_database_url.parse(f"sqlite:///{BASE_DIR / 'db.sqlite3'}")
    }
else:
    raise RuntimeError(
        "No database URL found. Connect the Supabase integration to this "
        "Vercel project (it adds POSTGRES_URL_NON_POOLING) for every environment."
    )


# Password validation

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]


# Internationalization

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True


# Static files

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]


# Media files (Vercel's filesystem is read-only, so Cloudinary is required there)

USE_CLOUDINARY = bool(os.environ.get("CLOUDINARY_URL", "").strip())

if USE_CLOUDINARY:
    INSTALLED_APPS += ["cloudinary", "cloudinary_storage"]
    _MEDIA_BACKEND = "avee_foods.storage.MediaStorage"
else:
    _MEDIA_BACKEND = "django.core.files.storage.FileSystemStorage"

MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

STORAGES = {
    "default": {"BACKEND": _MEDIA_BACKEND},
    "staticfiles": {
        "BACKEND": "avee_foods.storage.ForgivingManifestStaticFilesStorage"
    },
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "dashboard:login"
LOGIN_REDIRECT_URL = "dashboard:home"

SESSION_COOKIE_AGE = 60 * 60 * 24 * 30
SESSION_SAVE_EVERY_REQUEST = True


# Storefront

_test_mode = os.environ.get("PAYMENT_TEST_MODE", "").strip().lower()
PAYMENT_TEST_MODE = _test_mode in ("1", "true", "yes") if _test_mode else DEBUG

STORE = {
    "name": "Avee Foods",
    "shipping_fee": Decimal("60.00"),
    "free_shipping_above": Decimal("1000.00"),
    "cod_available": False,
    "upi_id": "suriya16696@oksbi",
    "upi_payee": "Suriya Venkatesan",
    "upi_enabled": True,
    "support_phone": "+91 70105 46105",
    "whatsapp": "917010546105",
    "support_email": "aveeoils@gmail.com",
    "facebook": "",
    "instagram": "",
    "youtube": "",
    "address": "157/2, Chettiyar Street, Pudur, Periyamoor Post, Gingee Tk, Villupuram DT 604151",
    "delivery_days": 4,
    "gst_number": "33ABCDE1234F1Z5",
    "fssai_number": "22426354000527",
}


# Email (Gmail SMTP; set EMAIL_HOST_PASSWORD = Gmail App Password in Vercel env)

COMPANY_EMAIL = "aveeoils@gmail.com"

SITE_URL = os.environ.get("SITE_URL", "https://www.aveefoods.in").rstrip("/")

EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", COMPANY_EMAIL)
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "vsxxfuysqurbvvzp")

if EMAIL_HOST_PASSWORD:
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
else:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

EMAIL_HOST = "smtp.gmail.com"
EMAIL_PORT = 587
EMAIL_USE_TLS = True
EMAIL_TIMEOUT = 20

DEFAULT_FROM_EMAIL = f"Avee Foods <{EMAIL_HOST_USER}>"
SERVER_EMAIL = EMAIL_HOST_USER

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {"website": {"handlers": ["console"], "level": "INFO"}},
}

ORDER_OTP_LENGTH = 6
ORDER_OTP_TTL_SECONDS = 10 * 60
ORDER_OTP_MAX_ATTEMPTS = 5