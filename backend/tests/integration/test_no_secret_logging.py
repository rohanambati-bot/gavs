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
                if SECRETISH.search(stmt.replace("PIN_PEPPER", "")):  # the variable name, never its value
                    offenders.append(f"{path.name}:{i + 1}: {line.strip()[:100]}")
    assert not offenders, offenders
