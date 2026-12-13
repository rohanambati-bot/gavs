"""The call agent's script, its grounding rule, and the phone audio codec."""

from __future__ import annotations

import math
from array import array
from datetime import date

import pytest

from app.agent.audio import EndOfUtterance, pcm16_to_ulaw, resample, ulaw_to_pcm16, wav_unwrap, wav_wrap
from app.agent.policy import Facts, GeminiPolicy, ScriptedPolicy, grounded
from app.agent.script import YES, spoken_weight
from app.integrations.gemini import FunctionCall, LLMUnavailable, ModelTurn

JOB = {"job_no": 14, "item": "हार", "weight": "62.4", "due": "2026-12-05", "due_words": "5 दिसंबर", "karat": 22,
       "wastage_percent": 8.0, "occasion": {"kind": "wedding", "date": "2026-12-07"}}


class FakeTools:
    call_id = "call_test"

    def __init__(self):
        self.done: list[tuple] = []

    def propose_due_date(self, date, reason, job_no=None):
        self.done.append(("propose", date, reason))
        return {"saved": True, "occasion_risk": date >= "2026-12-07"}

    def report_problem(self, kind, text, job_no=None):
        self.done.append(("problem", kind, text))
        return {"saved": True}

    def request_callback(self, who="owner"):
        self.done.append(("callback",))
        return {"saved": True}

    def log_note(self, text, job_no=None):
        self.done.append(("note", text))
        return {"saved": True}

    def get_dues(self):
        return {"total_owed": "₹5,053", "total_owed_paise": 505_294, "per_job": [{"job_no": 14, "owed": "₹5,053"}],
                "labour_waiting_for_settlement": "₹0"}

    def list_open_jobs(self):
        return {"open_jobs": [{"job_no": 14, "item": "haar", "issued": "62.400 g", "gold_held": "62.400 g",
                               "due_date": "2026-12-05", "status": "confirmed"}], "gold_held_total": "62.400 g"}

    def call(self, name, args):
        return getattr(self, name)(**args)


def facts(purpose="due_tomorrow", lang="hi"):
    return Facts(lang=lang, purpose=purpose, name="रमेश", shop="शर्मा ज्वेलर्स", today=date(2026, 12, 4), job=JOB)


def talk(*said, purpose="due_tomorrow", lang="hi"):
    p, st, tools, f = ScriptedPolicy(), {}, FakeTools(), facts(purpose, lang)
    replies = [p.opening(st, f, tools)]
    for s in said:
        replies.append(p.respond(st, f, s, tools))
        if replies[-1].end:
            break
    return replies, tools


def test_says_it_is_automated_first():
    replies, _ = talk()
    assert "ऑटोमेटेड सहायक" in replies[0].lines[0] and "शर्मा ज्वेलर्स" in replies[0].lines[0]


def test_on_track():
    replies, tools = talk("हाँ जी", "haan ho jayega")
    assert "62.4" in replies[1].lines[0]
    assert replies[-1].end[0] == "on_track" and tools.done == []


def test_two_more_days_is_repeated_back_then_proposed_with_risk():
    replies, tools = talk("ji haan", "do din aur lagenge", "haan sahi hai")
    assert "7 दिसंबर" in replies[2].lines[0]  # repeated back before saving
    assert tools.done == [("propose", "2026-12-07", "do din aur lagenge")]
    assert replies[-1].end[0] == "new_date_proposed"
    assert "शादी" in replies[-1].lines[0]  # occasion risk explained, owner will confirm


def test_no_then_number_of_days():
    _replies, tools = talk("haan", "nahi", "teen din", "haan")
    assert tools.done[0][:2] == ("propose", "2026-12-08")


def test_correcting_the_repeated_date():
    _replies, tools = talk("haan", "do din aur lagenge", "nahi, 9 tareekh", "haan")
    assert tools.done[0][1] == "2026-12-09"


def test_problem_then_callback():
    replies, tools = talk("haan", "ek dikkat hai", "ek pathar kam pad gaya hai", "haan")
    assert tools.done[0] == ("problem", "stone_missing", "ek pathar kam pad gaya hai")
    assert tools.done[1] == ("callback",)
    assert replies[-1].end[0] == "problem_reported"


@pytest.mark.parametrize(("lang", "incident"), [
    ("te", "డిజైన్ అర్థం కాలేదు"), ("kn", "ವಿನ್ಯಾಸ ಅರ್ಥವಾಗಲಿಲ್ಲ"), ("en", "a part broke while polishing"),
])
def test_reports_a_specific_incident_in_the_workers_words(lang, incident):
    _, tools = talk("yes", incident, lang=lang)
    assert tools.done[0][0] == "problem" and tools.done[0][2] == incident


def test_wants_a_person():
    replies, tools = talk("haan", "seth ji se baat karni hai")
    assert replies[-1].end[0] == "callback_requested" and tools.done == [("callback",)]


