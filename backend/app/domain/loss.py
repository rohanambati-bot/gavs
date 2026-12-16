"""The loss check: expected loss vs actual, in milligrams and paise.

    returned       = (piece - stones) + scrap + dust
    actual loss    = issued - returned
    agreed wastage = issued x wastage %
    excess         = actual loss - agreed wastage
    excess value   = excess x rate per gram

Weight rules (from the build plan):
 1. Gross weight and purity are stored separately; fine weight is computed, never typed.
 2. When purities differ, everything is compared in fine gold.
 3. Wastage % applies to the issued weight.
 4. Stones and other non-gold parts are subtracted from the piece.
 5. Dust counts at gross weight, marked unrefined, until a refiner's report replaces it.
 6. Several returns and top-ups are allowed; the check runs once, when the job is closed.
 7. Value uses the rate on the day of the check; it is snapshotted with the result.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from .units import div_round_half_up, fine_mg


class Verdict(StrEnum):
    GREEN = "green"  # excess is zero or below
    AMBER = "amber"  # within the owner's scale-rounding tolerance, or more came back than went out
    RED = "red"  # above tolerance: opens a question for both sides, never deducts on its own


def piece_without_stones_mg(piece_mg: int, stones_mg: int) -> int:
    return piece_mg - stones_mg


def returned_line_mg(piece_mg: int = 0, stones_mg: int = 0, scrap_mg: int = 0, dust_mg: int = 0) -> int:
    return piece_without_stones_mg(piece_mg, stones_mg) + scrap_mg + dust_mg


@dataclass(frozen=True)
class IssueLine:
    gross_mg: int
    fineness: int


@dataclass(frozen=True)
class ReturnLine:
    piece_mg: int = 0
    stones_mg: int = 0
    scrap_mg: int = 0
    dust_mg: int = 0
    fineness: int = 916
    # Set when a refiner later reports the fine gold actually recovered from the dust.
    dust_recovered_fine_mg: int | None = None


@dataclass(frozen=True)
class Rate:
    paise_per_g: int  # rate for the job's own karat
    karat: int
    date: str  # ISO date the rate applies to
    source: str  # e.g. "IBJA"
    fine_paise_per_g: int | None = None  # optional 999 rate, used when comparing in fine gold


@dataclass(frozen=True)
class LossResult:
    basis: str  # "gross" (single purity) or "fine" (mixed purities)
    job_fineness: int
    issued_mg: int
    piece_net_mg: int
    scrap_mg: int
    dust_mg: int
    returned_mg: int
    actual_loss_mg: int
    wastage_bp: int
    agreed_wastage_mg: int
    excess_mg: int
    excess_fine_mg: int
    excess_value_paise: int
    rate_paise_per_g: int
    rate_karat: int
    rate_date: str
    rate_source: str
    tolerance_mg: int
    verdict: Verdict
    dust_unrefined: bool
    flags: list[str] = field(default_factory=list)

    def to_payload(self) -> dict:
        d = asdict(self)
        d["verdict"] = self.verdict.value
        return d


class LossInputError(ValueError):
    pass


def _round_mg(value: Decimal) -> int:
    return int(value.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def compute_loss(
    *,
    issues: list[IssueLine],
    returns: list[ReturnLine],
    wastage_bp: int,
    job_fineness: int,
    rate: Rate,
    tolerance_mg: int = 20,
) -> LossResult:
    if not issues:
        raise LossInputError("a job needs at least one issue line")
    if not returns:
        raise LossInputError("log at least one return before the loss check")
    if not 0 <= wastage_bp <= 10_000:
        raise LossInputError("wastage must be between 0% and 100%")
    if tolerance_mg < 0:
        raise LossInputError("tolerance cannot be negative")
    for r in returns:
        if r.dust_recovered_fine_mg is not None and not 0 <= r.dust_recovered_fine_mg <= r.dust_mg:
            raise LossInputError("fine gold recovered must be between zero and the weight of the dust")
        if r.stones_mg > r.piece_mg:
            raise LossInputError("stones cannot weigh more than the piece they are set in")
        for v in (r.piece_mg, r.stones_mg, r.scrap_mg, r.dust_mg):
            if v < 0:
                raise LossInputError("weights cannot be negative")

    purities = {i.fineness for i in issues} | {r.fineness for r in returns}
    refined = [r for r in returns if r.dust_recovered_fine_mg is not None]
    mixed = len(purities) > 1 or bool(refined)
    flags: list[str] = []

    if not mixed:
        basis = "gross"
        issued = sum(i.gross_mg for i in issues)
        piece_net = sum(piece_without_stones_mg(r.piece_mg, r.stones_mg) for r in returns)
        scrap = sum(r.scrap_mg for r in returns)
        dust = sum(r.dust_mg for r in returns)
    else:
        # Rule 2: compare in fine gold. Round each total once, so the shown sums add up exactly.
        basis = "fine"
        issued = _round_mg(sum((fine_mg(i.gross_mg, i.fineness) for i in issues), Decimal(0)))
        piece_net = _round_mg(
            sum((fine_mg(piece_without_stones_mg(r.piece_mg, r.stones_mg), r.fineness) for r in returns), Decimal(0))
        )
        scrap = _round_mg(sum((fine_mg(r.scrap_mg, r.fineness) for r in returns), Decimal(0)))
        dust_total = Decimal(0)
        for r in returns:
            if r.dust_recovered_fine_mg is not None:
                dust_total += Decimal(r.dust_recovered_fine_mg)
            else:  # Rule 5: unrefined dust is counted at gross weight, at the line's purity
                dust_total += fine_mg(r.dust_mg, r.fineness)
        dust = _round_mg(dust_total)

    dust_unrefined = any(r.dust_mg > 0 and r.dust_recovered_fine_mg is None for r in returns)
    returned = returned_line_mg(piece_net, 0, scrap, dust)
    actual_loss = issued - returned
    agreed = div_round_half_up(issued * wastage_bp, 10_000)
    excess = actual_loss - agreed

    if basis == "gross":
        excess_fine = _round_mg(fine_mg(excess, job_fineness))
        rate_paise, rate_karat = rate.paise_per_g, rate.karat
        excess_in_rate_units = excess
    else:
        excess_fine = excess
        if rate.fine_paise_per_g is not None:
            rate_paise, rate_karat = rate.fine_paise_per_g, 24
        else:  # derive a fine rate from the karat rate
            rate_paise, rate_karat = div_round_half_up(rate.paise_per_g * 1000, job_fineness), 24
        excess_in_rate_units = excess

    value = div_round_half_up(max(excess_in_rate_units, 0) * rate_paise, 1000)

    if actual_loss < 0:
        flags.append("returned_more_than_issued")
    if dust_unrefined:
        flags.append("dust_unrefined")

    if actual_loss < 0:
        verdict = Verdict.AMBER  # impossible in physics; most likely a scale entry is wrong
    elif excess <= 0:
        verdict = Verdict.GREEN
    elif excess <= tolerance_mg:
        verdict = Verdict.AMBER
    else:
        verdict = Verdict.RED

    return LossResult(
        basis=basis,
        job_fineness=job_fineness,
        issued_mg=issued,
        piece_net_mg=piece_net,
        scrap_mg=scrap,
        dust_mg=dust,
        returned_mg=returned,
        actual_loss_mg=actual_loss,
        wastage_bp=wastage_bp,
        agreed_wastage_mg=agreed,
        excess_mg=excess,
        excess_fine_mg=excess_fine,
        excess_value_paise=value,
        rate_paise_per_g=rate_paise,
        rate_karat=rate_karat,
        rate_date=rate.date,
        rate_source=rate.source,
        tolerance_mg=tolerance_mg,
        verdict=verdict,
        dust_unrefined=dust_unrefined,
        flags=flags,
    )
