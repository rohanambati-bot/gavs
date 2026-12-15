"""Shops, karigars and gold rates: the data that lives outside the event chain.

Personal details (name, phone) live only in `karigars`, so erasing them never breaks the chain.
"""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import Connection, and_, delete, insert, select, update

from app.config import Settings
from app.core.clock import Clock
from app.core.security import hash_passcode, new_id
from app.db import gold_rates, jobs, karigars, pin_setup_codes, share_links, shops
from app.domain.loss import Rate
from app.domain.units import FINENESS_KARAT, KARAT_FINENESS
from app.services.links import portal_token, token_hash


class DirectoryError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


_DIGITS = re.compile(r"\D")


def normalise_phone(raw: str) -> str:
    """'98765 43210', '+91 98765-43210', '09876543210' -> '+919876543210'."""
    raw = (raw or "").strip()
    digits = _DIGITS.sub("", raw)
    if raw.startswith("+"):
        if not 8 <= len(digits) <= 15:
            raise DirectoryError("bad_phone", "enter a full phone number with country code")
        number = "+" + digits
    else:
        if len(digits) == 11 and digits.startswith("0"):
            digits = digits[1:]
        if len(digits) == 12 and digits.startswith("91"):
            digits = digits[2:]
        if len(digits) != 10:
            raise DirectoryError("bad_phone", "enter a 10-digit mobile number")
        number = "+91" + digits
    if number.startswith("+91") and (len(number) != 13 or number[3] not in "6789"):
        raise DirectoryError("bad_phone", "an Indian mobile number has 10 digits and starts with 6-9")
    return number


def create_shop(conn: Connection, clock: Clock, *, shop_id: str | None = None, name: str, passcode: str,
                owner_name: str | None = None, owner_phone: str | None = None, language: str = "en",
                name_local: str | None = None, loss_tolerance_mg: int = 20) -> str:
    sid = shop_id or new_id("shop")
    conn.execute(insert(shops).values(
        id=sid, name=name, name_local=name_local, owner_name=owner_name,
        owner_phone=normalise_phone(owner_phone) if owner_phone else None, language=language,
        passcode_hash=hash_passcode(passcode), loss_tolerance_mg=loss_tolerance_mg, created_at=clock.now_iso(),
    ))
    return sid


def get_shop(conn: Connection, shop_id: str) -> dict[str, Any]:
    row = conn.execute(select(shops).where(shops.c.id == shop_id)).mappings().first()
    if row is None:
        raise DirectoryError("no_shop", "shop not found")
    return dict(row)


def update_shop_settings(conn: Connection, shop_id: str, *, loss_tolerance_mg: int | None = None,
                         language: str | None = None, gstin: str | None = None, clear_gstin: bool = False) -> None:
    values: dict[str, Any] = {}
    if gstin is not None or clear_gstin:
        values["gstin"] = gstin
    if loss_tolerance_mg is not None:
        if not 0 <= loss_tolerance_mg <= 1000:
            raise DirectoryError("bad_tolerance", "tolerance must be between 0 and 1.000 g")
        values["loss_tolerance_mg"] = loss_tolerance_mg
    if language is not None:
        values["language"] = language
    if values:
        conn.execute(update(shops).where(shops.c.id == shop_id).values(**values))


def set_karigar_language(ctx, karigar_id: str, lang: str) -> None:
    from app.core.realtime import karigar_topic, shop_topic
    from app.db import app_settings, write_begin
    from app.i18n import SUPPORTED

    if lang not in SUPPORTED:
        raise ValueError("unsupported language")
    with write_begin(ctx.engine) as conn:
        worker = get_karigar(conn, karigar_id)
        key = f"lang_chosen:{karigar_id}"
        conn.execute(update(karigars).where(karigars.c.id == karigar_id).values(language=lang))
        if conn.execute(update(app_settings).where(app_settings.c.key == key).values(value=True)).rowcount == 0:
            conn.execute(insert(app_settings).values(key=key, value=True))
    event = {"kind": "language", "karigar_id": karigar_id, "language": lang}
    ctx.hub.publish(karigar_topic(karigar_id), event)
    ctx.hub.publish(shop_topic(worker["shop_id"]), event)


def create_karigar(conn: Connection, clock: Clock, settings: Settings, *, shop_id: str, name: str, phone: str,
                   language: str = "en", name_local: str | None = None, calls_consent: bool = False,
                   data_consent: bool = True, karigar_id: str | None = None) -> dict[str, Any]:
    if not data_consent:
        raise DirectoryError("consent_needed", "the karigar must agree to his number being stored")
    name = (name or "").strip()
    if not 1 <= len(name) <= 80:
        raise DirectoryError("bad_name", "enter the karigar's name")
    number = normalise_phone(phone)
    exists = conn.execute(select(karigars.c.id).where(and_(karigars.c.shop_id == shop_id,
                                                           karigars.c.phone == number))).first()
    if exists:
        raise DirectoryError("duplicate_phone", "a karigar with this phone number already exists")
    kid = karigar_id or new_id("kar")
    now = clock.now_iso()
    conn.execute(insert(karigars).values(
        id=kid, shop_id=shop_id, name=name, name_local=(name_local or "").strip() or None, phone=number,
        language=language, calls_consent_at=now if calls_consent else None, data_consent_at=now,
        portal_token_hash=token_hash(portal_token(settings, kid)), created_at=now,
    ))
    return get_karigar(conn, kid, shop_id=shop_id)


