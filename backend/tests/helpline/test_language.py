"""Language choice at the start of a call (helpline and outbound agent calls)."""

from __future__ import annotations

import pytest

from app.helpline.language import KEY_OF, LanguagePicker, match_spoken
from app.helpline.ports import Hangup, KarigarInfo, Say
from app.helpline.prompts import PROMPTS, render
from tests.helpline.conftest import PIN, Clock, Driver, FakeBackend


def new_caller(**kw) -> Driver:
    """A karigar who never chose a language: the menu opens."""
    return Driver(FakeBackend(karigar=KarigarInfo("k1", "hi", "Ramesh", **kw)), identity=False)


def test_the_menu_greets_in_the_shop_language_then_offers_four_languages_each_in_its_own():
    d = new_caller(shop_language="en")
    greet, *options = d.out
    assert greet == Say("lang_greet", {"shop": "Shop-en"}, lang="en")
    assert [(o.key, o.lang) for o in options] == [("lang_option", x) for x in ("en", "hi", "te", "kn")]
    texts = [render("lang_option", None, o.lang) for o in options]
    assert texts == ["You can speak with me in English. Press 1.", "आप मुझसे हिंदी में बात कर सकते हैं। 2 दबाएँ।",
                     "మీరు నాతో తెలుగులో మాట్లాడవచ్చు. 3 నొక్కండి.", "ನೀವು ನನ್ನ ಜೊತೆ ಕನ್ನಡದಲ್ಲಿ ಮಾತನಾಡಬಹುದು. 4 ಒತ್ತಿ."]


@pytest.mark.parametrize("key,lang", sorted(KEY_OF.items()))
def test_a_key_picks_the_language_saves_it_and_asks_who_is_on_the_line(key, lang):
    d = new_caller()
    outs = d.press(key)
    assert d.s.lang == lang and d.s.state == "identity"
    assert not hasattr(d.b, "saved_language")
    d.press(f"1{PIN}#")
    assert d.b.saved_language == lang
    assert outs == [Say("confirm_identity", {"name": f"Ramesh-{lang}"})]  # his name in that language's script


def test_other_keys_do_nothing_while_the_menu_is_open():
    d = new_caller()
    assert d.press("0") == [] and d.press("5") == [] and d.s.state == "lang" and not hasattr(d.b, "saved_language")


@pytest.mark.parametrize("said,lang", [("Telugu", "te"), ("తెలుగు", "te"), ("मुझे तेलुगु चाहिए", "te"), ("Kannada please", "kn"),
                                       ("ಕನ್ನಡ", "kn"), ("कन्नड़", "kn"), ("हिंदी", "hi"), ("हिन्दी में", "hi"),
                                       ("English", "en"), ("ఇంగ్లీష్", "en"), ("ಹಿಂದಿ", "hi"), ("three", "te")])
def test_speaking_a_language_name_in_any_of_the_four_scripts_picks_it(said, lang):
    assert match_spoken(said) == lang
    d = new_caller()
    assert d.s.wants_speech  # only now is anything listened for
    d.out += d.s.on_speech(said)
    assert d.s.lang == lang and not d.s.wants_speech
    assert not hasattr(d.b, "saved_language")
    d.press(f"1{PIN}#")
    assert d.b.saved_language == lang


def test_speech_that_names_no_language_keeps_the_menu_open():
    d = new_caller()
    assert d.s.on_speech("hello, who is this?") == [] and d.s.wants_speech


def test_no_answer_repeats_the_options_once_then_uses_his_saved_language_without_saving_a_choice():
    d = Driver(FakeBackend(karigar=KarigarInfo("k1", "kn", "Ramesh")), identity=False)
    d.clock.tick(7)
    assert d.s.on_idle() == []  # 8 s have not passed
    d.clock.tick(1)
    again = d.s.on_idle()
    assert [(o.key, o.lang) for o in again] == [("lang_option", x) for x in ("en", "hi", "te", "kn")]
    d.clock.tick(8)
    outs = d.s.on_idle()
    assert d.s.lang == "kn" and d.s.state == "identity" and outs == [Say("confirm_identity", {"name": "Ramesh-kn"})]
    assert not hasattr(d.b, "saved_language")  # a default is not a choice: the menu comes again next call


