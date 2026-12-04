"""Telephony providers behind one interface (see base.py)."""

from __future__ import annotations


def make_telephony(settings):
    """The provider named by TELEPHONY_PROVIDER, or None for the browser phone (the demo's phone line)."""
    if settings.telephony_provider == "plivo":
        from app.telephony.plivo import PlivoProvider

        return PlivoProvider()
    return None
