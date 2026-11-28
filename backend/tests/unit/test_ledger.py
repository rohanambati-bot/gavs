"""The tamper-evident chain: every kind of change is caught at the exact entry."""

import copy

import pytest

from app.domain.ledger import (
    CanonicalError,
    canonical_json,
    compute_hash,
    event_body,
    genesis_hash,
    verify_chain,
)

SHOP = "shop_demo"


def build_chain(n=20):
    rows, prev = [], genesis_hash(SHOP)
    for seq in range(1, n + 1):
        row = {
            "seq": seq, "shop_id": SHOP, "job_id": "job_1", "karigar_id": "kar_1",
            "type": "return_logged" if seq == 14 else "note_logged",
            "payload": {"piece_mg": 52_310, "text": f"entry {seq} — हार"},
            "actor": "owner", "channel": "app", "created_at": f"2026-12-02T10:{seq:02d}:00.000000Z",
        }
        row["prev_hash"] = prev
        row["hash"] = compute_hash(prev, event_body(row))
        prev = row["hash"]
        rows.append(row)
    return rows


def test_canonical_json_is_stable_and_unicode():
    a = canonical_json({"b": 1, "a": {"y": "हार", "x": [1, 2]}})
    b = canonical_json({"a": {"x": [1, 2], "y": "हार"}, "b": 1})
    assert a == b == '{"a":{"x":[1,2],"y":"हार"},"b":1}'


@pytest.mark.parametrize("bad", [{"w": 62.4}, {"w": [1.0]}, {1: "x"}, {"w": object()}, {"w": float("nan")}])
def test_canonical_json_refuses_floats_and_odd_types(bad):
    with pytest.raises(CanonicalError):
        canonical_json(bad)


def test_clean_chain_verifies():
    rows = build_chain()
    res = verify_chain(SHOP, rows)
    assert res.ok and res.checked == 20 and res.head_seq == 20 and res.head_hash == rows[-1]["hash"]


def test_empty_chain_verifies():
    res = verify_chain(SHOP, [])
    assert res.ok and res.checked == 0 and res.head_hash == genesis_hash(SHOP)


def test_edited_weight_points_to_that_exact_entry():
    rows = build_chain()
    rows[13]["payload"]["piece_mg"] = 54_310  # entry 14
    res = verify_chain(SHOP, rows)
    assert not res.ok
    assert res.first_break.seq == 14 and res.first_break.reason == "content_changed"
    assert res.checked == 13


def test_changed_actor_or_time_is_caught_too():
    for field, value in (("actor", "karigar"), ("created_at", "2026-12-01T00:00:00.000000Z"), ("type", "x")):
        rows = build_chain()
        rows[4][field] = value
        res = verify_chain(SHOP, rows)
        assert res.first_break.seq == 5 and res.first_break.reason == "content_changed", field


def test_deleted_entry_leaves_a_gap():
    rows = build_chain()
    del rows[6]
    res = verify_chain(SHOP, rows)
    assert res.first_break.seq == 7 and res.first_break.reason == "missing_entry"


def test_deleted_tail_is_caught_by_a_witnessed_fingerprint():
    rows = build_chain()
    anchors = {20: rows[19]["hash"]}
    res = verify_chain(SHOP, rows[:18], anchors=anchors)
    assert not res.ok and res.first_break.reason == "missing_entry" and res.first_break.seq == 20


def test_reordered_entries_break_the_link():
    rows = build_chain()
    rows[3]["seq"], rows[4]["seq"] = 5, 4
    rows[3], rows[4] = rows[4], rows[3]
    res = verify_chain(SHOP, rows)
    assert not res.ok and res.first_break.seq == 4 and res.first_break.reason == "broken_link"


def test_full_rewrite_passes_alone_but_fails_against_the_karigars_receipt_codes():
    original = build_chain()
    codes = {r["seq"]: r["hash"][:8] for r in original}  # what reached his WhatsApp

    rewritten = copy.deepcopy(original)
    rewritten[13]["payload"]["piece_mg"] = 54_310
    prev = rewritten[12]["hash"]
    for row in rewritten[13:]:  # a determined insider recomputes every hash after the edit
        row["prev_hash"] = prev
        row["hash"] = compute_hash(prev, event_body(row))
        prev = row["hash"]

    assert verify_chain(SHOP, rewritten).ok  # the chain alone cannot see a full rewrite
    res = verify_chain(SHOP, rewritten, anchors=codes)
    assert not res.ok and res.first_break.seq == 14 and res.first_break.reason == "rewritten"


def test_chains_are_per_shop():
    rows = build_chain(3)
    assert not verify_chain("another_shop", rows).ok
