from decimal import Decimal

import pytest

from app.domain.units import (
    UnitError,
    div_round_half_up,
    fine_mg,
    format_mg,
    format_paise,
    grams_to_mg,
    karat_to_fineness,
    normalise_receipt_code,
    percent_to_bp,
    receipt_code,
    rupees_to_paise,
)


@pytest.mark.parametrize(
    ("text", "mg"),
    [("62.4", 62400), ("62.400", 62400), ("0.538", 538), ("52.31", 52310), ("1", 1000), (62, 62000),
     ("६२.४", 62400), ("1,000.5", 1_000_500), (" 2.94 ", 2940)],
)
def test_grams_to_mg_is_exact(text, mg):
    assert grams_to_mg(text) == mg


@pytest.mark.parametrize("bad", ["62.4001", "-1", "abc", "", "NaN", "inf"])
def test_grams_to_mg_rejects_impossible_weights(bad):
    with pytest.raises(UnitError):
        grams_to_mg(bad)


def test_floats_are_refused_at_the_boundary():
    with pytest.raises(UnitError):
        grams_to_mg(62.4)  # type: ignore[arg-type]


def test_money_and_percent():
    assert rupees_to_paise("12313") == 1_231_300
    assert rupees_to_paise("13441.80") == 1_344_180
    assert percent_to_bp("8") == 800
    assert percent_to_bp("7.25") == 725
    with pytest.raises(UnitError):
        rupees_to_paise("1.005")


def test_formatting_matches_the_scale_and_indian_grouping():
    assert format_mg(62400) == "62.400 g"
    assert format_mg(538) == "0.538 g"
    assert format_mg(-1620) == "-1.620 g"
    assert format_mg(1620, signed=True) == "+1.620 g"
    assert format_paise(1_994_706) == "₹19,947"
    assert format_paise(6_156_500) == "₹61,565"
    assert format_paise(610_000_000) == "₹61,00,000"
    assert format_paise(1_994_706, exact=True) == "₹19,947.06"
    assert format_paise(50) == "₹1"  # half rounds up
    assert format_paise(-1_994_706) == "-₹19,947"


def test_rounding_and_fine_gold():
    assert div_round_half_up(5, 2) == 3
    assert div_round_half_up(-5, 2) == -3
    assert fine_mg(1620, 916) == Decimal("1483.92")
    assert karat_to_fineness(22) == 916
    with pytest.raises(UnitError):
        karat_to_fineness(19)


def test_receipt_codes():
    h = "7f3a91c2" + "0" * 56
    assert receipt_code(h) == "7F3A-91C2"
    assert normalise_receipt_code("7f3a-91c2") == "7F3A91C2"
    assert normalise_receipt_code(" 7F3A 91C2 ") == "7F3A91C2"
    assert normalise_receipt_code("7F3A-91C") is None
    assert normalise_receipt_code("ZZZZ-ZZZZ") is None
    assert normalise_receipt_code("'; drop table events;--") is None
