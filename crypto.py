import os
import stat
import base64
from pathlib import Path
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

KEY_FILE = Path.home() / ".code-pilot-key"
SALT_FILE = Path.home() / ".code-pilot-salt"

_OLD_KEY_FILE = Path.home() / ".claude-rotator-key"
_OLD_SALT_FILE = Path.home() / ".claude-rotator-salt"

def _migrate_legacy_files():
    if _OLD_KEY_FILE.exists() and not KEY_FILE.exists():
        _OLD_KEY_FILE.rename(KEY_FILE)
        os.chmod(KEY_FILE, stat.S_IRUSR | stat.S_IWUSR)
    if _OLD_SALT_FILE.exists() and not SALT_FILE.exists():
        _OLD_SALT_FILE.rename(SALT_FILE)
        os.chmod(SALT_FILE, stat.S_IRUSR | stat.S_IWUSR)


def _ensure_key_material():
    _migrate_legacy_files()
    if not SALT_FILE.exists():
        salt = os.urandom(16)
        SALT_FILE.write_bytes(salt)
        os.chmod(SALT_FILE, stat.S_IRUSR | stat.S_IWUSR)

    if not KEY_FILE.exists():
        secret = os.urandom(32)
        KEY_FILE.write_bytes(secret)
        os.chmod(KEY_FILE, stat.S_IRUSR | stat.S_IWUSR)


def _get_fernet():
    _ensure_key_material()
    secret = KEY_FILE.read_bytes()
    salt = SALT_FILE.read_bytes()
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=480_000,
    )
    key = base64.urlsafe_b64encode(kdf.derive(secret))
    return Fernet(key)


def encrypt_value(plaintext: str) -> str:
    if not plaintext:
        return ""
    f = _get_fernet()
    return f.encrypt(plaintext.encode()).decode()


def decrypt_value(ciphertext: str) -> str:
    if not ciphertext:
        return ""
    f = _get_fernet()
    return f.decrypt(ciphertext.encode()).decode()


def mask_key(plaintext: str) -> str:
    if not plaintext:
        return ""
    if len(plaintext) <= 8:
        return "*" * len(plaintext)
    return plaintext[:4] + "*" * (len(plaintext) - 8) + plaintext[-4:]