def test_wrong_person():
    replies, _ = talk("nahi, main unka beta hoon")
    assert replies[-1].end[0] == "no_answer"


def test_two_unclear_answers_hand_over_to_a_person():
    replies, _tools = talk("haan", "hmm", "asdf")
    assert replies[-1].end[0] == "callback_requested"


def test_english_karigar():
    replies, _tools = talk("yes", "yes it will be ready", lang="en")
    assert "automated assistant" in replies[0].lines[0] and replies[-1].end[0] == "on_track"


def test_inbound_line_reads_dues_from_tools():
    replies, _tools = talk("mera kitna paisa baaki hai?", "aur mere paas kitna sona hai", "bas dhanyavaad",
                          purpose="inbound")
    assert "5,053" in replies[1].lines[0]
    assert "62.4" in replies[2].lines[0]
    assert replies[-1].end is not None


def test_inbound_note():
    _replies, tools = talk("seth ji ko bol do kal de dunga", purpose="inbound")
    assert tools.done[0][0] == "note"


@pytest.mark.parametrize("text", ["हाँ", "haan ji", "ji", "ho jayega", "बिल्कुल"])
def test_yes_words(text):
    assert YES.search(text)


def test_grounding_rule():
    corpus = '{"weight": "62.4", "due": "2026-12-05"} {"total_owed": "₹5,053"}'
    assert grounded("आपका 5,053 रुपये बाकी है", corpus)
    assert grounded("62.4 ग्राम, 5 दिसंबर", corpus)
    assert not grounded("आपका 9,999 रुपये बाकी है", corpus)
    assert not grounded("70.2 ग्राम", corpus)


class FakeGemini:
    def __init__(self, turns):
        self.turns = list(turns)

    def chat_with_tools(self, **_):
        t = self.turns.pop(0)
        if isinstance(t, Exception):
            raise t
        return t


def test_llm_policy_uses_tools_and_ends():
    gem = FakeGemini([
        ModelTurn(calls=[FunctionCall("propose_due_date", {"date": "2026-12-07", "reason": "do din aur"})]),
        ModelTurn(text="ठीक है।", calls=[FunctionCall("end_call", {"outcome": "new_date_proposed", "summary": "ok"})]),
    ])
    p, st, tools, f = GeminiPolicy(gem), {}, FakeTools(), facts()
    p.opening(st, f, tools)
    r = p.respond(st, f, "do din aur lagenge, 7 tareekh", tools)
    assert tools.done[0][0] == "propose" and r.end == ("new_date_proposed", "ok")


def test_llm_policy_drops_to_script_on_an_invented_number():
    gem = FakeGemini([ModelTurn(text="आपके पास 75 ग्राम सोना है, क्या कल तक हो जाएगा?")])
    p, st, tools, f = GeminiPolicy(gem), {}, FakeTools(), facts()
    p.opening(st, f, tools)
    r = p.respond(st, f, "haan ji", tools)
    assert st["degraded"] == "ungrounded number"
    assert "62.4" in r.lines[0]  # the script took over with the real weight


def test_llm_policy_survives_an_outage():
    gem = FakeGemini([LLMUnavailable("quota")])
    p, st, tools, f = GeminiPolicy(gem), {}, FakeTools(), facts()
    p.opening(st, f, tools)
    r = p.respond(st, f, "haan ji", tools)
    assert st["degraded"] and r.lines


def test_spoken_weight():
    assert spoken_weight(62_400) == "62.4" and spoken_weight(62_000) == "62" and spoken_weight(538) == "0.538"


# ------------------------------------------------------------------ audio


def _tone(n=8000, rate=8000, amp=8000):
    return array("h", (int(amp * math.sin(2 * math.pi * 440 * i / rate)) for i in range(n))).tobytes()


def test_mulaw_round_trip_is_close():
    pcm = _tone()
    back = array("h")
    back.frombytes(ulaw_to_pcm16(pcm16_to_ulaw(pcm)))
    orig = array("h")
    orig.frombytes(pcm)
    err = max(abs(a - b) for a, b in zip(orig, back, strict=True))
    assert len(pcm16_to_ulaw(pcm)) == len(orig)
    assert err < 300  # mu-law is lossy, but only by a few percent at this level


def test_wav_and_resample():
    pcm = _tone(1600)
    data, rate = wav_unwrap(wav_wrap(pcm, 8000))
    assert rate == 8000 and data == pcm
    up = resample(pcm, 8000, 16000)
    assert abs(len(up) - 2 * len(pcm)) <= 4


def test_end_of_utterance():
    vad = EndOfUtterance()
    silence = b"\x00\x00" * 160
    speech = _tone(160 * 25)  # 500 ms of speech
    assert vad.feed(silence * 10) is None
    assert vad.feed(speech) is None
    out = None
    for _ in range(40):
        out = out or vad.feed(silence)
    assert out is not None and len(out) >= len(speech)
