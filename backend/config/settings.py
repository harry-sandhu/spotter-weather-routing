import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

# Defaults here fail closed, not open: if DJANGO_DEBUG or DJANGO_ALLOWED_HOSTS
# were ever unset in a real deployment (typo'd env var key, a fresh Render
# service created without copying them over), the app should come up locked
# down rather than silently wide open with debug stack traces enabled.
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-only-not-for-production")
DEBUG = os.environ.get("DJANGO_DEBUG", "false").lower() == "true"
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

# django.contrib.auth is only here because DRF's default permission class
# (AllowAny is set below, but DRF still touches request.user on every
# request) imports django.contrib.auth.models unconditionally -- the app
# itself has no users, sessions, or real database-backed models.
INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.staticfiles",
    "rest_framework",
    "corsheaders",
    "routing_app",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

CORS_ALLOWED_ORIGINS = os.environ.get(
    "CORS_ALLOWED_ORIGINS", "http://localhost:5173"
).split(",")

STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# This API has no users or sessions -- it's a stateless calculator -- so
# every request is treated as anonymous/allowed rather than building out
# real auth for an app that has nothing to authenticate against. A basic
# per-IP throttle is still worth having: every request fans out to three
# external services (Photon, ORS, Open-Meteo/met.no), two of them on
# shared free-tier quotas, so an unthrottled public endpoint is a cheap
# way for one abusive client to burn through everyone else's quota.
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.AnonRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {"anon": "20/minute"},
}

OPENROUTESERVICE_API_KEY = os.environ.get("OPENROUTESERVICE_API_KEY", "")
