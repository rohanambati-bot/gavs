"""Links the karigar opens without an app or a login.

Parchi and portal tokens are derived with HMAC from the server secret, so they can be re-sent
in any later message without being stored; only their SHA-256 is kept for lookup. Rotating the
secret revokes every such link at once.
"""

from __future__ import annotations

import base64
import hashlib
import hmac

from app.config import Settings
from app.core.security import token_hash


def _derive(settings: Settings, purpose: str, ident: str) -> str:
    mac = hmac.new(settings.secret_key.encode(), f"{purpose}:{ident}".encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(mac[:24]).rstrip(b"=").decode()


def parchi_token(settings: Settings, job_id: str) -> str:
    return _derive(settings, "parchi", job_id)


def portal_token(settings: Settings, karigar_id: str) -> str:
    return _derive(settings, "portal", karigar_id)


def parchi_url(settings: Settings, job_id: str) -> str:
    return f"{settings.public_web_url.rstrip('/')}/p/{parchi_token(settings, job_id)}"


def portal_url(settings: Settings, karigar_id: str) -> str:
    return f"{settings.public_web_url.rstrip('/')}/k/{portal_token(settings, karigar_id)}"


def record_url(settings: Settings, token: str) -> str:
    return f"{settings.public_web_url.rstrip('/')}/r/{token}"


def refiner_token(settings: Settings, request_id: str) -> str:
    return _derive(settings, "refiner", request_id)


def refiner_url(settings: Settings, token: str) -> str:
    return f"{settings.public_web_url.rstrip('/')}/f/{token}"


__all__ = ["parchi_token", "parchi_url", "portal_token", "portal_url", "record_url", "refiner_token", "refiner_url",
           "token_hash"]
