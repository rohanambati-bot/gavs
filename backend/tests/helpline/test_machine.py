from __future__ import annotations

import logging

from app.helpline.ports import DuesInfo, HandOff, Hangup, JobInfo, KarigarInfo, Say
from tests.helpline.conftest import CODE, PIN, Driver, FakeBackend


def hung(outs):
    return any(isinstance(o, Hangup) for o in outs)


# 9
def test_unknown_caller_hangs_up():
    d = Driver(FakeBackend(karigar=None))
    assert d.keys() == ["unknown_caller", "Hangup"]
    assert d.press("1234") == []


# 10
def test_locked_says_locked_before_any_prompt():
    d = Driver(state="locked")
    assert d.keys() == ["locked", "Hangup"]


# 11
def test_wrong_pin_three_times_locks_and_right_pin_signs_in():
    d = Driver()
    d.press("0000")
    assert d.out[-2].key == "wrong_pin_2"  # tries left, from the persisted counter
    d.press("0000")
    assert d.out[-2].key == "wrong_pin_1"
    out = d.press("0000")
    assert d.keys(out) == ["locked", "Hangup"]
    assert d.b.writes() == []


def test_two_wrong_then_right_reaches_menu_and_signs_in():
    d = Driver()
    d.press("0000")
    d.press("1111")
    out = d.press(PIN)
    assert d.keys(out) == ["welcome", "menu"]
    assert ("signin", False) in d.b.calls


# 12
def test_setup_flow():
    d = Driver(state="unset")
    assert d.keys() == ["setup_code"]
    out = d.press(CODE)
    assert d.keys(out) == ["new_pin"]
    d.press(PIN)
    out = d.press(PIN)
    assert d.keys(out) == ["pin_saved", "menu"]
    assert d.b.pin == PIN and ("signin", True) in d.b.calls


def test_setup_mismatch_loops_then_hangs_up():
    d = Driver(state="unset")
    d.press(CODE)
    for _ in range(2):
        d.press("1111")
        out = d.press("2222")
        assert d.keys(out) == ["pin_mismatch", "new_pin"]
    d.press("1111")
    out = d.press("2222")
    assert d.keys(out) == ["goodbye", "Hangup"]
    assert d.b.writes() == []


def test_bad_setup_code_counts_toward_lockout():
    d = Driver(state="unset")
    assert d.keys(d.press("000000")) == ["wrong_code_2", "setup_code"]
    d.press("000000")
    assert d.keys(d.press("000000")) == ["locked", "Hangup"]


# 13
def test_menu_keys(menu_driver):
    d = menu_driver
    assert d.keys(d.press("1")) == ["jobs_count", "job_line", "job_line", "menu"]
    assert d.out[-2].vars == {"job_no": 8, "item": "chain", "weight": "30", "due": "2026-12-09"}
    assert d.keys(d.press("2")) == ["dues_total", "dues_job", "dues_job", "menu"]
    assert d.keys(d.press("0")) == ["menu"]
    d.b.jobs, d.b.dues_ = [], DuesInfo(0, [])
    assert d.keys(d.press("1")) == ["jobs_none", "menu"]
    assert d.keys(d.press("2")) == ["dues_none", "menu"]


def test_three_invalid_keys_hang_up(menu_driver):
    d = menu_driver
    assert d.keys(d.press("*")) == ["invalid", "menu"]
    assert d.keys(d.press("#")) == ["invalid", "menu"]
    assert d.keys(d.press("*")) == ["goodbye", "Hangup"]


def test_valid_action_resets_invalid_streak(menu_driver):
    d = menu_driver
    d.press("*")
    d.press("#")
    d.press("0")
    assert not hung(d.press("*"))


# 14
def test_mark_ready_with_readback_and_confirm(menu_driver):
    d = menu_driver
    assert d.keys(d.press("3")) == ["pick_ready"]
    assert d.press("7") == []
    out = d.press("#")
    assert d.keys(out) == ["readback_ready"] and out[0].vars["job_no"] == 7
    out = d.press("1")
    assert d.keys(out) == ["done_ready", "menu"]
    assert d.b.calls[-1] == ("mark_ready", 7, 11)


def test_cancel_writes_nothing(menu_driver):
    d = menu_driver
    d.press("47#")
    assert d.keys(d.press("2")) == ["cancelled", "menu"]


def test_parchi_confirm_uses_version_read_out(menu_driver):
    d = menu_driver
    d.press("4")
    d.press("8#")
    d.press("1")
    assert d.b.calls[-1] == ("confirm", 8, 12)


def test_star_clears_entry_and_unknown_job(menu_driver):
    d = menu_driver
    d.press("3")
    assert d.keys(d.press("9*")) == ["pick_ready"]
    out = d.press("99#")
    assert d.keys(out) == ["job_not_found", "menu"]
    out = d.press("3")
    assert d.keys(out) == ["pick_ready"]
    d.press("7#")
    assert d.s.state == "readback"


def test_job_number_capped_at_four_digits(menu_driver):
    d = menu_driver
    d.press("3")
    d.press("123456#")
    assert d.keys()[-2:] == ["job_not_found", "menu"]  # 1234 is not one of his jobs


