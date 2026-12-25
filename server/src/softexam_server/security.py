"""Standard HS256 JWT tokens and WeChat jscode2session auth helpers."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any

import httpx

from softexam_server.config import ServerSettings


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    padding = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode((segment + padding).encode("ascii"))


def create_access_token(
    *,
    user_id: str,
    openid: str,
    secret: str,
    expire_hours: int = 720,
) -> tuple[str, int]:
    """Create a standard RFC 7519 HS256 JWT token and return `(token, expires_in_seconds)`."""
    now = int(time.time())
    expires_in = max(60, expire_hours * 3600)
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": user_id,
        "oid": openid,
        "iat": now,
        "exp": now + expires_in,
    }
    header_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    sig = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    token = f"{header_b64}.{payload_b64}.{_b64url_encode(sig)}"
    return token, expires_in


def verify_access_token(token: str, *, secret: str) -> dict[str, Any]:
    """Verify an HS256 JWT token and return its payload claims."""
    parts = token.split(".")
    if len(parts) != 3:
        raise ValueError("Invalid JWT structure")
    header_b64, payload_b64, sig_b64 = parts
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    expected_sig = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    try:
        actual_sig = _b64url_decode(sig_b64)
    except Exception as exc:
        raise ValueError("Malformed JWT signature") from exc

    if not hmac.compare_digest(expected_sig, actual_sig):
        raise ValueError("Invalid JWT signature")

    try:
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception as exc:
        raise ValueError("Malformed JWT payload") from exc

    if not isinstance(payload, dict) or "sub" not in payload:
        raise ValueError("JWT missing subject claim")

    exp = payload.get("exp")
    if isinstance(exp, (int, float)) and time.time() > exp:
        raise ValueError("JWT expired")

    return payload


def derive_user_id(openid: str) -> str:
    """Stable internal user ID derived deterministically from WeChat OpenID."""
    digest = hashlib.sha256(f"softexam-user:{openid}".encode("utf-8")).hexdigest()[:24]
    return f"u_{digest}"


def exchange_wx_code(code: str, settings: ServerSettings) -> str:
    """Exchange wx.login code for an OpenID (supports dev_code mode when WX keys are unset)."""
    cleaned = code.strip()
    if not cleaned:
        raise ValueError("Empty wx.login code")

    # Local dev / CI mode
    if cleaned.startswith("dev_") or (not settings.wx_appid or not settings.wx_secret):
        if not settings.allow_dev_login:
            raise PermissionError("Dev login mode is disabled and WX credentials are missing")
        if cleaned.startswith("dev_openid_"):
            return cleaned
        if cleaned.startswith("dev_"):
            suffix = cleaned.removeprefix("dev_")
            return f"dev_openid_{suffix}"
        digest = hashlib.sha256(cleaned.encode("utf-8")).hexdigest()[:16]
        return f"dev_openid_{digest}"

    # Production WeChat jscode2session API
    url = "https://api.weixin.qq.com/sns/jscode2session"
    params = {
        "appid": settings.wx_appid,
        "secret": settings.wx_secret,
        "js_code": cleaned,
        "grant_type": "authorization_code",
    }
    resp = httpx.get(url, params=params, timeout=10.0)
    resp.raise_for_status()
    data = resp.json()
    openid = data.get("openid")
    if not openid:
        errmsg = data.get("errmsg", "unknown error")
        errcode = data.get("errcode", -1)
        raise RuntimeError(f"WeChat jscode2session failed ({errcode}): {errmsg}")
    return str(openid)
