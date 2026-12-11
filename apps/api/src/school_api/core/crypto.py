"""Application-level encryption for small secrets at rest (AES-256-GCM)."""

import base64
import binascii
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from school_api.core.config import Settings
from school_api.core.errors import AppError

_VERSION = "v1"


def _key(settings: Settings) -> bytes:
    if settings.data_encryption_key is None:
        raise AppError(503, "not_configured", "Encryption key is not configured")
    try:
        key = base64.b64decode(settings.data_encryption_key.get_secret_value(), validate=True)
    except binascii.Error:
        raise AppError(503, "not_configured", "Encryption key is invalid") from None
    if len(key) != 32:
        raise AppError(503, "not_configured", "Encryption key must be 32 bytes (base64)")
    return key


def encrypt(settings: Settings, plaintext: str, associated_data: str) -> str:
    nonce = os.urandom(12)
    ct = AESGCM(_key(settings)).encrypt(nonce, plaintext.encode(), associated_data.encode())
    return f"{_VERSION}:{base64.b64encode(nonce + ct).decode()}"


def decrypt(settings: Settings, token: str, associated_data: str) -> str:
    version, _, payload = token.partition(":")
    if version != _VERSION:
        raise ValueError("unknown ciphertext version")
    raw = base64.b64decode(payload)
    return AESGCM(_key(settings)).decrypt(raw[:12], raw[12:], associated_data.encode()).decode()
