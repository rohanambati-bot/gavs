"""Request bodies. Weights and money arrive as strings ("62.4", "12313") and are turned into exact
integers (milligrams, paise) here, so no float ever reaches the record."""

from __future__ import annotations

import re
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domain.units import UnitError, grams_to_mg, percent_to_bp, rupees_to_paise

Lang = Literal["hi", "en", "te", "kn"]
Karat = Literal[24, 23, 22, 21, 20, 18, 14, 10]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def _mg(v: str | int | None, *, allow_zero: bool = True) -> int | None:
    if v is None or v == "":
        return 0 if allow_zero else None
    if isinstance(v, float):
        raise ValueError("send weights as text, e.g. \"62.400\"")
    try:
        return grams_to_mg(v)
    except UnitError as exc:
        raise ValueError(str(exc)) from exc


class PortalLinksIn(Strict):
    portals: list[Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{32}$")]] = Field(default_factory=list, max_length=20)


class LoginIn(Strict):
    shop_id: str = Field(min_length=1, max_length=40)
    username: str | None = Field(default=None, max_length=40, pattern=r"^[a-zA-Z0-9_.-]+$")
    passcode: str = Field(min_length=1, max_length=64)


class KarigarIn(Strict):
    name: str = Field(min_length=1, max_length=80)
    name_local: str | None = Field(default=None, max_length=80)
    phone: str = Field(min_length=8, max_length=20)
    language: Lang = "en"
    calls_consent: bool = False
    data_consent: bool = True


class AskIn(Strict):
    question: str = Field(min_length=2, max_length=200)
    lang: Lang = "en"


class UpiIn(Strict):
    upi_id: str | None = Field(default=None, max_length=80)


class ConsentIn(Strict):
    calls_consent: bool


class OccasionIn(Strict):
    kind: str = Field(default="wedding", min_length=1, max_length=40)
    date: date


class JobIn(Strict):
    karigar_id: str = Field(min_length=1, max_length=40)
    item: str = Field(min_length=1, max_length=40)
    karat: Karat
    weight_g: str = Field(min_length=1, max_length=12)
    wastage_pct: str = Field(min_length=1, max_length=6)
    labour_rupees: str = Field(default="0", max_length=12)
    due_date: date
    occasion: OccasionIn | None = None
    photo_ids: list[str] = Field(default_factory=list, max_length=4)
    source: Literal["form", "voice"] = "form"

    @field_validator("weight_g")
    @classmethod
    def _w(cls, v):
        _mg(v)
        return v

    @field_validator("wastage_pct")
    @classmethod
    def _p(cls, v):
        try:
            percent_to_bp(v)
        except UnitError as exc:
            raise ValueError(str(exc)) from exc
        return v

    @field_validator("labour_rupees")
    @classmethod
    def _l(cls, v):
        try:
            rupees_to_paise(v or "0")
        except UnitError as exc:
            raise ValueError(str(exc)) from exc
        return v or "0"

    @property
    def gross_mg(self) -> int:
        return grams_to_mg(self.weight_g)

    @property
    def wastage_bp(self) -> int:
        return percent_to_bp(self.wastage_pct)

    @property
    def labour_paise(self) -> int:
        return rupees_to_paise(self.labour_rupees)


class TopUpIn(Strict):
    weight_g: str = Field(min_length=1, max_length=12)
    karat: Karat | None = None
    photo_ids: list[str] = Field(default_factory=list, max_length=4)

    @field_validator("weight_g")
    @classmethod
    def _w(cls, v):
        _mg(v)
        return v


class CorrectionIn(Strict):
    target_seq: int = Field(ge=1)
    reason: str = Field(min_length=3, max_length=300)
    weight_g: str | None = None  # issue line gross weight
    karat: Karat | None = None
    wastage_pct: str | None = None
    labour_rupees: str | None = None
    piece_g: str | None = None
    stones_g: str | None = None
    scrap_g: str | None = None
    dust_g: str | None = None
    dust_recovered_fine_g: str | None = None

    def changes(self) -> dict:
        out: dict = {}
        try:
            if self.weight_g:
                out["gross_mg"] = grams_to_mg(self.weight_g)
            if self.karat:
                out["karat"] = self.karat
            if self.wastage_pct:
                out["wastage_bp"] = percent_to_bp(self.wastage_pct)
            if self.labour_rupees:
                out["labour_paise"] = rupees_to_paise(self.labour_rupees)
            for name, key in (("piece_g", "piece_mg"), ("stones_g", "stones_mg"), ("scrap_g", "scrap_mg"),
                              ("dust_g", "dust_mg"), ("dust_recovered_fine_g", "dust_recovered_fine_mg")):
                val = getattr(self, name)
                if val not in (None, ""):
                    out[key] = grams_to_mg(val)
        except UnitError as exc:
            raise ValueError(str(exc)) from exc
        return out


class ReturnIn(Strict):
    piece_g: str = "0"
    stones_g: str = "0"
    scrap_g: str = "0"
    dust_g: str = "0"
    karat: Karat | None = None
    final: bool = True
    photo_ids: dict[str, str] = Field(default_factory=dict, max_length=4)
    huid: str | None = Field(default=None, max_length=6)  # BIS hallmark unique ID, laser-marked on the piece

    @field_validator("huid")
    @classmethod
    def _huid(cls, v):
        if v in (None, ""):
            return None
        v = v.upper()
        if not re.fullmatch(r"[A-Z0-9]{6}", v):
            raise ValueError("a HUID is 6 letters or digits")
        return v

    @field_validator("piece_g", "stones_g", "scrap_g", "dust_g")
    @classmethod
    def _w(cls, v):
        _mg(v)
        return v or "0"

    def mg(self, name: str) -> int:
        return grams_to_mg(getattr(self, name) or "0")


class SettlementIn(Strict):
    option: Literal["absorb", "gold_back", "adjust_pay"]
    adjust_rupees: str | None = None
    gold_back_g: str | None = None


class PaymentIn(Strict):
    amount_rupees: str = Field(min_length=1, max_length=12)
    date: date
    method: Literal["cash", "upi", "bank", "other"]
    reference: str | None = Field(default=None, max_length=60)

    @field_validator("amount_rupees")
    @classmethod
    def _a(cls, v):
        try:
            if rupees_to_paise(v) <= 0:
                raise ValueError("amount must be more than zero")
        except UnitError as exc:
            raise ValueError(str(exc)) from exc
        return v


class DueDecisionIn(Strict):
    proposal_id: str = Field(min_length=1, max_length=40)
    approve: bool


class DueDateIn(Strict):
    due_date: date


class RateIn(Strict):
    date: date
    karat: Karat
    rupees_per_g: str = Field(min_length=1, max_length=12)
    source: str = Field(min_length=1, max_length=80)


class ShopSettingsIn(Strict):
    loss_tolerance_g: str | None = None
    language: Lang | None = None
    gstin: str | None = Field(default=None, max_length=15)  # "" clears it


class ParseIn(Strict):
    text: str = Field(min_length=1, max_length=500)


class SpeakIn(Strict):
    text: str = Field(min_length=1, max_length=600)
    language: Lang = "en"


class DisputeIn(Strict):
    version_seq: int | None = None
    text: str = Field(default="", max_length=500)
    audio_id: str | None = Field(default=None, max_length=40)


class MoreDaysIn(Strict):
    days: int = Field(ge=1, le=30)
    reason: str = Field(default="", max_length=300)


class ConfirmIn(Strict):
    version_seq: int | None = None


class SettleDecisionIn(Strict):
    approve: bool
    pin: str | None = Field(default=None, min_length=4, max_length=4, pattern=r"^[0-9]{4}$")
    proposal_seq: int | None = None
    text: str = Field(default="", max_length=500)
    audio_id: str | None = Field(default=None, max_length=40)


class PaymentConfirmIn(Strict):
    payment_seq: int = Field(gt=0)


class PaymentMatchIn(Strict):
    statement_reference: str = Field(min_length=1, max_length=60)


class PaymentDisputeIn(Strict):
    payment_seq: int
    text: str = Field(default="not received", max_length=500)


class SayIn(Strict):
    text: str = Field(min_length=1, max_length=500)


class SimSendIn(Strict):
    text: str | None = Field(default=None, max_length=1000)
    button_id: str | None = Field(default=None, max_length=80)
    button_title: str | None = Field(default=None, max_length=40)


class JumpIn(Strict):
    job_id: str | None = None
    days_before_due: int = Field(default=1, ge=0, le=30)
    hour: int = Field(default=10, ge=0, le=23)


class CallIn(Strict):
    purpose: Literal["due_tomorrow", "overdue", "unconfirmed", "manual"] = "manual"


class InboundCallIn(Strict):
    pass


class TamperIn(Strict):
    seq: int | None = None
    piece_g: str = "54.310"


class TermChangeDecisionIn(Strict):
    proposal_seq: int = Field(ge=1)
    approve: bool
    reason: str = Field(default="", max_length=300)
