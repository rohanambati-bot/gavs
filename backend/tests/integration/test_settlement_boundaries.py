"""Stale settlement replies against the isolated demo shop."""

import pytest

from app.domain.job import Actor, Status, owed_paise
from app.services import jobs
from tests.integration.test_lifecycle import issue_demo_job


def test_only_the_right_parties_can_decide_a_replacement(seeded, shop_id, ramesh):
    job_id = issue_demo_job(seeded, shop_id, ramesh).job["job_id"]
    jobs.karigar_confirm(seeded, job_id=job_id, version_seq=None, channel="parchi_link", karigar_id=ramesh)
    jobs.log_return(seeded, shop_id=shop_id, job_id=job_id, piece_mg=52_310, stones_mg=0,
                    scrap_mg=2_940, dust_mg=538, karat=None, final=True)
    with pytest.raises(jobs.CommandError) as error:
        jobs.propose_settlement(seeded, shop_id="different-shop", job_id=job_id, option="absorb")
    assert error.value.code == "no_job"
    first = jobs.propose_settlement(seeded, shop_id=shop_id, job_id=job_id, option="absorb")
    second = jobs.propose_settlement(seeded, shop_id=shop_id, job_id=job_id, option="adjust_pay")
    latest = second.job["settlement"]["seq"]
    with pytest.raises(jobs.CommandError) as error:
        jobs.karigar_settlement(seeded, job_id=job_id, approve=True, proposal_seq=latest,
                                karigar_id="different-karigar", channel="keypad")
    assert error.value.code == "not_yours"
    with pytest.raises(jobs.CommandError) as error:
        jobs.decide_term_change(seeded, job_id=job_id, actor=Actor.AGENT, proposal_seq=latest, approve=True)
    assert error.value.code == "not_allowed"
    for seq in (first.job["settlement"]["seq"], None):
        for approve in (True, False):
            stale = jobs.karigar_settlement(seeded, job_id=job_id, approve=approve, proposal_seq=seq,
                                            text="review", karigar_id=ramesh, channel="parchi_link")
            assert stale.result == "stale_proposal" and stale.event is None
            assert stale.job == second.job
    accepted = jobs.karigar_settlement(seeded, job_id=job_id, approve=True, proposal_seq=latest,
                                       karigar_id=ramesh, channel="keypad")
    assert accepted.job["status"] == Status.SETTLED and owed_paise(accepted.job) == 505_294
    duplicate = jobs.karigar_settlement(seeded, job_id=job_id, approve=True, proposal_seq=latest,
                                        karigar_id=ramesh, channel="parchi_link")
    assert duplicate.event is None and duplicate.job == accepted.job
