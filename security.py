"""Cryptographic helpers, dotenv loader, and signed HttpOnly session cookies."""

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from pathlib import Path


def load_dotenv(env_path: Path) -> None:
    """Load KEY=VALUE pairs from .env without overriding existing env vars."""
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


def get_session_secret() -> bytes:
    secret = os.environ.get("SESSION_SECRET", "").strip()
    if not secret:
        # Generate an ephemeral secret if .env has none, keeping server functional
        secret = secrets.token_hex(32)
        os.environ["SESSION_SECRET"] = secret
    return secret.encode("utf-8")


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=32)
    return f"{salt.hex()}${derived.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt_hex, hash_hex = stored_hash.split("$", 1)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
        derived = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=32)
        return hmac.compare_digest(derived, expected)
    except Exception:
        return False


def generate_6_digit_otp() -> str:
    return f"{secrets.randbelow(900000) + 100000:06d}"


def hash_otp(otp: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.sha256(salt + otp.encode("utf-8")).hexdigest()
    return f"{salt.hex()}${digest}"


def verify_otp_hash(otp: str, stored_hash: str) -> bool:
    try:
        salt_hex, expected_hex = stored_hash.split("$", 1)
        salt = bytes.fromhex(salt_hex)
        actual_hex = hashlib.sha256(salt + otp.encode("utf-8")).hexdigest()
        return hmac.compare_digest(actual_hex, expected_hex)
    except Exception:
        return False


def sign_cookie_value(payload: dict) -> str:
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(get_session_secret(), b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def verify_cookie_value(token: str) -> dict | None:
    if not token or "." not in token:
        return None
    try:
        b64, sig = token.rsplit(".", 1)
        expected_sig = hmac.new(get_session_secret(), b64.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected_sig):
            return None
        padding = "=" * (-len(b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(b64 + padding).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


def normalize_e164_phone(raw_phone: str, country_mode: str = "IN") -> str | None:
    cleaned = re.sub(r"[\s\-()]", "", str(raw_phone or "").strip())
    if re.fullmatch(r"\+91[6-9]\d{9}", cleaned):
        return cleaned
    if re.fullmatch(r"\+94\d{9}", cleaned):
        return cleaned
    if re.fullmatch(r"\+[1-9]\d{7,14}", cleaned):
        return cleaned

    digits = re.sub(r"\D", "", cleaned)
    if country_mode == "LK":
        if re.fullmatch(r"0\d{9}", digits):
            return "+94" + digits[1:]
        if re.fullmatch(r"94\d{9}", digits):
            return "+" + digits
        if re.fullmatch(r"\d{9}", digits):
            return "+94" + digits
    else:
        if re.fullmatch(r"[6-9]\d{9}", digits):
            return "+91" + digits
        if re.fullmatch(r"91[6-9]\d{9}", digits):
            return "+" + digits
        if re.fullmatch(r"0[6-9]\d{9}", digits):
            return "+91" + digits[1:]
    return None
