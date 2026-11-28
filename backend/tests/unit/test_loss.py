"""The loss engine, checked against the slide 6 job and the seven weight rules."""

import pytest

from app.domain.loss import IssueLine, LossInputError, Rate, ReturnLine, Verdict, compute_loss
from app.domain.units import format_mg, format_paise

RATE_22K = Rate(paise_per_g=1_231_300, karat=22, date="2026-11-17", source="IBJA", fine_paise_per_g=1_344_180)


def slide6(**overrides):
    kw = dict(
        issues=[IssueLine(62_400, 916)],
        returns=[ReturnLine(piece_mg=52_310, scrap_mg=2_940, dust_mg=538, fineness=916)],
        wastage_bp=800,
        job_fineness=916,
        rate=RATE_22K,
        tolerance_mg=20,
    )
    kw.update(overrides)
    return compute_loss(**kw)


def test_slide6_numbers_are_exact():
    r = slide6()
    assert r.basis == "gross"
    assert r.issued_mg == 62_400
    assert r.agreed_wastage_mg == 4_992
    assert r.returned_mg == 55_788
    assert r.actual_loss_mg == 6_612
    assert r.excess_mg == 1_620
    assert format_mg(r.excess_mg) == "1.620 g"
    assert r.excess_value_paise == 1_994_706
    assert format_paise(r.excess_value_paise) == "₹19,947"
    assert r.verdict is Verdict.RED
    assert r.rate_source == "IBJA" and r.rate_date == "2026-11-17"


def test_slide6_fine_gold_view_agrees():
    # "In fine gold it is 1.484 g (x 0.916), and at the 999 rate of Rs 13,441.80/g it comes to Rs 19,947."
    r = slide6()
    assert r.excess_fine_mg == 1_484
    fine_value = 1.48392 * 13_441.80  # grams x rupees per gram, only for the cross-check
    assert round(fine_value) == 19_947


def test_within_agreed_wastage_is_green_and_costs_nothing():
    r = slide6(returns=[ReturnLine(piece_mg=54_000, scrap_mg=2_940, dust_mg=538)])
    assert r.excess_mg < 0
    assert r.verdict is Verdict.GREEN
    assert r.excess_value_paise == 0


def test_exactly_agreed_wastage_is_green():
    r = slide6(returns=[ReturnLine(piece_mg=62_400 - 4_992)])
    assert r.excess_mg == 0 and r.verdict is Verdict.GREEN


def test_small_excess_within_tolerance_is_amber():
    r = slide6(returns=[ReturnLine(piece_mg=62_400 - 4_992 - 15)])
    assert r.excess_mg == 15
    assert r.verdict is Verdict.AMBER


def test_tolerance_boundary():
    at = slide6(returns=[ReturnLine(piece_mg=62_400 - 4_992 - 20)])
    over = slide6(returns=[ReturnLine(piece_mg=62_400 - 4_992 - 21)])
    assert at.verdict is Verdict.AMBER
    assert over.verdict is Verdict.RED


def test_stones_are_subtracted_from_the_piece():
    with_stones = slide6(returns=[ReturnLine(piece_mg=54_310, stones_mg=2_000, scrap_mg=2_940, dust_mg=538)])
    assert with_stones.piece_net_mg == 52_310
    assert with_stones.excess_mg == 1_620


def test_partial_returns_and_top_ups_are_summed_once():
    r = slide6(
        issues=[IssueLine(60_000, 916), IssueLine(2_400, 916)],
        returns=[ReturnLine(piece_mg=30_000, scrap_mg=1_000), ReturnLine(piece_mg=22_310, scrap_mg=1_940, dust_mg=538)],
    )
    assert r.issued_mg == 62_400
    assert r.returned_mg == 55_788
    assert r.excess_mg == 1_620


def test_mixed_purity_compares_in_fine_gold():
    # A 24K bar issued, a 22K piece back.
    r = compute_loss(
        issues=[IssueLine(10_000, 999)],
        returns=[ReturnLine(piece_mg=10_000, fineness=916)],
        wastage_bp=500,
        job_fineness=916,
        rate=RATE_22K,
    )
    assert r.basis == "fine"
    assert r.issued_mg == 9_990  # fine
    assert r.returned_mg == 9_160  # fine
    assert r.actual_loss_mg == 830
    assert r.agreed_wastage_mg == 500  # 5% of 9.990 g rounds to 0.4995 -> 0.500 g
    assert r.excess_mg == 330
    assert r.rate_karat == 24
    assert r.excess_value_paise == 443_579  # 0.330 g x Rs 13,441.80


def test_mixed_purity_derives_fine_rate_when_no_999_rate():
    rate = Rate(paise_per_g=1_231_300, karat=22, date="2026-11-17", source="IBJA")
    r = compute_loss(issues=[IssueLine(10_000, 999)], returns=[ReturnLine(piece_mg=10_000, fineness=916)],
                     wastage_bp=500, job_fineness=916, rate=rate)
    assert r.rate_paise_per_g == 1_344_214  # 12,313 / 0.916


def test_dust_is_unrefined_until_the_refiner_reports():
    r = slide6()
    assert r.dust_unrefined and "dust_unrefined" in r.flags
    refined = slide6(returns=[ReturnLine(piece_mg=52_310, scrap_mg=2_940, dust_mg=538,
                                         dust_recovered_fine_mg=300)])
    assert refined.basis == "fine"
    assert not refined.dust_unrefined
    assert refined.dust_mg == 300


def test_more_back_than_issued_is_flagged_not_rewarded():
    r = slide6(returns=[ReturnLine(piece_mg=63_000)])
    assert r.actual_loss_mg < 0
    assert r.verdict is Verdict.AMBER
    assert "returned_more_than_issued" in r.flags
    assert r.excess_value_paise == 0


def test_zero_wastage_job():
    r = slide6(wastage_bp=0, returns=[ReturnLine(piece_mg=62_400)])
    assert r.agreed_wastage_mg == 0 and r.excess_mg == 0 and r.verdict is Verdict.GREEN


@pytest.mark.parametrize(
    "kwargs",
    [
        {"issues": []},
        {"returns": []},
        {"wastage_bp": -1},
        {"wastage_bp": 10_001},
        {"tolerance_mg": -5},
        {"returns": [ReturnLine(piece_mg=100, stones_mg=200)]},
        {"returns": [ReturnLine(piece_mg=-100)]},
    ],
)
def test_bad_inputs_are_rejected(kwargs):
    with pytest.raises(LossInputError):
        slide6(**kwargs)


def test_payload_is_integers_only():
    payload = slide6().to_payload()
    for k, v in payload.items():
        assert not isinstance(v, float), k
    assert payload["verdict"] == "red"
