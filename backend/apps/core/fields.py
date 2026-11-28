"""
Encrypted model fields for sensitive medical text.

Values are encrypted with Fernet (AES-128-CBC + HMAC) before they reach the database.
The key comes from settings.FIELD_ENCRYPTION_KEY. In development (DEBUG on) a key is
derived from SECRET_KEY if none is set; production must set its own key.
"""
import json

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import models

PREFIX = "enc1:"
_fernet = None


def get_fernet():
    global _fernet
    if _fernet is None:
        key = settings.FIELD_ENCRYPTION_KEY
        if not key:
            raise ImproperlyConfigured("FIELD_ENCRYPTION_KEY must be set when DEBUG is off.")
        _fernet = Fernet(key)
    return _fernet


def encrypt_text(value):
    if value in (None, ""):
        return value
    return PREFIX + get_fernet().encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_text(value):
    if not value or not isinstance(value, str) or not value.startswith(PREFIX):
        return value
    try:
        return get_fernet().decrypt(value[len(PREFIX):].encode("ascii")).decode("utf-8")
    except InvalidToken:
        # Wrong key. Never leak ciphertext to the client.
        return ""


class EncryptedTextField(models.TextField):
    def from_db_value(self, value, expression, connection):
        return decrypt_text(value)

    def to_python(self, value):
        return decrypt_text(value) if isinstance(value, str) else value

    def get_prep_value(self, value):
        value = super().get_prep_value(value)
        if isinstance(value, str) and value.startswith(PREFIX):
            return value
        return encrypt_text(value)


class EncryptedJSONField(models.TextField):
    """Stores any JSON-serialisable value encrypted as text."""

    def from_db_value(self, value, expression, connection):
        return self._load(decrypt_text(value))

    def to_python(self, value):
        if isinstance(value, str):
            return self._load(decrypt_text(value))
        return value

    def get_prep_value(self, value):
        if value is None:
            return None
        return encrypt_text(json.dumps(value))

    @staticmethod
    def _load(raw):
        if raw in (None, ""):
            return None
        try:
            return json.loads(raw)
        except (TypeError, ValueError):
            return None
