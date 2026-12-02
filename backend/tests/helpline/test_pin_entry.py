"""How a PIN or setup code is typed: its length and the # key are told to the caller, every attempt starts empty,
a wrong attempt is explained with the tries left, silence is not a wrong try, and three wrong tries end the call kindly.
(Found on live call 2: a 5-digit PIN left a digit in the next attempt, nothing was said after a wrong PIN, and the
lockout just said to call again.)"""

from __future__ import annotations

import pytest

from app.helpline.machine import ENTRY_LENGTH
from app.helpline.prompts import PROMPTS
from tests.helpline.conftest import CODE, PIN, Driver

WORDS = {  # (the length of a PIN, of a setup code, the key to press to finish) in each language
    "en": ("four", "six", "hash"), "hi": ("चार", "छह", "हैश"), "te": ("నాలుగు", "ఆరు", "హాష్"),
    "kn": ("ನಾಲ್ಕು", "ಆರು", "ಹ್ಯಾಶ್")}


@pytest.mark.parametrize("lang", ["en", "hi", "te", "kn"])
def test_every_prompt_for_typing_a_number_says_the_length_and_the_submit_key(lang):
    pin_len, code_len, key = WORDS[lang]
    for k in ("enter_pin", "new_pin", "repeat_pin"):
        assert pin_len in PROMPTS[lang][k] and key in PROMPTS[lang][k], (lang, k)
    assert code_len in PROMPTS[lang]["setup_code"] and key in PROMPTS[lang]["setup_code"]


@pytest.mark.parametrize("lang", ["en", "hi", "te", "kn"])
def test_a_wrong_try_says_how_many_tries_are_left_and_a_lockout_says_goodbye_not_call_again(lang):
    p = PROMPTS[lang]
    assert p["wrong_pin_2"] != p["wrong_pin_1"] and p["wrong_code_2"] != p["wrong_code_1"]
    assert "wrong_pin" not in p and "wrong_code" not in p
    assert len(p["locked"]) > 60  # says why, for how long, who can help, and goodbye
    if lang == "en":
        assert "fifteen minutes" in p["locked"] and "shop can help" in p["locked"] and "call again" not in p["locked"]


def test_a_fifth_digit_makes_the_attempt_wrong_and_nothing_carries_into_the_next_one():
    d = Driver()
    d.press("48271")  # the 5th digit is the "leftover" of live call 2; press() adds the #
    assert d.keys(d.out)[-2:] == ["wrong_pin_2", "enter_pin"] and d.s._buf == ""
    out = d.press(PIN)  # the next attempt starts empty, so this is exactly the PIN
    assert d.keys(out) == ["welcome", "menu"]


def test_four_digits_and_a_three_second_pause_submit_without_the_hash_key():
    d = Driver()
    for digit in PIN:
        d.s.on_digit(digit)
    d.clock.tick(2)
    assert d.s.on_idle() == []  # not yet
    d.clock.tick(1)
    assert d.keys(d.s.on_idle()) == ["welcome", "menu"]


def test_a_short_entry_is_not_submitted_by_a_pause_and_is_dropped_after_silence():
    d = Driver()
    for digit in "48":
        d.s.on_digit(digit)
    d.clock.tick(4)
    assert d.s.on_idle() == []  # two digits are not an attempt
    d.clock.tick(4)
    assert d.keys(d.s.on_idle()) == ["enter_pin"] and d.s._buf == ""  # the prompt again, nothing carried
    assert ("check_pin",) not in d.b.calls


def test_more_than_four_digits_and_a_pause_is_a_wrong_attempt_with_the_whole_buffer_thrown_away():
    d = Driver()
    for digit in "48271":
        d.s.on_digit(digit)
    d.clock.tick(3)
    assert d.keys(d.s.on_idle()) == ["wrong_pin_2", "enter_pin"] and d.s._buf == ""


def test_star_clears_the_entry_and_asks_again_without_counting_a_try():
    d = Driver()
    for digit in "48":
        d.s.on_digit(digit)
    assert d.keys(d.s.on_digit("*")) == ["enter_pin"] and d.s._buf == ""
    assert ("check_pin",) not in d.b.calls and d.b.wrong_left == 3
    assert d.keys(d.press(PIN)) == ["welcome", "menu"]


def test_the_tries_left_come_from_the_persisted_counter_not_from_this_call():
    d = Driver()
    d.b.wrong_left = 2  # one try was already used on an earlier call
    d.press("0000")
    assert d.out[-2].key == "wrong_pin_1"  # not "two left": this call's own count would have said so
    assert d.keys(d.press("0000")) == ["locked", "Hangup"]


def test_the_lockout_says_goodbye_and_hangs_up_in_the_language_of_the_call():
    d = Driver()
    d.press("0000")
    d.press("0000")
    out = d.press("0000")
    assert [o.key if hasattr(o, "key") else type(o).__name__ for o in out] == ["locked", "Hangup"]
    assert d.s.state == "closed"


def test_silence_while_typing_repeats_the_prompt_once_then_says_goodbye_and_is_never_a_wrong_try():
    d = Driver()
    d.clock.tick(8)
    assert d.keys(d.s.on_idle()) == ["enter_pin"]
    d.clock.tick(8)
    assert d.keys(d.s.on_idle()) == ["goodbye", "Hangup"]
    assert ("check_pin",) not in d.b.calls and d.b.wrong_left == 3


def test_setup_code_entry_follows_the_same_rules():
    d = Driver(state="unset")
    assert d.s.state == "setup_code"
    d.press(CODE + "7")  # a 7th digit: wrong, and the buffer is thrown away
    assert d.keys(d.out)[-2:] == ["wrong_code_2", "setup_code"] and d.s._buf == ""
    for digit in "19":
        d.s.on_digit(digit)
    assert d.keys(d.s.on_digit("*")) == ["setup_code"]  # star: clear, ask again, not counted
    for digit in CODE:
        d.s.on_digit(digit)
    d.clock.tick(3)
    assert d.keys(d.s.on_idle()) == ["new_pin"]  # six digits and a pause


def test_setup_code_silence_and_lockout():
    d = Driver(state="unset")
    d.clock.tick(8)
    assert d.keys(d.s.on_idle()) == ["setup_code"]
    d.clock.tick(8)
    assert d.keys(d.s.on_idle()) == ["goodbye", "Hangup"]
    d = Driver(state="unset")
    d.press("000000")
    d.press("000000")
    assert d.keys(d.press("000000")) == ["locked", "Hangup"]


def test_choosing_a_new_pin_has_no_tries_to_lose_a_wrong_length_just_asks_again():
    d = Driver(state="unset")
    d.press(CODE)
    assert d.s.state == "new_pin"
    assert d.keys(d.press("12")) == ["pin_length", "new_pin"]
    assert d.keys(d.press(PIN)) == ["repeat_pin"]
    assert d.keys(d.press(PIN)) == ["pin_saved", "menu"]


def test_entry_states_are_the_four_that_take_a_number():
    assert set(ENTRY_LENGTH) == {"setup_code", "new_pin", "repeat_pin", "enter_pin"}
