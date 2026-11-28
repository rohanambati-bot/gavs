"""Job state machine: legal paths, illegal shortcuts, and who may do what."""

import pytest

from app.domain.job import (
    Event,
    Status,
    TransitionError,
    apply_event,
    gold_held_mg,
    owed_paise,
    pending_due_proposal,
    rebuild,
)

ISSUE = {"job_no": 14, "item": "haar", "karat": 22, "fineness": 916, "gross_mg": 62_400, "wastage_bp": 800,
         "labour_paise": 2_500_000, "due_date": "2026-12-05"}


class Log:
    def __init__(self):
        self.events: list[Event] = []
        self.state = None

    def add(self, type_, payload=None, actor="owner", channel="app"):
        ev = Event(seq=len(self.events) + 1, type=type_, payload=payload or {}, actor=actor, channel=channel,
                   created_at=f"2026-12-01T10:{len(self.events):02d}:00.000000Z", job_id="job_1",
                   karigar_id="kar_1")
        self.state = apply_event(self.state, ev)
        self.events.append(ev)
        return ev

    def issue(self):
        return self.add("job_issued", ISSUE)

    def confirm(self):
        return self.add("karigar_confirmed", {"version_seq": self.state["version_seq"]}, actor="karigar",
                        channel="whatsapp")

    def return_and_check(self, excess=True):
        self.add("return_logged", {"piece_mg": 52_310 if excess else 57_408, "scrap_mg": 2_940 if excess else 0,
                                   "dust_mg": 538 if excess else 0, "fineness": 916})
        self.add("job_closed")
        self.add("loss_checked", {"result": {"excess_mg": 1_620 if excess else 0,
                                             "excess_value_paise": 1_994_706 if excess else 0}}, actor="system")


def settled_log(adjust=-1_994_706, option="adjust_pay"):
    log = Log()
    log.issue()
    log.confirm()
    log.return_and_check()
    prop = log.add("settlement_proposed", {"option": option, "adjust_paise": adjust, "loss_seq": log.state["loss_seq"]})
    log.add("settlement_approved", {"side": "owner", "proposal_seq": prop.seq})
    log.add("settlement_approved", {"side": "karigar", "proposal_seq": prop.seq}, actor="karigar")
    return log


def test_happy_path_issue_to_paid():
    log = settled_log()
    assert log.state["status"] == Status.SETTLED
    assert owed_paise(log.state) == 2_500_000 - 1_994_706
    log.add("payment_recorded", {"amount_paise": 300_000, "date": "2026-12-03", "method": "upi"})
    assert log.state["status"] == Status.SETTLED
    log.add("payment_recorded", {"amount_paise": 205_294, "date": "2026-12-04", "method": "cash"})
    assert log.state["status"] == Status.PAID
    assert owed_paise(log.state) == 0


def test_rebuild_from_events_equals_incremental_state():
    log = settled_log()
    log.add("payment_recorded", {"amount_paise": 505_294, "date": "2026-12-03", "method": "upi"})
    assert rebuild(log.events) == log.state


def test_first_confirm_wins():
    log = Log()
    log.issue()
    log.confirm()
    with pytest.raises(TransitionError) as e:
        log.confirm()
    assert e.value.code == "already_confirmed"


def test_dispute_then_correction_then_confirm():
    log = Log()
    log.issue()
    log.add("karigar_disputed", {"version_seq": 1, "text": "62.0 gram hi mila"}, actor="karigar")
    assert log.state["status"] == Status.DISPUTED
    with pytest.raises(TransitionError):  # he cannot confirm a disputed version
        log.confirm()
    with pytest.raises(TransitionError):  # and no return until it is resolved
        log.add("return_logged", {"piece_mg": 1})
    log.add("correction", {"target_seq": 1, "changes": {"gross_mg": 62_000}, "reason": "weighed again"})
    assert log.state["status"] == Status.ISSUED
    assert log.state["issues"][0]["gross_mg"] == 62_000
    assert log.state["disputes"][0]["resolved_by_seq"] == 3
    with pytest.raises(TransitionError) as e:  # confirming the old version is refused
        log.add("karigar_confirmed", {"version_seq": 1}, actor="karigar")
    assert e.value.code == "stale_version"
    log.confirm()
    assert log.state["status"] == Status.CONFIRMED
    # Both versions stay in the timeline: the dispute is never overwritten.
    assert [e.type for e in log.events] == ["job_issued", "karigar_disputed", "correction", "karigar_confirmed"]


