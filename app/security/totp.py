"""Admin TOTP (RFC 6238) utilities with encrypted secret and single-use recovery codes."""

import base64
import hashlib
import hmac
import logging
import os
import secrets
import struct
import time

from flask import current_app
from werkzeug.security import check_password_hash, generate_password_hash

logger = logging.getLogger(__name__)


def _derive_key() -> bytes:
    """Derive a 32-byte key from the Flask SECRET_KEY (or fallback env key)."""
    raw = (
        current_app.config.get("TOTP_ENCRYPTION_KEY")
        or current_app.config.get("SECRET_KEY")
        or os.environ.get("SECRET_KEY")
        or "dev-totp-key"
    )
    if isinstance(raw, bytes):
        raw_bytes = raw
    else:
        raw_bytes = raw.encode("utf-8")
    return hashlib.sha256(raw_bytes).digest()


def _xor_crypt(data: bytes, key: bytes) -> bytes:
    """Symmetric keystream XOR using HMAC-SHA256 blocks (offline stdlib fallback)."""
    out = bytearray()
    counter = 0
    while len(out) < len(data):
        block = hmac.new(key, struct.pack(">Q", counter), hashlib.sha256).digest()
        out.extend(block)
        counter += 1
    return bytes(a ^ b for a, b in zip(data, out[: len(data)], strict=True))


def generate_totp_secret() -> str:
    """Return a new base32-encoded 160-bit TOTP secret."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def encrypt_secret(secret: str) -> str:
    """Encrypt a plaintext TOTP secret for storage in users.totp_secret_encrypted."""
    if not secret:
        raise ValueError("TOTP secret must not be empty.")
    try:
        from cryptography.fernet import Fernet

        fernet_key = base64.urlsafe_b64encode(_derive_key())
        token = Fernet(fernet_key).encrypt(secret.encode("utf-8"))
        return "fernet:" + token.decode("ascii")
    except Exception:
        key = _derive_key()
        nonce = secrets.token_bytes(16)
        stream_key = hashlib.sha256(key + nonce).digest()
        ct = _xor_crypt(secret.encode("utf-8"), stream_key)
        mac = hmac.new(stream_key, nonce + ct, hashlib.sha256).digest()
        blob = base64.urlsafe_b64encode(nonce + mac + ct).decode("ascii")
        return "hmac:" + blob


def decrypt_secret(encrypted_secret: str) -> str:
    """Decrypt a stored TOTP secret."""
    if not encrypted_secret:
        raise ValueError("Encrypted TOTP secret must not be empty.")
    if encrypted_secret.startswith("fernet:"):
        from cryptography.fernet import Fernet

        fernet_key = base64.urlsafe_b64encode(_derive_key())
        token = encrypted_secret[len("fernet:") :].encode("ascii")
        return Fernet(fernet_key).decrypt(token).decode("utf-8")
    if encrypted_secret.startswith("hmac:"):
        raw = base64.urlsafe_b64decode(encrypted_secret[len("hmac:") :].encode("ascii"))
        nonce, mac, ct = raw[:16], raw[16:48], raw[48:]
        stream_key = hashlib.sha256(_derive_key() + nonce).digest()
        expected_mac = hmac.new(stream_key, nonce + ct, hashlib.sha256).digest()
        if not hmac.compare_digest(mac, expected_mac):
            logger.warning("TOTP secret integrity check failed.")
            raise ValueError("Invalid encrypted TOTP secret.")
        return _xor_crypt(ct, stream_key).decode("utf-8")
    # Plaintext fallback is not allowed
    logger.warning("Rejected unrecognised TOTP secret format.")
    raise ValueError("Unsupported encrypted TOTP secret format.")


def _pad_base32(secret: str) -> bytes:
    cleaned = secret.strip().replace(" ", "").upper()
    padding = (-len(cleaned)) % 8
    return base64.b32decode(cleaned + ("=" * padding), casefold=True)


def totp_code(secret: str, for_time: int | None = None, step: int = 30, digits: int = 6) -> str:
    """Compute a 6-digit RFC 6238 TOTP code for the given secret and timestamp."""
    if for_time is None:
        for_time = int(time.time())
    counter = int(for_time) // step
    key = _pad_base32(secret)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code_int = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(code_int % (10**digits)).zfill(digits)


def verify_totp(secret: str, code: str, window: int = 1, for_time: int | None = None, step: int = 30) -> bool:
    """Verify a TOTP code allowing +/- `window` time steps."""
    if not secret or not code:
        return False
    candidate = str(code).strip().replace(" ", "")
    if not candidate.isdigit() or len(candidate) != 6:
        return False
    now = int(time.time()) if for_time is None else int(for_time)
    for offset in range(-window, window + 1):
        expected = totp_code(secret, for_time=now + (offset * step), step=step)
        if hmac.compare_digest(expected, candidate):
            return True
    logger.warning("TOTP verification failed.")
    return False


def generate_recovery_codes(count: int = 8) -> tuple[list[str], list[str]]:
    """Generate single-use recovery codes and their password hashes.

    Returns (plaintext_codes, hashed_codes). Never log plaintext codes.
    """
    plain_codes = [secrets.token_hex(4) for _ in range(count)]
    hashed_codes = [generate_password_hash(code) for code in plain_codes]
    return plain_codes, hashed_codes


def consume_recovery_code(hashed_codes: list[str], submitted_code: str) -> tuple[bool, list[str]]:
    """Validate and remove a single-use recovery code from the hashed list.

    Returns (matched, remaining_hashed_codes).
    """
    if not hashed_codes or not submitted_code:
        return False, list(hashed_codes or [])
    candidate = str(submitted_code).strip().lower()
    for idx, h in enumerate(hashed_codes):
        if check_password_hash(h, candidate):
            remaining = list(hashed_codes[:idx]) + list(hashed_codes[idx + 1 :])
            logger.info("Admin TOTP recovery code consumed.")
            return True, remaining
    logger.warning("Admin TOTP recovery code verification failed.")
    return False, list(hashed_codes)
