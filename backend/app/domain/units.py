"""Exact units for gold and money.

Weights are whole milligrams and money is whole paise. Nothing in the record is ever a float:
62.400 g is the integer 62400, and Rs 12,313/g is the integer 1_231_300 paise per gram.
Parsing rejects anything a scale could not have shown (more than 3 decimals of a gram).
"""

from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

MG_PER_G = 1000
PAISE_PER_RUPEE = 100
BP_PER_PERCENT = 100  # basis points: 800 bp = 8%

# Purity is stored as fineness (parts per thousand of pure gold).
KARAT_FINENESS: dict[int, int] = {24: 999, 23: 958, 22: 916, 21: 875, 20: 833, 18: 750, 14: 585, 10: 417}
ALLOWED_FINENESS = frozenset({999, 995, *KARAT_FINENESS.values()})
FINENESS_KARAT: dict[int, int] = {v: k for k, v in KARAT_FINENESS.items()} | {995: 24}

_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_BENGALI_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


class UnitError(ValueError):
    """A value that cannot be a real weight, purity or amount."""


def normalise_digits(text: str) -> str:
    """Turn Devanagari and Bengali digits into ASCII so '६२.४' parses like '62.4'."""
    return text.translate(_DEVANAGARI_DIGITS).translate(_BENGALI_DIGITS)


def _decimal(value: str | int | Decimal) -> Decimal:
    if isinstance(value, float):  # floats carry binary rounding error; refuse them at the boundary
        raise UnitError("pass weights and money as strings or integers, never floats")
    try:
        d = Decimal(normalise_digits(str(value)).replace(",", "").strip())
    except InvalidOperation as exc:
        raise UnitError(f"not a number: {value!r}") from exc
    if not d.is_finite():
        raise UnitError(f"not a finite number: {value!r}")
    return d


def grams_to_mg(value: str | int | Decimal) -> int:
    """'62.4' -> 62400. Rejects negatives and sub-milligram precision."""
    d = _decimal(value)
    if d < 0:
        raise UnitError("weight cannot be negative")
    mg = d * MG_PER_G
    if mg != mg.to_integral_value():
        raise UnitError("weight has more than 3 decimals of a gram")
    return int(mg)


def rupees_to_paise(value: str | int | Decimal) -> int:
    d = _decimal(value)
    if d < 0:
        raise UnitError("amount cannot be negative")
    paise = d * PAISE_PER_RUPEE
    if paise != paise.to_integral_value():
        raise UnitError("amount has more than 2 decimals of a rupee")
    return int(paise)


def percent_to_bp(value: str | int | Decimal) -> int:
    d = _decimal(value)
    if d < 0:
        raise UnitError("percentage cannot be negative")
    bp = d * BP_PER_PERCENT
    if bp != bp.to_integral_value():
        raise UnitError("percentage has more than 2 decimals")
    return int(bp)


def karat_to_fineness(karat: int) -> int:
    try:
        return KARAT_FINENESS[karat]
    except KeyError as exc:
        raise UnitError(f"unsupported karat: {karat}") from exc


def fineness_to_karat(fineness: int) -> int:
    try:
        return FINENESS_KARAT[fineness]
    except KeyError as exc:
        raise UnitError(f"unsupported fineness: {fineness}") from exc


def div_round_half_up(numerator: int, denominator: int) -> int:
    """Integer division rounding half away from zero (how a shopkeeper rounds)."""
    if denominator == 0:
        raise ZeroDivisionError("denominator is zero")
    q = (Decimal(numerator) / Decimal(denominator)).quantize(Decimal(1), rounding=ROUND_HALF_UP)
    return int(q)


def fine_mg(gross_mg: int, fineness: int) -> Decimal:
    """Exact fine gold in mg (may be fractional; round only at the very end)."""
    return Decimal(gross_mg) * Decimal(fineness) / Decimal(1000)


def format_mg(mg: int, *, unit: bool = True, signed: bool = False) -> str:
    """62400 -> '62.400 g'. Always three decimals, as the scale shows."""
    sign = "-" if mg < 0 else ("+" if signed and mg > 0 else "")
    whole, frac = divmod(abs(mg), MG_PER_G)
    s = f"{sign}{whole}.{frac:03d}"
    return f"{s} g" if unit else s


def _indian_group(n: int) -> str:
    s = str(n)
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return ",".join(groups) + "," + tail


def format_paise(paise: int, *, exact: bool = False) -> str:
    """1994706 -> 'Rs 19,947' style with the rupee sign: '₹19,947'. exact=True keeps paise."""
    sign = "-" if paise < 0 else ""
    p = abs(paise)
    if exact:
        rupees, rem = divmod(p, PAISE_PER_RUPEE)
        return f"{sign}₹{_indian_group(rupees)}.{rem:02d}"
    rupees = div_round_half_up(p, PAISE_PER_RUPEE)
    return f"{sign}₹{_indian_group(rupees)}"


def receipt_code(hash_hex: str) -> str:
    """First 8 hex characters of an event hash, grouped like 7F3A-91C2."""
    h = hash_hex[:8].upper()
    return f"{h[:4]}-{h[4:]}"


_CODE_RE = re.compile(r"^[0-9A-F]{8}$")


def normalise_receipt_code(code: str) -> str | None:
    """Accepts '7f3a91c2', '7F3A-91C2', ' 7F3A 91C2 '. Returns 8 uppercase hex or None."""
    cleaned = re.sub(r"[\s\-]", "", code or "").upper()
    return cleaned if _CODE_RE.match(cleaned) else None
