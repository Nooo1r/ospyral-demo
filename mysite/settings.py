"""Local demo configuration. No production settings or credentials are loaded."""
import base64
import hashlib
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
STATE_DIR = BASE_DIR / "var"
STATE_DIR.mkdir(exist_ok=True)
DEMO_MODE = True
DEBUG = os.environ.get("DEMO_DEBUG", "1") == "1"
# Public demo-only defaults: never use this configuration for production data.
SECRET_KEY = os.environ.get("DEMO_SECRET_KEY", "ospyral-public-local-demo-only-2026")
ENCRYPTION_KEY = base64.urlsafe_b64encode(
    hashlib.sha256(b"ospyral-public-demo-content-key").digest()
)
ALLOWED_HOSTS = [host.strip() for host in os.environ.get(
    "DEMO_ALLOWED_HOSTS", "localhost,127.0.0.1,[::1]"
).split(",") if host.strip()]

INSTALLED_APPS = [
    "django.contrib.auth", "django.contrib.contenttypes", "django.contrib.sessions",
    "django.contrib.messages", "django.contrib.staticfiles", "django.contrib.humanize",
    "users", "demo", "widget_tweaks", "crispy_forms", "crispy_bootstrap5", "csp",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "demo.middleware.OfflineAssetsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "mysite.urls"
WSGI_APPLICATION = "mysite.wsgi.application"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
        "users.context_processors.wallet_summary",
        "users.context_processors.sidebar_notifications",
        "users.context_processors.get_admin_nav_context",
    ]},
}]
DATABASES = {"default": {
    "ENGINE": "django.db.backends.sqlite3", "NAME": STATE_DIR / "demo.sqlite3",
    # Serialize writes, including concurrent purchases, on SQLite.
    "OPTIONS": {"timeout": 20, "transaction_mode": "IMMEDIATE"},
    "TEST": {"NAME": STATE_DIR / "test-demo.sqlite3"},
}}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_USER_MODEL = "users.CustomUser"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
]
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "catalog"
LOGOUT_REDIRECT_URL = "home"
LANGUAGE_CODE = "ru"
LANGUAGES = [("ru", "Русский"), ("en", "English")]
LOCALE_PATHS = [BASE_DIR / "locale"]
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
STATIC_URL = "/static/"
STATIC_ROOT = STATE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
MEDIA_ROOT = STATE_DIR / "media"
# Originals are served by an authenticated view, never by a /media/ URL.
MEDIA_URL = "/private-media/"
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 6 * 1024 * 1024
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
CHAIN_ID = 0
TON_USDT_DECIMALS = 6
DEMO_START_BALANCE = 1000
CRISPY_ALLOWED_TEMPLATE_PACKS = ("bootstrap5",)
CRISPY_TEMPLATE_PACK = "bootstrap5"
ESCROW_CONTRACT_ADDRESS = ""
USERS_ADMIN_URL = "demo-admin"
AUTHENTICATION_BACKENDS = ["users.backends.EmailBackend", "django.contrib.auth.backends.ModelBackend"]
LOGIN_REDIRECT_URL = "dashboard"
TURNSTILE_ENABLED = False
CF_TURNSTILE_SITE_KEY = ""
DEPOSITS_ENABLED = False
WITHDRAWALS_ENABLED = False
USE_EVM_ONCHAIN = False
USE_CRYPTO_ONCHAIN = False
CRYPTO_MODE = "DEMO"
LINK_BOT_TOKEN = ""
LINK_BOT_USERNAME = ""
SUPPORT_BOT_USERNAME = ""
PARTNERS_BOT_USERNAME = ""
PARTNERS_ADMIN_CHAT_ID = 0