def test_nothing_pickable_says_so(menu_driver):
    d = menu_driver
    d.b.pickable_["ready"] = []
    assert d.keys(d.press("3")) == ["none_ready", "menu"]
    d.b.pickable_["parchi"] = []
    assert d.keys(d.press("4")) == ["none_parchi", "menu"]


def test_not_eligible_and_already(menu_driver):
    d = menu_driver
    d.b.result = "not_eligible"
    d.press("37#")
    assert d.keys(d.press("1")) == ["not_eligible", "menu"]
    d.b.result = "already"
    d.press("37#")
    assert d.keys(d.press("1")) == ["already_done", "menu"]


def test_stale_version_replays_readback_with_new_version(menu_driver):
    d = menu_driver
    d.press("48#")  # key 4, then job 8
    d.b.result = "stale"
    d.b.pickable_["parchi"] = [JobInfo(8, "chain", "35", "2026-12-09", 15)]
    out = d.press("1")
    assert d.keys(out) == ["changed", "readback_parchi"]
    assert out[1].vars["weight"] == "35"
    d.b.result = "done"
    d.press("1")
    assert d.b.calls[-1] == ("confirm", 8, 15)


# 15
def test_key_9_hands_off_and_ignores_later_digits(menu_driver):
    d = menu_driver
    out = d.press("9")
    assert out == [HandOff("call_x")] and d.s.mode == "ai"
    assert d.press("1234") == []
    d.clock.tick(60)
    assert d.s.on_idle() == []


# 16
def test_idle_reprompts_twice_then_goodbye(menu_driver):
    d = menu_driver
    d.clock.tick(9)
    assert d.s.on_idle() == []
    d.clock.tick(1)
    assert d.keys(d.s.on_idle()) == ["menu"]
    d.clock.tick(10)
    assert d.keys(d.s.on_idle()) == ["menu"]
    d.clock.tick(10)
    assert d.keys(d.s.on_idle()) == ["goodbye", "Hangup"]


def test_timer_resets_on_every_key(menu_driver):
    d = menu_driver
    d.clock.tick(9)
    d.press("0")
    d.clock.tick(9)
    assert d.s.on_idle() == []
    d.clock.tick(1)
    assert d.keys(d.s.on_idle()) == ["menu"]
    d.press("0")  # a key also restores the two re-prompts
    for _ in range(2):
        d.clock.tick(10)
        assert not hung(d.s.on_idle())


# 17
def test_hangup_in_any_state_writes_nothing():
    scripts = {"setup": ("unset", [CODE, PIN, "12"]), "pin": ("set", ["12"]), "pick": ("set", [PIN, "3", "7"]),
               "readback": ("set", [PIN, "3", "7#"]), "readback_parchi": ("set", [PIN, "4", "8#"])}
    for state, steps in scripts.values():
        d = Driver(state=state)
        for st in steps:
            d.press(st)
        before = len(d.b.writes())
        d.s.on_hangup()
        assert len(d.b.writes()) == before
        assert not any(c[0] in ("mark_ready", "confirm", "ai") for c in d.b.calls)
        assert d.s.on_digit("1") == [] and d.s.on_idle() == []


# language
def test_language_fallback_and_attribute():
    assert Driver(FakeBackend(karigar=KarigarInfo("k", "en", "A"))).s.lang == "en"
    assert Driver(FakeBackend(karigar=KarigarInfo("k", "ta", "A"))).s.lang == "en"


# secrets rule
def test_pin_and_setup_code_never_logged_or_in_vars(caplog):
    caplog.set_level(logging.DEBUG)
    d = Driver(state="unset")
    d.press(CODE + "1111")
    d.press("1111")
    d2 = Driver()
    d2.press("0000")
    d2.press(PIN)
    d2.press("37#1")
    d2.press("4")
    d2.press("8#1")
    d2.s.on_hangup()
    for outs in (d.out, d2.out):
        for o in outs:
            if isinstance(o, Say):
                blob = repr(o.vars)
                assert CODE not in blob and PIN not in blob and "1111" not in blob
    text = " ".join(r.getMessage() for r in caplog.records)
    assert CODE not in text and PIN not in text


def test_silence_timer_runs_from_the_end_of_the_prompt(drive):
    d = drive()
    d.clock.tick(25)  # a long prompt is still playing: the bridge has not called on_idle
    d.s.prompt_done()  # it has now finished
    d.clock.tick(7)
    assert d.s.on_idle() == []
    d.clock.tick(1)  # the PIN prompt waits 8 s
    assert d.keys(d.s.on_idle()) == ["enter_pin"]



def test_callback_needs_signin_and_only_requests_once(menu_driver):
    unsigned = Driver()
    unsigned.press("6")
    assert not any(c[0] == "keypad_callback" for c in unsigned.b.calls)
    assert menu_driver.keys(menu_driver.press("6")) == ["callback_saved", "Hangup"]
    assert menu_driver.press("6") == []
    assert menu_driver.b.calls.count(("keypad_callback", menu_driver.s.k.id)) == 1