def test_top_up_needs_a_new_confirmation():
    log = Log()
    log.issue()
    log.confirm()
    log.add("top_up_issued", {"gross_mg": 2_000, "fineness": 916})
    assert log.state["status"] == Status.ISSUED
    assert gold_held_mg(log.state) == 64_400
    log.confirm()
    assert log.state["confirmed_seq"] == 3


def test_settlement_needs_both_approvals():
    log = Log()
    log.issue()
    log.confirm()
    log.return_and_check()
    prop = log.add("settlement_proposed", {"option": "absorb", "loss_seq": log.state["loss_seq"]})
    log.add("settlement_approved", {"side": "owner", "proposal_seq": prop.seq})
    assert log.state["status"] == Status.LOSS_CHECKED
    assert owed_paise(log.state) is None  # no money state changes with one approval
    with pytest.raises(TransitionError):
        log.add("payment_recorded", {"amount_paise": 100, "date": "2026-12-03", "method": "cash"})
    with pytest.raises(TransitionError) as e:
        log.add("settlement_approved", {"side": "owner", "proposal_seq": prop.seq})
    assert e.value.code == "already_approved"


def test_one_side_cannot_approve_for_the_other():
    log = Log()
    log.issue()
    log.confirm()
    log.return_and_check()
    prop = log.add("settlement_proposed", {"option": "absorb", "loss_seq": log.state["loss_seq"]})
    with pytest.raises(TransitionError) as e:
        log.add("settlement_approved", {"side": "karigar", "proposal_seq": prop.seq}, actor="owner")
    assert e.value.code == "not_allowed"


def test_karigar_dispute_blocks_settlement_until_a_new_proposal():
    log = Log()
    log.issue()
    log.confirm()
    log.return_and_check()
    prop = log.add("settlement_proposed", {"option": "adjust_pay", "adjust_paise": -1_994_706,
                                           "loss_seq": log.state["loss_seq"]})
    log.add("settlement_disputed", {"proposal_seq": prop.seq, "text": "dust abhi refine nahi hui"}, actor="karigar")
    with pytest.raises(TransitionError):
        log.add("settlement_approved", {"side": "karigar", "proposal_seq": prop.seq}, actor="karigar")
    prop2 = log.add("settlement_proposed", {"option": "absorb", "loss_seq": log.state["loss_seq"]})
    with pytest.raises(TransitionError) as e:  # approving the replaced proposal is refused
        log.add("settlement_approved", {"side": "owner", "proposal_seq": prop.seq})
    assert e.value.code == "stale_proposal"
    log.add("settlement_approved", {"side": "owner", "proposal_seq": prop2.seq})
    log.add("settlement_approved", {"side": "karigar", "proposal_seq": prop2.seq}, actor="karigar")
    assert log.state["status"] == Status.PAID or log.state["status"] == Status.SETTLED
    assert len(log.state["settlement_history"]) == 1


def test_adjustment_is_capped_at_labour():
    log = Log()
    log.issue()
    log.confirm()
    log.return_and_check()
    with pytest.raises(TransitionError) as e:
        log.add("settlement_proposed", {"option": "adjust_pay", "adjust_paise": -2_500_001,
                                        "loss_seq": log.state["loss_seq"]})
    assert e.value.code == "bad_adjustment"
    with pytest.raises(TransitionError):
        log.add("settlement_proposed", {"option": "absorb", "adjust_paise": -5, "loss_seq": log.state["loss_seq"]})
    with pytest.raises(TransitionError):  # never an increase disguised as an adjustment
        log.add("settlement_proposed", {"option": "adjust_pay", "adjust_paise": 5, "loss_seq": log.state["loss_seq"]})


def test_overpayment_is_refused():
    log = settled_log()
    with pytest.raises(TransitionError) as e:
        log.add("payment_recorded", {"amount_paise": 505_295, "date": "2026-12-03", "method": "upi"})
    assert e.value.code == "overpayment"
    with pytest.raises(TransitionError):
        log.add("payment_recorded", {"amount_paise": 0, "date": "2026-12-03", "method": "upi"})


