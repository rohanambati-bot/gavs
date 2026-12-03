"""Telephony providers behind one interface (see base.py)."""

from __future__ import annotations


def make_telephony(settings):
    """The provider named by TELEPHONY_PROVIDER, or None for the browser phone."""
    if settings.telephony_provider == "plivo":
        from app.telephony.plivo import PlivoProvider

        return PlivoProvider()
    if settings.telephony_provider == "vobiz":
        from app.telephony.vobiz import VobizProvider

        return VobizProvider()
    return None
