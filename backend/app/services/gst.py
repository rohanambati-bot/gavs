"""GST job-work papers, as drafts for the shop's CA (P2: a compliance reason to pay for the app).

- **Delivery challan (CGST Rule 55).** Gold sent to a karigar for job work travels on a challan: a serial number
  of up to 16 characters, unique in the financial year, the date, the consigner's GSTIN, the HSN code, a
  description, the quantity and the value. The digital parchi carries all of these, so it doubles as that challan
  when printed.
- **ITC-04.** Lists gold sent to job workers (table 4) and received back, with losses and wastes (table 5A). A shop
  with turnover up to ₹5 crore files it yearly, above that half-yearly; due 25 April (and 25 October for the first
  half). This export is a draft for the CA: the app does not file anything.
"""

from __future__ import annotations

import csv
import io
import re
from datetime import date
from typing import Any

from sqlalchemy import and_, select

from app.context import AppContext
from app.core.clock import parse_iso
from app.db import events, karigars, shops
from app.domain.units import format_mg, karat_to_fineness
from app.services import directory

GSTIN = re.compile(r"^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
HSN_GOLD = "7108"  # gold, unwrought or semi-manufactured
UQC = "GMS"


class GstError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


def check_gstin(value: str | None) -> str | None:
    if value in (None, ""):
        return None
    v = value.strip().upper()
    if not GSTIN.match(v):
        raise GstError("bad_gstin", "a GSTIN is 15 characters, like 29ABCDE1234F1Z5")
    return v


def fy_of(day: date) -> tuple[int, int]:
    """The Indian financial year (April to March) a date falls in, as (2026, 2027)."""
    start = day.year if day.month >= 4 else day.year - 1
    return start, start + 1


def challan_no(job_no: int, day: date, part: int = 1) -> str:
    """'JW/2627/00008', and '-2', '-3' for gold issued later on the same job: at most 16 characters."""
    a, b = fy_of(day)
    base = f"JW/{a % 100:02d}{b % 100:02d}/{job_no:05d}"
    return base if part == 1 else f"{base}-{part}"


def _local_day(ctx: AppContext, iso_utc: str) -> date:
    return parse_iso(iso_utc).astimezone(ctx.clock.tz).date()


def _value_paise(conn, shop_id: str, karat: int, gross_mg: int, day: str) -> int | None:
    try:
        rate = directory.rate_for(conn, shop_id, karat=karat, day=day)
    except directory.DirectoryError:
        return None
    return gross_mg * rate.paise_per_g // 1000


def job_challan(ctx: AppContext, conn, shop_id: str, state: dict) -> dict[str, Any]:
    """What the printed parchi shows as the delivery challan for the job's first issue."""
    shop = conn.execute(select(shops.c.gstin).where(shops.c.id == shop_id)).first()
    day = _local_day(ctx, state["issued_at"])
    first = state["issues"][0] if state.get("issues") else {"gross_mg": 0}
    value = _value_paise(conn, shop_id, state["karat"], first["gross_mg"], day.isoformat())
    return challan_view(state, day, shop.gstin if shop else None, value)


def challan_view(state: dict, day: date, gstin: str | None, value_paise: int | None) -> dict[str, Any]:
    first = state["issues"][0] if state.get("issues") else {"gross_mg": 0}
    return {"no": challan_no(state["job_no"], day), "date": day.isoformat(), "gstin": gstin,
            "hsn": HSN_GOLD, "uqc": UQC, "quantity_mg": first["gross_mg"],
            "description": f"{state['karat']}K gold ({karat_to_fineness(state['karat'])}), job work: {state['item']}",
            "value_paise": value_paise}


def period(fy_start: int, half: str) -> tuple[date, date]:
    if half == "1":
        return date(fy_start, 4, 1), date(fy_start, 9, 30)
    if half == "2":
        return date(fy_start, 10, 1), date(fy_start + 1, 3, 31)
    return date(fy_start, 4, 1), date(fy_start + 1, 3, 31)


def itc04_rows(ctx: AppContext, shop_id: str, start: date, end: date) -> list[dict[str, Any]]:
    with ctx.engine.connect() as conn:
        evs = [dict(e) for e in conn.execute(select(events).where(and_(
            events.c.shop_id == shop_id,
            events.c.type.in_(("job_issued", "top_up_issued", "return_logged", "loss_checked")))
        ).order_by(events.c.seq)).mappings()]
        names = {k.id: k.name or "Karigar" for k in conn.execute(select(karigars.c.id, karigars.c.name)
                                                                  .where(karigars.c.shop_id == shop_id))}
        first: dict[str, dict] = {}  # job -> its first issue (the original challan)
        parts: dict[str, int] = {}
        loss_row: dict[str, int] = {}  # job -> its losses row: a later check (a refiner's report) replaces it
        rows: list[dict[str, Any]] = []
        for e in evs:
            p, jid, day = e["payload"], e["job_id"], _local_day(ctx, e["created_at"])
            if e["type"] in ("job_issued", "top_up_issued"):
                parts[jid] = parts.get(jid, 0) + 1
                no = challan_no(p.get("job_no") or first.get(jid, {}).get("job_no", 0), day, parts[jid])
                if e["type"] == "job_issued":
                    first[jid] = {"no": no, "date": day, "job_no": p.get("job_no"), "karat": p.get("karat", 22),
                                  "item": p.get("item", "")}
                if start <= day <= end:
                    f = first.get(jid, {})
                    karat = p.get("karat") or f.get("karat", 22)
                    value = _value_paise(conn, shop_id, karat, p["gross_mg"], day.isoformat())
                    rows.append({"table": "4", "job_worker": names.get(e["karigar_id"], ""), "job_worker_gstin": "",
                                 "challan_no": no, "challan_date": day.isoformat(), "original_challan_no": "",
                                 "original_challan_date": "", "date_received": "",
                                 "description": f"{karat}K gold for job work ({f.get('item', '')})", "hsn": HSN_GOLD,
                                 "uqc": UQC, "quantity_g": format_mg(p["gross_mg"], unit=False),
                                 "losses_g": "", "taxable_value_rs": "" if value is None else f"{value / 100:.2f}"})
            elif e["type"] in ("return_logged", "loss_checked") and start <= day <= end and jid in first:
                f = first[jid]
                if e["type"] == "return_logged":
                    qty = p.get("piece_mg", 0) - p.get("stones_mg", 0) + p.get("scrap_mg", 0) + p.get("dust_mg", 0)
                    losses = ""
                else:
                    qty = 0
                    losses = format_mg(max((p.get("result") or {}).get("actual_loss_mg", 0), 0), unit=False)
                row = {"table": "5A", "job_worker": names.get(e["karigar_id"], ""), "job_worker_gstin": "",
                       "challan_no": "", "challan_date": "", "original_challan_no": f["no"],
                       "original_challan_date": f["date"].isoformat(), "date_received": day.isoformat(),
                       "description": f"{f['karat']}K gold, job work ({f['item']})", "hsn": HSN_GOLD,
                       "uqc": UQC, "quantity_g": format_mg(qty, unit=False) if qty else "",
                       "losses_g": losses, "taxable_value_rs": ""}
                if e["type"] == "loss_checked" and jid in loss_row:
                    rows[loss_row[jid]] = row  # the loss was checked again: only the latest counts
                else:
                    if e["type"] == "loss_checked":
                        loss_row[jid] = len(rows)
                    rows.append(row)
    return rows


COLUMNS = ["table", "job_worker", "job_worker_gstin", "challan_no", "challan_date", "original_challan_no",
           "original_challan_date", "date_received", "description", "hsn", "uqc", "quantity_g", "losses_g",
           "taxable_value_rs"]


def itc04_csv(ctx: AppContext, shop_id: str, fy_start: int, half: str) -> tuple[str, str]:
    start, end = period(fy_start, half)
    with ctx.engine.connect() as conn:
        shop = conn.execute(select(shops.c.name, shops.c.gstin).where(shops.c.id == shop_id)).first()
    out = io.StringIO()
    out.write(f"# DRAFT ITC-04 for your CA, not a filing. {shop.name if shop else shop_id}, "
              f"GSTIN {shop.gstin if shop and shop.gstin else 'not set'}, {start.isoformat()} to {end.isoformat()}. "
              "Table 4: gold sent for job work. Table 5A: gold received back, and losses and wastes.\n")
    w = csv.DictWriter(out, fieldnames=COLUMNS)
    w.writeheader()
    for r in itc04_rows(ctx, shop_id, start, end):
        w.writerow(r)
    label = {"1": "H1", "2": "H2"}.get(half, "FY")
    return out.getvalue(), f"ITC-04-draft-{fy_start}-{(fy_start + 1) % 100:02d}-{label}.csv"
