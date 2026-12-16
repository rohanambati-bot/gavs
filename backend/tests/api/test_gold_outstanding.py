from datetime import timedelta

from app.agent.tools import ToolBox
from app.services.gst import challan_no, itc04_rows
from app.services.links import parchi_token


def test_stones_do_not_count_as_gold_and_partials_are_counted_once(owner, anon, app_ctx, shop_id, ramesh):
    today = app_ctx.clock.today()
    created = owner.post("/api/jobs", json={
        "karigar_id": ramesh, "item": "bangle", "karat": 22, "weight_g": "10",
        "wastage_pct": "2", "labour_rupees": "100", "due_date": (today + timedelta(days=3)).isoformat(),
    })
    assert created.status_code == 201
    job = created.json()
    path = "/api/jobs/" + job["id"]

    first = owner.post(path + "/returns", json={"piece_g": "6", "stones_g": "1", "final": False}).json()
    assert first["outstanding_gold_mg"] == first["gold_held_mg"] == 5_000
    assert first["returned_gold_mg"] == 5_000
    today_view = owner.get("/api/today").json()
    assert next(row for row in today_view["recent"] if row["id"] == job["id"])["gold_held_mg"] == 5_000
    tools = ToolBox(app_ctx, ramesh, "test", job["id"])
    assert next(row for row in tools.list_open_jobs()["open_jobs"] if row["job_no"] == job["job_no"])["gold_held"] == "5.000 g"

    second = owner.post(path + "/returns", json={
        "piece_g": "1", "stones_g": "0.1", "scrap_g": "0.3", "dust_g": "0.1", "final": True,
    }).json()
    assert second["returned_gold_mg"] == 6_300
    assert second["outstanding_gold_mg"] == 3_700
    loss = second["state"]["loss"]
    assert (loss["returned_mg"], loss["actual_loss_mg"], loss["agreed_wastage_mg"], loss["excess_mg"]) == (
        6_300, 3_700, 200, 3_500,
    )
    parchi = anon.get("/api/p/" + parchi_token(app_ctx.settings, job["id"]))
    assert parchi.status_code == 200
    assert [row["returned_gold_mg"] for row in parchi.json()["returns"]] == [5_000, 1_300]
    challan = challan_no(job["job_no"], today)
    report = itc04_rows(app_ctx, shop_id, today, today)
    assert {r["quantity_g"] for r in report if r["original_challan_no"] == challan} >= {
        "5.000", "1.300",
    }
