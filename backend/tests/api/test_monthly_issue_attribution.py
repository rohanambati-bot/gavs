from datetime import date, datetime

import pytest

from app.domain.job import Actor
from app.services import jobs


@pytest.mark.parametrize("agreed", [False, True], ids=["initial-order", "approved-top-up"])
def test_november_top_up_stays_in_november_after_december_return(owner, app_ctx, shop_id, ramesh, agreed):
    def local_time(month: int, day: int, hour: int):
        target = datetime(2027, month, day, hour, 30, tzinfo=app_ctx.clock.tz)
        app_ctx.clock.set_offset(app_ctx.clock.offset_to_reach(target))

    # Use boundary hours where the UTC date is still in the previous month.
    local_time(11, 1, 0)
    job = jobs.issue_job(app_ctx, shop_id=shop_id, karigar_id=ramesh, item="bangle", karat=22,
                         gross_mg=10_000, wastage_bp=200, labour_paise=100, due_date=date(2027, 12, 10))
    job_id = job.job["job_id"]
    if agreed:
        jobs.karigar_confirm(app_ctx, job_id=job_id, version_seq=job.job["version_seq"], channel="test")
    local_time(11, 30, 23)
    jobs.top_up(app_ctx, shop_id=shop_id, job_id=job_id, gross_mg=2_000)
    if agreed:
        state = owner.get(f"/api/jobs/{job_id}").json()["state"]
        assert owner.get("/api/today").json()["totals"]["issued_this_month_mg"] == 10_000
        jobs.decide_term_change(app_ctx, job_id=job_id, proposal_seq=state["term_changes"][-1]["seq"],
                                 approve=True, actor=Actor.KARIGAR, karigar_id=ramesh, channel="test")
    assert owner.get("/api/today").json()["totals"]["issued_this_month_mg"] == 12_000

    local_time(12, 1, 0)
    returned = owner.post(f"/api/jobs/{job_id}/returns", json={"piece_g": "6", "final": False})
    assert returned.is_success
    assert owner.get("/api/today").json()["totals"]["issued_this_month_mg"] == 0
    local_time(11, 30, 23)
    assert owner.get("/api/today").json()["totals"]["issued_this_month_mg"] == 12_000