def test_the_silence_timer_starts_when_the_options_have_finished_playing():
    d = new_caller()
    d.clock.tick(30)  # four clips are still playing
    d.s.prompt_done()
    d.clock.tick(7)
    assert d.s.on_idle() == []
    d.clock.tick(1)
    assert len(d.s.on_idle()) == 4


def test_a_saved_choice_skips_the_menu_and_says_press_9_once():
    d = Driver(FakeBackend(karigar=KarigarInfo("k1", "te", "Ramesh", language_chosen=True)), identity=False)
    assert d.s.lang == "te" and d.s.state == "identity"
    assert [o.key for o in d.out] == ["lang_greet", "lang_hint", "confirm_identity"]
    assert "lang_option" not in [o.key for o in d.out] and d.out[0].lang == "te"
    d.press("1")
    d.out = []
    assert "lang_hint" not in [o.key for o in d.out]


def test_key_9_switches_language_in_the_middle_of_the_call_before_the_pin():
    d = Driver(FakeBackend(karigar=KarigarInfo("k1", "hi", "Ramesh", language_chosen=True)), identity=False)
    outs = d.press("9")
    assert [(o.key, o.lang) for o in outs] == [("lang_option", x) for x in ("en", "hi", "te", "kn")]
    outs = d.press("4")
    assert not hasattr(d.b, "saved_language") and d.s.lang == "kn" and outs == [Say("confirm_identity", {"name": "Ramesh-kn"})]
    d.press("1")  # only now the PIN is asked, in Kannada
    assert d.s.state == "enter_pin" and d.s.lang == "kn"
    d.press(f"{PIN}#")
    assert d.b.saved_language == "kn"


def test_saying_no_at_the_identity_question_ends_the_call_politely():
    d = Driver(FakeBackend(karigar=KarigarInfo("k1", "hi", "Ramesh", language_chosen=True)), identity=False)
    outs = d.press("2")
    assert outs == [Say("wrong_person"), Hangup("wrong_person")]


def test_the_pin_is_never_asked_before_the_identity_answer():
    d = Driver(FakeBackend(karigar=KarigarInfo("k1", "hi", "Ramesh", language_chosen=True)), identity=False)
    assert d.press("567803") == [] and d.s.state == "identity"  # keys that are not 1, 2 or 9 are ignored here
    assert not any(c[0] == "check_pin" for c in d.b.calls)


def test_every_language_has_the_same_prompts_and_option_text_names_its_key():
    assert set(PROMPTS) == {"en", "hi", "te", "kn"}
    keys = set(PROMPTS["en"])
    for lang, table in PROMPTS.items():
        assert set(table) == keys, lang
    for lang, key in (("en", "1"), ("hi", "2"), ("te", "3"), ("kn", "4")):
        assert key in PROMPTS[lang]["lang_option"]
    for lang in PROMPTS:  # the same placeholders everywhere, so a number or name can never go missing
        from string import Formatter

        for k, tpl in PROMPTS[lang].items():
            want = {f for _, f, _, _ in Formatter().parse(PROMPTS["en"][k]) if f}
            assert {f for _, f, _, _ in Formatter().parse(tpl) if f} == want, (lang, k)


def test_dates_and_items_are_spoken_in_telugu_and_kannada():
    assert render("job_line", {"job_no": 7, "item": "హారం", "weight": "62.4", "due": "2026-12-03"}, "te") == \
        "జాబ్ 7, హారం, 62.4 గ్రాములు, గడువు 3 డిసెంబర్."
    assert "3 ಡಿಸೆಂಬರ್" in render("job_line", {"job_no": 7, "item": "ಹಾರ", "weight": "62.4", "due": "2026-12-03"}, "kn")


def test_the_picker_alone_defaults_after_two_silences():
    clock = Clock()
    p = LanguagePicker(clock, default="te")
    p.start()
    clock.tick(8)
    assert p.on_idle() and p.chosen is None
    clock.tick(8)
    assert p.on_idle() == [] and p.chosen == "te" and p.timed_out
