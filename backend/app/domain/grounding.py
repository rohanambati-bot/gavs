"""The one rule every AI sentence must pass: each number in it must already be in the facts.

Models are good at words and bad at copying numbers. A wrong gram or rupee figure in a note or on
a call is worse than no note at all, so any reply with a number we did not give it is thrown away
and the caller uses its template or script instead.
"""

from __future__ import annotations

import re

_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _normalise_number(number: str) -> str:
    value = number.replace(",", "")
    return value.rstrip("0").rstrip(".") if "." in value else value


def grounded(reply: str, corpus: str, *, small_ints: int = 31) -> bool:
    """True when every number in `reply` appears in `corpus` (ignoring commas and trailing zeros).

    Whole numbers up to `small_ints` pass: they are day numbers in a date read back, or counts.
    """
    have = {_normalise_number(n) for n in _NUM.findall(corpus)}
    for n in _NUM.findall(reply):
        v = n.replace(",", "")
        if _normalise_number(n) in have:
            continue
        if v.isdigit() and int(v) <= small_ints:
            continue
        return False
    return True
