"""PLAN test 27, source half: no log line in the helpline, PIN or telephony code can format a digit,
PIN, code, token, salt, hash or URL (the runtime half is in test_helpline_flow.py)."""

from __future__ import annotations

import re
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "app"
FILES = [*(APP / "helpline").glob("*.py"), APP / "services" / "pin.py", *(APP / "telephony").glob("*.py"),
         APP / "api" / "channels.py"]
LOG_CALL = re.compile(r"\blog(?:ger)?\.(?:debug|info|warning|error|exception|critical)\(|\bprint\(")
SECRETISH = re.compile(r"digit|\bpin\b|code|token|passcode|salt|hash|url|\bk=|pepper|secret", re.I)


def test_no_log_line_can_carry_a_secret():
    offenders = []
    for path in FILES:
        lines = path.read_text().splitlines()
        for i, line in enumerate(lines):
            if LOG_CALL.search(line):
                stmt = " ".join(lines[i:i + 3]).split(")")[0] if not line.rstrip().endswith(")") else line
                if SECRETISH.search(re.sub(r"PIN_PEPPER|token_ok|signature_valid|_header|request\.url\.path", "", stmt)):  # names and booleans
                    offenders.append(f"{path.name}:{i + 1}: {line.strip()[:100]}")
    assert not offenders, offenders


def test_access_log_hides_link_tokens_webhook_secrets_and_stream_refs(caplog):
    import logging

    from app import main  # installs the filter on the uvicorn access logger

    assert main._RedactAccessLog
    log = logging.getLogger("uvicorn.access")
    log.propagate = True
    with caplog.at_level(logging.INFO, logger="uvicorn.access"):
        log.info('%s - "%s %s HTTP/%s" %d', "1.2.3.4:5", "POST",
                 "/api/calls/call_1/say?call_id=call_1&token=SECRETTOKEN123", "1.1", 200)
        log.info('%s - "%s %s HTTP/%s" %d', "1.2.3.4:5", "POST", "/api/telephony/plivo/answer/call_1?sig=SIGSECRET",
                 "1.1", 200)
        log.info('%s - "%s %s HTTP/%s" %d', "1.2.3.4:5", "GET", "/api/telephony/plivo/stream/call_9?sig=STREAMSECRET",
                 "1.1", 101)
        for route in ("p", "k", "r", "f", "sim/whatsapp", "stream/k"):
            log.info("GET %s", f"/api/{route}/PRIVATE_LINK_VALUE/details")
    socket_log = logging.getLogger("uvicorn.error")
    with caplog.at_level(logging.INFO, logger=socket_log.name):
        socket_log.info('%s - "WebSocket %s" [accepted]', "1.2.3.4:5",
                        "/api/telephony/browser/call/call_1?token=SOCKETSECRET")
    text = "\n".join(r.getMessage() for r in caplog.records)
    assert "PRIVATE_LINK_VALUE" not in text and "SOCKETSECRET" not in text
    assert "SECRETTOKEN123" not in text and "SIGSECRET" not in text and "STREAMSECRET" not in text
    assert "call_id=call_1" in text and "token=***" in text and "sig=***" in text
    assert any("WebSocket" in r.getMessage() and "token=***" in r.getMessage() for r in caplog.records)
