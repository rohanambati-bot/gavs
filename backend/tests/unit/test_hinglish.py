from datetime import date

import pytest

from app.domain.hinglish import match_karigar, parse_due_date, parse_extra_days, parse_job_text

TODAY = date(2026, 11, 28)
KARIGARS = [
    {"id": "k_ramesh", "name": "Ramesh Soni", "name_local": "रमेश सोनी"},
    {"id": "k_salim", "name": "Salim Shaikh", "name_local": "सलीम शेख"},
    {"id": "k_bapi", "name": "Bapi Karmakar", "name_local": "বাপি কর্মকার"},
]


def test_the_demo_sentence():
    p = parse_job_text("Ramesh ko 62.4 gram 22 carat diya, 8% wastage, 5 tareekh tak", TODAY, KARIGARS)
    assert p.karigar_id == "k_ramesh"
    assert p.weight_g == "62.4"
    assert p.karat == 22
    assert p.wastage_pct == "8"
    assert p.due_date == "2026-12-05"  # the next 5th
    assert p.missing == []


def test_devanagari_with_devanagari_digits():
    p = parse_job_text("रमेश को ६२.४ ग्राम २२ कैरेट दिया, ८% वेस्टेज, ५ तारीख तक हार के लिए", TODAY, KARIGARS)
    assert p.karigar_id == "k_ramesh"
    assert p.weight_g == "62.4"
    assert p.karat == 22
    assert p.wastage_pct == "8"
    assert p.due_date == "2026-12-05"
    assert p.item == "haar"


def test_item_labour_and_alternate_words():
    p = parse_job_text("Salim bhai ko kangan ke liye 40 gm 18k, wastage 6.5 percent, majoori 8000, 10 din mein",
                       TODAY, KARIGARS)
    assert p.karigar_id == "k_salim"
    assert p.item == "kangan"
    assert p.weight_g == "40"
    assert p.karat == 18
    assert p.wastage_pct == "6.5"
    assert p.labour_rupees == "8000"
    assert p.due_date == "2026-12-08"


def test_missing_fields_are_listed_not_guessed():
    p = parse_job_text("Ramesh ko haar diya", TODAY, KARIGARS)
    assert set(p.missing) == {"weight", "karat", "wastage", "due_date"}
    assert p.weight_g is None


def test_unknown_karigar_is_not_force_matched():
    p = parse_job_text("Mahesh ko 10 gram 22 carat diya", TODAY, KARIGARS)
    assert p.karigar_id is None
    assert p.karigar_name == "mahesh"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("kal tak", date(2026, 11, 29)),
        ("parson tak", date(2026, 11, 30)),
        ("28 tareekh", date(2026, 11, 28)),
        ("27 tareekh", date(2026, 12, 27)),
        ("31 tareekh", date(2026, 12, 31)),
        ("5 december tak", date(2026, 12, 5)),
        ("2 jan", date(2027, 1, 2)),
        ("do din mein", date(2026, 11, 30)),
        ("agle hafte", date(2026, 12, 5)),
        ("koi date nahi", None),
    ],
)
def test_due_dates(text, expected):
    assert parse_due_date(text, TODAY) == expected


@pytest.mark.parametrize(
    ("text", "days"),
    [("do din aur lagenge", 2), ("3 din aur", 3), ("दो दिन और लगेंगे", 2), ("ek hafta", 7), ("haan ho jayega", None)],
)
def test_extra_days(text, days):
    assert parse_extra_days(text) == days


def test_fuzzy_match_tolerates_mishearing():
    assert match_karigar("Ramesh", KARIGARS)["id"] == "k_ramesh"
    assert match_karigar("Rames", KARIGARS)["id"] == "k_ramesh"
    assert match_karigar("सलीम", KARIGARS)["id"] == "k_salim"
    assert match_karigar("Xyz", KARIGARS) is None
    assert match_karigar("", KARIGARS) is None