def get_karigar(conn: Connection, karigar_id: str, *, shop_id: str | None = None) -> dict[str, Any]:
    q = select(karigars).where(karigars.c.id == karigar_id)
    if shop_id is not None:
        q = q.where(karigars.c.shop_id == shop_id)
    row = conn.execute(q).mappings().first()
    if row is None:
        raise DirectoryError("no_karigar", "karigar not found")
    return dict(row)


def list_karigars(conn: Connection, shop_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(select(karigars).where(karigars.c.shop_id == shop_id).order_by(karigars.c.created_at))
    return [dict(r) for r in rows.mappings()]


def find_by_phone(conn: Connection, phone: str, *, karigar_id: str | None = None,
                  job_id: str | None = None) -> tuple[str, dict[str, Any]] | None:
    """Who is writing or calling: ('karigar', row) or ('owner', shop row) or None.

    One number can be a karigar at several shops. Then the row is chosen by what the message is about: the karigar
    row the caller already knows (a page opened from his own link), the shop of the job a button refers to, or
    else the shop that wrote to him last."""
    from app.db import jobs as jobs_table
    from app.db import messages

    try:
        number = normalise_phone(phone)
    except DirectoryError:
        return None
    rows = [dict(r) for r in conn.execute(select(karigars).where(and_(karigars.c.phone == number,
                                                                     karigars.c.erased_at.is_(None)))
                                          .order_by(karigars.c.created_at.desc())).mappings()]
    if rows:
        if len(rows) == 1:
            return "karigar", rows[0]
        if karigar_id and any(r["id"] == karigar_id for r in rows):
            return "karigar", next(r for r in rows if r["id"] == karigar_id)
        if job_id:
            owner_id = conn.execute(select(jobs_table.c.karigar_id).where(jobs_table.c.id == job_id)).scalar()
            if owner_id and any(r["id"] == owner_id for r in rows):
                return "karigar", next(r for r in rows if r["id"] == owner_id)
        last = conn.execute(select(messages.c.karigar_id).where(and_(
            messages.c.karigar_id.in_([r["id"] for r in rows]), messages.c.direction == "out"))
            .order_by(messages.c.created_at.desc()).limit(1)).scalar()
        return "karigar", next((r for r in rows if r["id"] == last), rows[0])
    s = conn.execute(select(shops).where(shops.c.owner_phone == number)).mappings().first()
    if s:
        return "owner", dict(s)
    return None


def find_by_portal_token(conn: Connection, token: str) -> dict[str, Any] | None:
    row = conn.execute(select(karigars).where(and_(karigars.c.portal_token_hash == token_hash(token),
                                                   karigars.c.erased_at.is_(None)))).mappings().first()
    return dict(row) if row else None


def set_call_consent(conn: Connection, clock: Clock, karigar_id: str, consent: bool) -> None:
    conn.execute(update(karigars).where(karigars.c.id == karigar_id)
                 .values(calls_consent_at=clock.now_iso() if consent else None))


def touch_inbound(conn: Connection, clock: Clock, karigar_id: str) -> None:
    conn.execute(update(karigars).where(karigars.c.id == karigar_id).values(last_inbound_at=clock.now_iso()))


def erase_karigar(conn: Connection, clock: Clock, karigar_id: str, *, shop_id: str) -> None:
    """DPDP erasure: remove name and number. The chain holds only ids, so it still verifies and
    the shop keeps an anonymous business record."""
    get_karigar(conn, karigar_id, shop_id=shop_id)
    now = clock.now_iso()
    conn.execute(update(karigars).where(karigars.c.id == karigar_id).values(
        name=None, name_local=None, phone=None, calls_consent_at=None, portal_token_hash=None, erased_at=now,
        pin_hash=None, pin_salt=None, pin_set_at=None, failed_pin_attempts=0, locked_until=None, upi_id=None))
    conn.execute(delete(pin_setup_codes).where(pin_setup_codes.c.karigar_id == karigar_id))
    conn.execute(update(share_links).where(and_(share_links.c.karigar_id == karigar_id,
                                                share_links.c.revoked_at.is_(None))).values(revoked_at=now))


UPI_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{1,63}@[A-Za-z][A-Za-z0-9]{1,31}$")


def set_upi_id(conn: Connection, karigar_id: str, upi_id: str | None, *, shop_id: str) -> str | None:
    """His UPI ID (name@bank) for paying his labour from the owner's own UPI app; empty clears it."""
    get_karigar(conn, karigar_id, shop_id=shop_id)
    value = (upi_id or "").strip()
    if value and not UPI_ID.match(value):
        raise DirectoryError("bad_upi", "that does not look like a UPI ID (name@bank)")
    conn.execute(update(karigars).where(karigars.c.id == karigar_id).values(upi_id=value or None))
    return value or None


def linked_karigars(conn: Connection, karigar: dict[str, Any], *,
                    allowed_ids: set[str] | None = None) -> list[dict[str, Any]]:
    """The same karigar at other shops: the same phone number, not erased, and he has confirmed at least one parchi
    from that shop (so the number is really his there, not a typo by an owner). Only he sees these together;
    each shop still sees only its own jobs."""
    from app.db import jobs as jobs_table

    if karigar["shop_id"].startswith("shop_jury_") or not karigar.get("phone") or karigar.get("erased_at"):
        return []
    if allowed_ids is not None and not allowed_ids:
        return []
    query = select(karigars).where(karigars.c.phone == karigar["phone"], karigars.c.id != karigar["id"],
                                  ~karigars.c.shop_id.startswith("shop_jury_", autoescape=True),
                                  karigars.c.erased_at.is_(None))
    if allowed_ids is not None:
        query = query.where(karigars.c.id.in_(allowed_ids))
    source_states = conn.execute(select(jobs_table.c.state).where(jobs_table.c.karigar_id == karigar["id"])).scalars()
    if not any(s.get("confirmations") for s in source_states):
        return []
    rows = conn.execute(query).mappings().all()
    out = []
    for r in rows:
        states = [s for (s,) in conn.execute(select(jobs_table.c.state).where(jobs_table.c.karigar_id == r["id"]))]
        if any(s.get("confirmations") for s in states):
            out.append(dict(r))
    return out


def display_name(k: dict[str, Any] | None, lang: str | None = None) -> str:
    if not k or k.get("erased_at"):
        return "Karigar (erased)"
    if lang == "hi" and k.get("name_local"):
        return k["name_local"].split()[0]
    return (k.get("name") or "Karigar").split()[0]


# ----------------------------------------------------------------- gold rates


def set_rate(conn: Connection, clock: Clock, *, shop_id: str, day: str, karat: int, paise_per_g: int,
             source: str) -> None:
    if karat not in KARAT_FINENESS:
        raise DirectoryError("bad_karat", "unsupported karat")
    if not 100_000 <= paise_per_g <= 10_000_000:  # Rs 1,000 to Rs 1,00,000 per gram
        raise DirectoryError("bad_rate", "that rate per gram looks wrong")
    source = (source or "").strip()
    if not source:
        raise DirectoryError("bad_source", "say where the rate is from (e.g. IBJA)")
    existing = conn.execute(select(gold_rates.c.id).where(and_(
        gold_rates.c.shop_id == shop_id, gold_rates.c.date == day, gold_rates.c.karat == karat))).first()
    values = {"paise_per_g": paise_per_g, "source": source[:80], "created_at": clock.now_iso()}
    if existing:
        conn.execute(update(gold_rates).where(gold_rates.c.id == existing.id).values(**values))
    else:
        conn.execute(insert(gold_rates).values(shop_id=shop_id, date=day, karat=karat, **values))


def latest_rates(conn: Connection, shop_id: str, on_or_before: str) -> list[dict[str, Any]]:
    rows = conn.execute(select(gold_rates).where(and_(gold_rates.c.shop_id == shop_id,
                                                      gold_rates.c.date <= on_or_before))
                        .order_by(gold_rates.c.date.desc(), gold_rates.c.karat.desc())).mappings().all()
    seen: dict[int, dict[str, Any]] = {}
    for r in rows:
        seen.setdefault(r["karat"], dict(r))
    return list(seen.values())


def rate_for(conn: Connection, shop_id: str, *, karat: int, day: str) -> Rate:
    """The rate used for a loss check: the latest entered on or before that day, plus the 24K
    rate (for fine-gold comparisons) when one was entered."""
    rates = {r["karat"]: r for r in latest_rates(conn, shop_id, day)}
    if karat not in rates:
        raise DirectoryError("no_rate", f"enter the {karat}K gold rate first")
    main = rates[karat]
    fine = rates.get(24)
    return Rate(paise_per_g=main["paise_per_g"], karat=karat, date=main["date"], source=main["source"],
                fine_paise_per_g=fine["paise_per_g"] if fine else None)


def karigar_jobs(conn: Connection, karigar_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(select(jobs).where(jobs.c.karigar_id == karigar_id).order_by(jobs.c.job_no.desc()))
    return [dict(r) for r in rows.mappings()]


__all__ = ["FINENESS_KARAT"]
