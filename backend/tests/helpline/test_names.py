"""Names are spoken in the script of the chosen language: Sarvam transliteration, cached, with fallbacks."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.db import karigars
from app.helpline.service import _Backend
from app.integrations.sarvam import SpeechUnavailable
from app.seed import DEMO_SHOP_ID, RAMESH


class FakeSarvam:
    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    def transliterate(self, text, language):
        self.calls.append((text, language))
        if self.fail:
            raise SpeechUnavailable("down")
        return {"te": "రమేష్", "kn": "ರಮೇಶ್", "hi": "रमेश"}[language] + "|" + text.split()[0]


@pytest.fixture
def backend(seeded):
    seeded.sarvam = FakeSarvam()
    return _Backend(seeded)


def test_english_is_as_written_and_hindi_uses_the_stored_devanagari_name(backend):
    assert backend.names(RAMESH, "en")[0] == "Ramesh Soni"
    assert backend.names(RAMESH, "hi") == ("रमेश सोनी", "शर्मा ज्वेलर्स")
    assert backend.ctx.sarvam.calls == []  # no transliteration needed


def test_telugu_and_kannada_names_come_from_transliteration_and_are_cached(backend):
    assert backend.names(RAMESH, "te") == ("రమేష్|Ramesh", "రమేష్|Sharma")
    assert backend.names(RAMESH, "kn")[0] == "ರಮೇಶ್|Ramesh"
    n = len(backend.ctx.sarvam.calls)
    assert backend.names(RAMESH, "te") == ("రమేష్|Ramesh", "రమేష్|Sharma")
    assert len(backend.ctx.sarvam.calls) == n  # the second call did not go to Sarvam


def test_if_transliteration_is_down_the_name_is_spoken_as_written(backend):
    backend.ctx.sarvam = FakeSarvam(fail=True)
    assert backend.names(RAMESH, "te") == ("Ramesh Soni", "Sharma Jewellers")
    assert backend.ctx.setting("translit:te:Ramesh Soni") is None  # a failure is not cached


def test_the_choice_is_saved_on_the_karigar_and_remembered(backend):
    info = backend.find_karigar("+999 00000 014")
    assert info.language_chosen is False and info.shop_language == "hi"  # demo shop and karigars default to Hindi
    backend.set_language(RAMESH, "kn")
    assert backend.find_karigar("+999 00000 014").language_chosen is True
    with backend.ctx.engine.connect() as c:
        assert c.execute(select(karigars.c.language).where(karigars.c.id == RAMESH)).scalar() == "kn"
    with pytest.raises(ValueError):
        backend.set_language(RAMESH, "fr")


def test_the_outbound_menu_finds_who_the_call_is_for(backend):
    from app.db import calls, write_begin

    with write_begin(backend.ctx.engine) as conn:
        conn.execute(calls.insert().values(id="call_x", shop_id=DEMO_SHOP_ID, karigar_id=RAMESH, direction="outbound",
                                           purpose="manual", transport="browser", status="ringing",
                                           attempt_date="2026-12-03", transcript=[], created_at="2026-12-03T00:00:00"))
    assert backend.karigar_of_call("call_x").id == RAMESH
    assert backend.karigar_of_call("nope") is None
