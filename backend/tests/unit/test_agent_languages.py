"""The outbound agent in Telugu and Kannada: the whole "needs two more days" conversation, and the rule that
a date the agent could not record is never reported as recorded."""

from __future__ import annotations

from datetime import date, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.agent import calls as agent_calls
from app.agent.policy import Facts, ScriptedPolicy
from app.agent.tools import read_back_and_agreed
from app.db import events, karigars, write_begin
from app.seed import DEMO_SHOP_ID, RAMESH
from app.services import directory
from app.services import jobs as cmd


def test_a_date_read_back_in_telugu_or_kannada_counts_as_read_back():
    d = date(2026, 12, 5)
    assert read_back_and_agreed(d, ["సరే, అయితే కొత్త తేదీ 5 డిసెంబర్. ఇది సరైనదేనా?"], "అవును")
    assert read_back_and_agreed(d, ["ಸರಿ, ಹಾಗಾದರೆ ಹೊಸ ದಿನಾಂಕ 5 ಡಿಸೆಂಬರ್. ಇದು ಸರಿಯೇ?"], "ಹೌದು")
    assert not read_back_and_agreed(d, ["ಸರಿ, ಹಾಗಾದರೆ ಹೊಸ ದಿನಾಂಕ 6 ಡಿಸೆಂಬರ್."], "ಹೌದು")  # another date was read
    assert not read_back_and_agreed(d, ["5 డిసెంబర్"], "కాదు")  # he said no


class Tools:
    def __init__(self, result):
        self.result, self.callbacks = result, 0

    def propose_due_date(self, date, reason):
        return self.result

    def request_callback(self):
        self.callbacks += 1


def facts():
    return Facts(lang="te", purpose="due_tomorrow", name="x", shop="y", today=date(2026, 12, 2),
                 job={"job_no": 8, "item": "హారం", "weight": "62.4", "due": "2026-12-03", "due_words": "3 డిసెంబర్"})


def test_a_date_that_was_not_recorded_is_never_reported_as_recorded():
    tools = Tools({"saved": False, "reason": "first read this exact date back to the karigar and get a clear yes"})
    reply = ScriptedPolicy()._propose({"pending_date": "2026-12-05"}, facts(), tools, "two more days")
    assert reply.end[0] == "callback_requested" and tools.callbacks == 1 and "Could not record" in reply.end[1]
    assert "యజమాని" in reply.lines[0]  # "the owner will call you", not "the owner will confirm the date"


def test_a_date_change_already_waiting_is_still_honest_news():
    tools = Tools({"saved": False, "reason": "a date change is already waiting for the owner"})
    reply = ScriptedPolicy()._propose({"pending_date": "2026-12-05"}, facts(), tools, "two more days")
    assert reply.end[0] == "new_date_proposed" and tools.callbacks == 0


@pytest.mark.parametrize("lang,said", [
    ("te", ["అవును", "లేదు, రెండు రోజులు ఎక్కువ పడుతుంది", "అవును"]),
    ("kn", ["ಹೌದು", "ಇಲ್ಲ, ಎರಡು ದಿನ ಹೆಚ್ಚು ಬೇಕು", "ಹೌದು"]),
    ("en", ["yes", "no, I need two more days", "yes"]),
])
def test_whole_call_in_each_language_writes_a_due_date_proposal_for_the_owner(app_ctx, lang, said):
    ctx = app_ctx
    due = ctx.clock.today() + timedelta(days=1)
    job = cmd.issue_job(ctx, shop_id=DEMO_SHOP_ID, karigar_id=RAMESH, item="haar", karat=22, gross_mg=62400,
                        wastage_bp=800, labour_paise=2500000, due_date=due).job
    with write_begin(ctx.engine) as conn:
        directory.set_call_consent(conn, ctx.clock, RAMESH, True)
        conn.execute(karigars.update().where(karigars.c.id == RAMESH).values(language=lang))
    ctx.sarvam = SimpleNamespace(transliterate=lambda text, language: text, enabled=True, meter=None)
    cid = agent_calls.place_call(ctx, job_id=job["job_id"], purpose="due_tomorrow", enforce_hours=False)["call_id"]
    agent_calls.open_verified(ctx, cid)  # his name and PIN were confirmed on the keypad (tested elsewhere)
    end = None
    for words in said[1:]:  # the opening already asked "will it be ready?"; the identity yes is not needed
        end = agent_calls.say(ctx, cid, words).end or end
    assert end and end[0] == "new_date_proposed"
    with ctx.engine.connect() as conn:
        types = [r.type for r in conn.execute(select(events).where(events.c.job_id == job["job_id"]))]
    assert "due_date_proposed" in types  # the proposal the owner will approve is really there


@pytest.mark.parametrize("said", ["అవును", "అవును సరైనదే", "సరైనదే", "సరైనది", "సరేనండి", "అలాగే", "ఓకే", "ఖచ్చితంగా",
                                  "ಹೌದು", "ಹೌದು ಸರಿ", "ಸರಿಯಾಗಿದೆ", "ಆಯ್ತು", "ಖಂಡಿತ", "ಓಕೆ"])
def test_natural_telugu_and_kannada_yes_answers_confirm_a_date_that_was_read_back(said):
    """Seen in the evaluation: "సరైనదే" ("it is right") was not recognised as yes, so a read-back date was refused."""
    new = date(2026, 12, 8)
    telugu = "సరే, అయితే కొత్త తేదీ 8 డిసెంబర్. ఇది సరైనదేనా?"
    kannada = "ಸರಿ, ಹಾಗಾದರೆ ಹೊಸ ದಿನಾಂಕ 8 ಡಿಸೆಂಬರ್. ಇದು ಸರಿಯೇ?"
    assert read_back_and_agreed(new, [telugu, kannada], said)


@pytest.mark.parametrize("said", ["కాదు", "లేదు", "వద్దు", "ಇಲ್ಲ", "ಅಲ್ಲ", "ಬೇಡ"])
def test_a_no_never_confirms_the_date(said):
    assert not read_back_and_agreed(date(2026, 12, 8), ["కొత్త తేదీ 8 డిసెంబర్", "ಹೊಸ ದಿನಾಂಕ 8 ಡಿಸೆಂಬರ್"], said)
