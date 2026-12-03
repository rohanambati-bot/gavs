"""Plivo now lives in app.telephony (provider) and app.telephony.bridge (call loop); this module
keeps the old import paths working."""

from __future__ import annotations

from app.telephony.bridge import Bridge
from app.telephony.plivo import PlivoProvider, answer_xml, check_sig, start_outbound, stream_sig

__all__ = ["PlivoBridge", "answer_xml", "check_sig", "start_outbound", "stream_sig"]


def PlivoBridge(ctx, ws, call_id: str) -> Bridge:
    return Bridge(ctx, ws, PlivoProvider(), call_id=call_id)
