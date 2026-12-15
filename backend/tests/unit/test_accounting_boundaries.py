"""Business rules exercised against synthetic event histories."""

import pytest

from app.agent.brain import BadOutput, validate
from app.domain.job import TransitionError, gold_held_mg, owed_paise, rebuild
from app.domain.loss import LossInputError, ReturnLine
from tests.unit.test_job_state import Log, settled_log
from tests.unit.test_loss import slide6


def test_partial_returns_exclude_stones_from_gold_handed_back():
    log = Log()
    log.issue()
    log.confirm()
    log.add("return_logged", {"piece_mg": 32_000, "stones_mg": 2_000, "scrap_mg": 500, "dust_mg": 100})
    log.add("return_logged", {"piece_mg": 10_100, "stones_mg": 100})
    assert gold_held_mg(log.state) == 62_400 - 30_600 - 10_000


@pytest.mark.parametrize("fine_mg", [-1, 539])
def test_assay_must_be_within_dust_weight(fine_mg):
    with pytest.raises(LossInputError):
        slide6(returns=[ReturnLine(dust_mg=538, dust_recovered_fine_mg=fine_mg)])


@pytest.mark.parametrize(("option", "adjust", "gold", "code"), [
    ("adjust_pay", -1_994_707, 0, "bad_adjustment"),
    ("adjust_pay", False, 0, "bad_adjustment"),
    ("absorb", 0, 1, "bad_gold_back"),
    ("gold_back", 0, 0, "bad_gold_back"),
    ("gold_back", 0, 1_621, "bad_gold_back"),
    ("gold_back", 0, True, "bad_gold_back"),
])
def test_reducer_checks_settlement_against_loss(option, adjust, gold, code):
    log = Log()
    log.issue()
    log.confirm()
    log.return_and_check()
    with pytest.raises(TransitionError) as error:
        log.add("settlement_proposed", {"option": option, "adjust_paise": adjust, "gold_back_mg": gold,
                                        "loss_seq": log.state["loss_seq"]})
    assert error.value.code == code
    assert log.state == rebuild(log.events)


def test_boolean_payment_does_not_count_as_one_paisa():
    log = settled_log()
    with pytest.raises(TransitionError) as error:
        log.add("payment_recorded", {"amount_paise": True, "date": "2026-12-03", "method": "cash"})
    assert error.value.code == "bad_amount"
    assert owed_paise(log.state) == 505_294


@pytest.mark.parametrize("amount", ["620", "6,200", "62,000.00"])
def test_agent_cannot_inflate_integer_by_appending_zeroes(amount):
    with pytest.raises(BadOutput):
        validate({"say": f"The amount is {amount} rupees."}, lang="en", corpus="Amount 62 rupees.")


def test_agent_can_drop_fractional_zeroes_only():
    assert validate({"say": "The amount is 620.0 rupees."}, lang="en", corpus="Amount 620.00 rupees.")
