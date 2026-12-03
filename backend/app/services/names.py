"""Names spoken in the script of the language of the call (Sarvam transliteration, cached)."""

from __future__ import annotations

from app.context import AppContext
from app.integrations.sarvam import SpeechUnavailable


def script_name(ctx: AppContext, latin: str | None, hindi: str | None, lang: str) -> str:
    """`latin` written in `lang`'s script: the stored Hindi spelling for hi, else Sarvam's transliteration
    (cached in app_settings), else the name as written (spoken as is: better than silence)."""
    if not latin or lang == "en":
        return latin or ""
    if lang == "hi" and hindi:
        return hindi
    key = f"translit:{lang}:{latin}"
    if cached := ctx.setting(key):
        return cached
    try:
        out = ctx.sarvam.transliterate(latin, lang)
    except SpeechUnavailable:
        return latin
    ctx.put_setting(key, out)
    return out
