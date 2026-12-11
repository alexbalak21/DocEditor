"""RFC 6238 TOTP (SHA-1, 6 digits, 30 s) — what Google Authenticator / Aegis / 1Password expect."""
import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

PERIOD, DIGITS = 30, 6


def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _hotp(secret: str, counter: int) -> str:
    key = base64.b32decode(secret + "=" * (-len(secret) % 8), casefold=True)
    mac = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    o = mac[-1] & 0x0F
    code = (struct.unpack(">I", mac[o:o + 4])[0] & 0x7FFFFFFF) % (10 ** DIGITS)
    return str(code).zfill(DIGITS)


def code_at(secret: str, ts=None) -> str:
    return _hotp(secret, int((ts if ts is not None else time.time()) // PERIOD))


def verify(secret: str, code: str, window: int = 1, ts=None):
    """Return the matching time step (int) or None. Caller enforces replay protection."""
    code = "".join(ch for ch in str(code) if ch.isdigit())
    if len(code) != DIGITS:
        return None
    step = int((ts if ts is not None else time.time()) // PERIOD)
    for s in range(step - window, step + window + 1):
        if hmac.compare_digest(_hotp(secret, s), code):
            return s
    return None


def otpauth_uri(secret: str, email: str, issuer: str) -> str:
    return (f"otpauth://totp/{quote(issuer)}:{quote(email)}?secret={secret}"
            f"&issuer={quote(issuer)}&algorithm=SHA1&digits={DIGITS}&period={PERIOD}")
