import sentry_sdk

from .base import *  # noqa: F403
from .base import env

vars().update(env.email_url("EMAIL_URL"))
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = SECURE_SSL_REDIRECT = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")  # behind a TLS proxy
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = SECURE_HSTS_PRELOAD = True
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},  # S3 in Phase 2
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
if dsn := env("SENTRY_DSN", default=""):
    sentry_sdk.init(dsn=dsn, send_default_pii=False)
if bucket := env("AWS_STORAGE_BUCKET_NAME", default=""):
    STORAGES["default"] = {"BACKEND": "storages.backends.s3.S3Storage", "OPTIONS": {
        "bucket_name": bucket, "endpoint_url": env("AWS_S3_ENDPOINT_URL", default=None),
        "access_key": env("AWS_ACCESS_KEY_ID"), "secret_key": env("AWS_SECRET_ACCESS_KEY"),
        "default_acl": None, "file_overwrite": False}}
SECURE_REDIRECT_EXEMPT = [r"^healthz/$"]  # lets the host's health check use plain HTTP
AVATARS_ENABLED = bool(bucket)  # serverless hosts have no permanent disk, so photos need a bucket
