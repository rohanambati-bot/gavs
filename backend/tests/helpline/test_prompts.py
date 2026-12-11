from __future__ import annotations

import re
from pathlib import Path

from app.agent.audio import ulaw_to_pcm16, wav_wrap
from app.helpline import prompts
from app.integrations.sarvam import SpeechUnavailable
from tests.helpline.conftest import Driver

KEYS_USED = re.compile(r'Say\(\s*f?"([a-z_{}]+)"')


def machine_keys() -> set[str]:
    src = (Path(prompts.__file__).parent / "machine.py").read_text()
    keys = set(KEYS_USED.findall(src)) | {"unknown_caller", "locked", "goodbye", "invalid"}
    out = set()
    for k in keys:
        out |= {k.replace("{self._kind}", "ready"), k.replace("{self._kind}", "parchi")}
    return {k for k in out if "{" not in k}


def test_catalogue_complete_in_both_languages():
    assert set(prompts.PROMPTS["hi"]) == set(prompts.PROMPTS["en"])
    for lang in ("hi", "en"):
        assert machine_keys() <= set(prompts.PROMPTS[lang])
        for tpl in prompts.PROMPTS[lang].values():
            assert tpl.strip()
    # same placeholders in both languages
    for k, tpl in prompts.PROMPTS["hi"].items():
        assert prompts._fields(tpl) == prompts._fields(prompts.PROMPTS["en"][k]), k


def test_every_machine_say_renders_in_both_languages():
    d = Driver()
    d.press("0000")
    d.press("4827")
    d.press("1")
    d.press("2")
    d.press("37#")
    for out in d.out:
        for lang in ("hi", "en", "ta"):
            if hasattr(out, "key"):
                assert prompts.render(out.key, out.vars, lang)


def test_numbers_spoken_and_unknown_language_is_english():
    assert "62.4" in prompts.render("job_line", {"job_no": 3, "item": "ring", "weight": "62.4", "due": "2026-12-05"}, "en")
    assert "19,947" in prompts.render("dues_total", {"total_paise": 1994706}, "en")
    assert prompts.render("dues_none", {}, "ta") == prompts.PROMPTS["en"]["dues_none"]
    assert "5 Dec" in prompts.render("job_line", {"job_no": 3, "item": "x", "weight": "1", "due": "2026-12-05"}, "en")


class FakeSarvam:
    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    def synthesize(self, text, *, language="hi", sample_rate=22050):
        self.calls.append((text, language, sample_rate))
        if self.fail:
            raise SpeechUnavailable("down")
        return wav_wrap(b"\x10\x00" * 160, 8000)


class Ctx:
    def __init__(self, tmp_path, sarvam):
        self.sarvam = sarvam
        self.settings = type("S", (), {"storage_dir": tmp_path})()


def test_cache_second_request_skips_tts(tmp_path):
    ctx = Ctx(tmp_path, FakeSarvam())
    first = prompts.get_audio(ctx, "dues_none", {}, "en")
    assert first and len(first) == 160 and ulaw_to_pcm16(first)
    assert prompts.get_audio(ctx, "dues_none", {}, "en") == first
    assert first.source == "live_sarvam" and prompts.get_audio(ctx, "dues_none", {}, "en").source == "cached"  # for the trace
    assert len(ctx.sarvam.calls) == 1 and ctx.sarvam.calls[0][2] == 8000
    assert (tmp_path / "helpline_prompts").is_dir()


def test_cache_keyed_by_language_and_text(tmp_path):
    ctx = Ctx(tmp_path, FakeSarvam())
    prompts.get_audio(ctx, "dues_none", {}, "en")
    prompts.get_audio(ctx, "dues_none", {}, "hi")
    prompts.get_audio(ctx, "dues_total", {"total_paise": 100}, "en")
    prompts.get_audio(ctx, "dues_total", {"total_paise": 200}, "en")
    assert len(ctx.sarvam.calls) == 4


def test_tts_failure_returns_none_and_caches_nothing(tmp_path):
    ctx = Ctx(tmp_path, FakeSarvam(fail=True))
    assert prompts.get_audio(ctx, "dues_none", {}, "en") is None
    assert not list((tmp_path / "helpline_prompts").glob("*")) if (tmp_path / "helpline_prompts").exists() else True


def test_static_keys_have_no_placeholders():
    assert "menu" in prompts.static_keys("hi") and "job_line" not in prompts.static_keys("hi")


def test_cli_command_registered():
    import app.cli

    assert "helpline-prompts" in app.cli.__doc__ and "helpline-prompts" in Path(app.cli.__file__).read_text()
