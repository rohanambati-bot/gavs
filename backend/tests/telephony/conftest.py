import json
from pathlib import Path

import pytest

FIX = Path(__file__).resolve().parent.parent / "fixtures" / "vobiz"
TOKEN = "t" * 40


def fx(name: str) -> str:
    return (FIX / name).read_text().strip()


@pytest.fixture
def vz_ctx(app_ctx):
    """The seeded demo context switched to Vobiz (settings are mutable; validators are tested separately)."""
    from app.telephony.vobiz import VobizProvider

    s = app_ctx.settings
    s.telephony_provider, s.vobiz_auth_id, s.vobiz_auth_token = "vobiz", "VAID", "VTOK"
    s.vobiz_number, s.vobiz_webhook_token, s.pin_pepper = "+918000000000", TOKEN, "pepper"
    s.vobiz_dial_allowlist = "+99900000014, +999 00000 021, +919820011111, +919800000001"  # test numbers only (HTTP is mocked)
    app_ctx.telephony = VobizProvider()
    return app_ctx


__all__ = ["TOKEN", "fx", "json"]


def signed_headers(ctx, path: str, *, nonce: str = "nonce-1234", version: str = "v3") -> dict:
    """What Vobiz would send for a callback to `path` (query string stripped)."""
    import base64
    import hashlib
    import hmac

    base = ctx.settings.public_api_url.rstrip("/") + path
    joiner = "." if version == "v3" else ""
    sig = base64.b64encode(hmac.new(ctx.settings.vobiz_auth_token.encode(), f"{base}{joiner}{nonce}".encode(),
                                    hashlib.sha256).digest()).decode()
    return {f"x-vobiz-signature-{version}": sig, f"x-vobiz-signature-{version}-nonce": nonce}