def test_return_correction_reopens_the_loss_check_and_voids_settlement():
    log = Log()
    log.issue()
    log.confirm()
    log.return_and_check()
    ret_seq = log.state["returns"][0]["seq"]
    log.add("settlement_proposed", {"option": "absorb", "loss_seq": log.state["loss_seq"]})
    log.add("correction", {"target_seq": ret_seq, "changes": {"dust_recovered_fine_mg": 400}, "reason": "refiner"})
    assert log.state["status"] == Status.RETURNED
    assert log.state["loss"] is None and log.state["settlement"] is None
    assert log.state["settlement_history"][0]["voided_by"] == log.events[-1].seq


def test_settled_job_cannot_be_corrected():
    log = settled_log()
    with pytest.raises(TransitionError) as e:
        log.add("correction", {"target_seq": 1, "changes": {"gross_mg": 1}})
    assert e.value.code == "already_settled"


def test_agent_can_only_propose():
    log = Log()
    log.issue()
    log.confirm()
    for type_, payload in (
        ("settlement_approved", {"side": "agent"}),
        ("payment_recorded", {"amount_paise": 1, "date": "2026-12-03", "method": "upi"}),
        ("correction", {"target_seq": 1, "changes": {"gross_mg": 1}}),
        ("due_date_changed", {"new_date": "2026-12-09"}),
        ("return_logged", {"piece_mg": 1}),
    ):
        with pytest.raises(TransitionError) as e:
            log.add(type_, payload, actor="agent")
        assert e.value.code == "not_allowed", type_
    log.add("due_date_proposed", {"proposal_id": "p1", "new_date": "2026-12-07", "reason": "do din aur"}, actor="agent")
    assert pending_due_proposal(log.state)["new_date"] == "2026-12-07"
    assert log.state["due_date"] == "2026-12-05"  # nothing changes until the owner approves
    log.add("due_date_changed", {"proposal_id": "p1", "new_date": "2026-12-07"})
    assert log.state["due_date"] == "2026-12-07" and pending_due_proposal(log.state) is None


def test_only_one_pending_date_change():
    log = Log()
    log.issue()
    log.add("due_date_proposed", {"proposal_id": "p1", "new_date": "2026-12-07"}, actor="agent")
    with pytest.raises(TransitionError):
        log.add("due_date_proposed", {"proposal_id": "p2", "new_date": "2026-12-08"}, actor="agent")
    log.add("due_date_rejected", {"proposal_id": "p1"})
    assert log.state["due_proposals"][0]["status"] == "rejected"


@pytest.mark.parametrize(
    ("type_", "payload"),
    [
        ("job_closed", {}),
        ("loss_checked", {"result": {}}),
        ("settlement_proposed", {"option": "absorb", "loss_seq": None}),
    ],
)
def test_no_shortcuts(type_, payload):
    log = Log()
    log.issue()
    log.confirm()
    with pytest.raises(TransitionError):
        log.add(type_, payload, actor="system" if type_ == "loss_checked" else "owner")


def test_nothing_before_issue_and_no_double_issue():
    log = Log()
    with pytest.raises(TransitionError):
        log.add("karigar_confirmed", {"version_seq": 1}, actor="karigar")
    log.issue()
    with pytest.raises(TransitionError):
        log.issue()


def test_unknown_event_and_actor():
    log = Log()
    with pytest.raises(TransitionError):
        log.add("delete_everything")
    with pytest.raises(TransitionError):
        log.add("job_issued", ISSUE, actor="admin")


def test_gold_held_tracks_partial_returns():
    log = Log()
    log.issue()
    log.confirm()
    log.add("return_logged", {"piece_mg": 30_000, "fineness": 916})
    assert gold_held_mg(log.state) == 32_400
    log.add("return_logged", {"piece_mg": 22_310, "scrap_mg": 2_940, "dust_mg": 538, "fineness": 916})
    assert [r["return_no"] for r in log.state["returns"]] == [1, 2]
    log.add("job_closed")
    assert gold_held_mg(log.state) == 0
