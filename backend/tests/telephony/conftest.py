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
    app_ctx.telephony = VobizProvider()
    return app_ctx


__all__ = ["TOKEN", "fx", "json"]
