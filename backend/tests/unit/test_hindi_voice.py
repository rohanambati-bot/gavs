"""Hindi is spoken with the Hindi pronunciation and Hindi-script names: never an English voice."""

from __future__ import annotations

import json
import re
from types import SimpleNamespace

import httpx
import pytest

from app.agent import calls as agent_calls
from app.agent.script import line
from app.integrations.sarvam import SarvamClient
from app.seed import RAMESH
from tests.conftest import make_settings
from tests.unit.test_sarvam_caps import wav_b64

LATIN = re.compile(r"[A-Za-z]")


def client(tmp_path, **kw):
    sent = []

    def handler(request):
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"audios": [wav_b64()]})

    s = make_settings(tmp_path, sarvam_api_key="k" * 12, **kw)
    return SarvamClient(s, httpx.Client(transport=httpx.MockTransport(handler))), sent


@pytest.mark.parametrize("lang,code", [("hi", "hi-IN"), ("en", "en-IN"), ("te", "te-IN"), ("kn", "kn-IN")])
def test_each_language_is_sent_with_its_own_language_code(tmp_path, lang, code):
    c, sent = client(tmp_path)
    c.synthesize("नमस्ते", language=lang)
    assert sent[0]["language_code"] == code and "target_language_code" not in sent[0]  # the documented field


def test_hindi_never_goes_out_with_an_english_code_even_for_an_unknown_language(tmp_path):
    c, sent = client(tmp_path)
    for lang in ("hi", "hi-IN", "xx", None, "bn"):
        c.synthesize("शर्मा ज्वेलर्स", language=lang or "hi")
    assert all(body["language_code"] != "en-IN" for body in sent)


def test_a_hindi_voice_can_be_set_and_is_used_only_for_hindi(tmp_path):
    c, sent = client(tmp_path, sarvam_tts_speaker_hi="ritu", sarvam_tts_speaker="shubh")
    c.synthesize("नमस्ते", language="hi")
    c.synthesize("hello", language="en")
    assert sent[0]["speaker"] == "ritu" and sent[1]["speaker"] == "shubh"
    assert not any("_en_" in str(b.get("speaker")) for b in sent)  # no English persona on the Hindi path


def test_the_hindi_agent_line_and_the_shop_name_are_in_devanagari(app_ctx, demo_job, ramesh):
    from app.db import karigars, write_begin

    with write_begin(app_ctx.engine) as conn:
        conn.execute(karigars.update().where(karigars.c.id == RAMESH).values(language="hi"))
    app_ctx.sarvam = SimpleNamespace(transliterate=lambda t, lang: t, enabled=True, meter=None)
    cid = agent_calls.place_call(app_ctx, job_id=demo_job["id"], purpose="due_tomorrow", enforce_hours=False)
    f = agent_calls._facts(app_ctx, agent_calls._load(app_ctx, cid["call_id"]))
    assert f.shop == "शर्मा ज्वेलर्स" and f.name == "रमेश सोनी"  # not "Sharma Jewellers": an English voice said "Sherma"
    text = line("hi", "greet", name=f.name, shop=f.shop)
    assert not LATIN.search(text), text


def test_the_demo_seed_speaks_hindi_by_default(app_ctx):
    from sqlalchemy import select

    from app.db import karigars, shops

    with app_ctx.engine.connect() as c:
        assert {r.language for r in c.execute(select(karigars.c.language))} == {"hi"}
        assert c.execute(select(shops.c.language)).scalar() == "hi"


def test_the_hindi_speech_path_asks_for_hindi(tmp_path):
    """The bridge speaks agent lines with the call's language: for a Hindi call that is hi, not en."""
    import asyncio

    from app.telephony.bridge import Bridge
    from tests.telephony.test_bridge import WS, Prov, ctx_with_speech

    ctx = ctx_with_speech()
    langs = []
    ctx.sarvam.synthesize = lambda text, language, sample_rate: (
        langs.append(language), __import__("app.agent.audio", fromlist=["wav_wrap"]).wav_wrap(bytes(1600), 8000))[1]
    b = Bridge(ctx, WS([]), Prov(), call_id="c")
    b.lang = "hi"
    asyncio.run(b.speak(["नमस्ते"]))
    assert langs == ["hi"]
