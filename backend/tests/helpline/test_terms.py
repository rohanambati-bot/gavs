"""All keypad languages preserve exact replacement financial terms in their read-back."""

import pytest

from app.helpline.prompts import render
from app.helpline.terms import terms_readback


@pytest.mark.parametrize("lang,correction,date_change", [
    ("en", "Correction", "Deadline change"),
    ("hi", "सुधार", "तारीख़ में बदलाव"),
    ("kn", "ತಿದ್ದುಪಡಿ", "ಗಡುವು ಬದಲಾವಣೆ"),
    ("te", "సవరణ", "గడువు మార్పు"),
])
def test_exact_weight_money_wastage_and_dates_are_read_in_each_language(lang, correction, date_change):
    change = {"kind": "correction", "payload": {"target_seq": 10, "changes": {
        "gross_mg": 61001, "labour_paise": 2499901, "wastage_bp": 375}},
        "basis": {"issues": [{"seq": 10, "gross_mg": 62400}], "labour_paise": 2500000, "wastage_bp": 800}}
    detail = terms_readback(change, lang)
    assert correction in detail
    for exact in ("62.400", "61.001", "25,000.00", "24,999.01", "8.00%", "3.75%"):
        assert exact in detail
    spoken = render("readback_terms", {"job_no": 12, "detail": detail}, lang)
    assert detail in spoken and "1" in spoken and "3" in spoken and "2" in spoken
    due = terms_readback({"kind": "due_date", "payload": {
        "old_date": "2026-12-15", "new_date": "2026-12-18"}}, lang)
    assert date_change in due and "2026-12-15" in due and "2026-12-18" in due


def test_incomplete_or_unknown_amendments_are_not_approval_ready():
    assert terms_readback({"kind": "correction", "payload": {"target_seq": 1, "changes": {"gross_mg": 5}},
                           "basis": {}}, "en") is None
    assert terms_readback({"kind": "correction", "payload": {"changes": {"private_note": "x"}},
                           "basis": {}}, "en") is None
