"""libsodium secretbox, byte-compatible with the PHP app: base64(nonce24 || ciphertext)."""
import base64
import binascii
import hashlib
import hmac

import nacl.secret
import nacl.utils
from flask import current_app

_NONCE = nacl.secret.SecretBox.NONCE_SIZE  # 24


def _key() -> bytes:
    b64 = current_app.config.get("APP_KEY", "")
    if not b64:
        raise RuntimeError("APP_KEY is not set (base64 of 32 random bytes).")
    try:
        key = base64.b64decode(b64, validate=True)
    except binascii.Error as e:
        raise RuntimeError("APP_KEY is not valid base64.") from e
    if len(key) != 32:
        raise RuntimeError("APP_KEY must decode to exactly 32 bytes.")
    return key


def generate_key() -> str:
    return base64.b64encode(nacl.utils.random(32)).decode()


def encrypt(plaintext: str) -> str:
    if plaintext is None or plaintext == "":
        return ""
    box = nacl.secret.SecretBox(_key())
    nonce = nacl.utils.random(_NONCE)
    return base64.b64encode(nonce + box.encrypt(plaintext.encode(), nonce).ciphertext).decode()


def _looks_encrypted(value: str) -> bool:
    if len(value) < 44:
        return False
    try:
        raw = base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError):
        return False
    return len(raw) >= _NONCE + 1


def decrypt(value: str) -> str:
    """Like the PHP app: values that are not ciphertext are returned unchanged."""
    if value is None or value == "":
        return ""
    if not _looks_encrypted(value):
        return value
    raw = base64.b64decode(value)
    try:
        return nacl.secret.SecretBox(_key()).decrypt(raw[_NONCE:], raw[:_NONCE]).decode()
    except Exception as e:
        raise RuntimeError("Decryption failed — data tampered or wrong APP_KEY.") from e


def hmac_hex(data: str) -> str:
    """HMAC-SHA256 keyed with APP_KEY (recovery codes), same as hash_hmac('sha256', x, APP_KEY)."""
    return hmac.new(current_app.config.get("APP_KEY", "").encode(), data.encode(), hashlib.sha256).hexdigest()


def passphrase_key(passphrase: str) -> bytes:
    """Same as sodium_crypto_generichash($pass, 'doceditor-export-v1', 32): keyed BLAKE2b-256."""
    return hashlib.blake2b(passphrase.encode(), key=b"doceditor-export-v1", digest_size=32).digest()
