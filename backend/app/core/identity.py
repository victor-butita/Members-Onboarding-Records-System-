import hashlib
import hmac
import re
import time

from app.core.config import settings

VERIFY_WINDOW_SECONDS = 15 * 60
VERIFY_LIMIT_PER_MEMBER = 8
VERIFY_LIMIT_PER_IP = 12
SEARCH_WINDOW_SECONDS = 60
SEARCH_LIMIT_PER_IP = 20
TOKEN_TTL_SECONDS = 20 * 60

GENERIC_VERIFY_FAILURE = (
    "The National ID could not be confirmed for this gazetted member. "
    "Check the number on your identity card, or report to the Registration Desk."
)


def normalize_national_id(value) -> str:
    cleaned = re.sub(r"[^0-9A-Za-z]", "", str(value or "")).upper()
    if len(cleaned) < 6 or len(cleaned) > 12:
        return ""
    return cleaned


def ids_match(stored, submitted) -> bool:
    left = normalize_national_id(stored)
    right = normalize_national_id(submitted)
    if not left or not right:
        return False
    return hmac.compare_digest(
        hashlib.sha256(left.encode()).digest(),
        hashlib.sha256(right.encode()).digest(),
    )


def _id_digest(national_id: str) -> str:
    return hashlib.sha256(normalize_national_id(national_id).encode()).hexdigest()[:16]


def issue_verification_token(member_id: int, national_id: str) -> str:
    expires = int(time.time()) + TOKEN_TTL_SECONDS
    message = f"{member_id}.{expires}.{_id_digest(national_id)}"
    signature = hmac.new(
        settings.SECRET_KEY.encode(),
        message.encode(),
        hashlib.sha256,
    ).hexdigest()
    return f"{message}.{signature}"


def read_verification_token(token: str, member_id: int, national_id: str):
    """Return True only when the token was issued for this member and this gazetted ID."""
    parts = (token or "").split(".")
    if len(parts) != 4:
        return False
    raw_member, raw_exp, digest, signature = parts
    if not raw_member.isdigit() or not raw_exp.isdigit():
        return False
    if int(raw_member) != member_id:
        return False
    if int(raw_exp) < int(time.time()):
        return False
    if not hmac.compare_digest(digest, _id_digest(national_id)):
        return False
    message = f"{raw_member}.{raw_exp}.{digest}"
    expected = hmac.new(
        settings.SECRET_KEY.encode(),
        message.encode(),
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(signature, expected)
