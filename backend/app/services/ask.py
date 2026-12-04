"""Questions in plain words for the owner ("Which karigar is late most often?"), answered from the record.

The rule that holds for the agent holds here: every number in an answer comes from the shop's own record. The
facts are computed from the jobs; the sentence is a fixed template in the owner's language. No model writes the
numbers, so there is nothing to invent. A question that matches nothing gets the list of what can be asked.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import timedelta
from typing import Any

from sqlalchemy import select

from app.context import AppContext
from app.db import jobs, karigars
from app.domain.units import format_mg, format_paise
from app.i18n import fmt_date
from app.services import desk, views

# Checked in this order: "who loses the most gold over wastage" is about wastage, "how long do they wait for pay"
# is about days to pay, not dues.
INTENTS: list[tuple[str, tuple[str, ...]]] = [
    ("late", ("late", "delay", "der ", "deri", "der?", "देर", "लेट", "ತಡ", "ఆలస్య")),
    ("wastage", ("wastage", "loss", "lose", "kami", "कमी", "वेस्टेज", "ವೇಸ್ಟೇಜ್", "ನಷ್ಟ", "వేస్టేజ్", "నష్ట")),
    ("pay", ("how long", "wait", "days to pay", "kitne din", "कितने दिन", "इंतज़ार", "ಕಾಯ", "ఎన్ని రోజు", "నిరీక్ష")),
    ("owe", ("owe", "baaki", "baki", "बाकी", "dues", "ಬಾಕಿ", "బాకీ", "pay")),
    ("gold", ("gold", "sona", "सोना", "ಚಿನ್ನ", "బంగారం")),
    ("due", ("due", "week", "tomorrow", "kal ", "tareekh", "तारीख", "हफ्ते", "ಗಡುವು", "గడువు")),
]

T: dict[str, dict[str, str]] = {
    "en": {
        "late": "{name} was late most often: {late} of {total} jobs.",
        "late_none": "No karigar has been late so far.",
        "gold": "{total} of gold is with karigars now. Most is with {name}: {top}.",
        "gold_none": "No gold is out with karigars right now.",
        "owe": "You owe karigars {total} in all. The most is to {name}: {top}.",
        "owe_none": "You owe no karigar anything right now.",
        "wastage": "{name} has the most gold over the agreed wastage: {excess} across {n} jobs.",
        "wastage_none": "No karigar has gone over the agreed wastage.",
        "due": "{n} jobs are due in the next 7 days.",
        "due_none": "Nothing is due in the next 7 days.",
        "pay_avg": "Karigars were paid {avg} days after settling, on average.",
        "pay_long": "The longest wait right now is {longest} days.",
        "pay_none": "No settled job has been paid or is waiting for pay yet.",
        "unknown": "I can answer about lateness, gold with karigars, what you owe, wastage, due dates and days to pay.",
        "jobs": "{late} of {total} late", "due_row": "#{no} · {date}",
    },
    "hi": {
        "late": "सबसे ज़्यादा देर {name} ने की: {total} में से {late} काम।",
        "late_none": "अब तक किसी कारीगर ने देर नहीं की।",
        "gold": "अभी कारीगरों के पास कुल {total} सोना है। सबसे ज़्यादा {name} के पास: {top}।",
        "gold_none": "अभी किसी कारीगर के पास सोना नहीं है।",
        "owe": "आपको कारीगरों को कुल {total} देना है। सबसे ज़्यादा {name} को: {top}।",
        "owe_none": "अभी किसी कारीगर का कुछ बाकी नहीं है।",
        "wastage": "तय वेस्टेज से सबसे ज़्यादा सोना {name} का गया: {n} कामों में {excess}।",
        "wastage_none": "किसी कारीगर ने तय वेस्टेज पार नहीं की।",
        "due": "अगले 7 दिनों में {n} काम की तारीख है।",
        "due_none": "अगले 7 दिनों में किसी काम की तारीख नहीं है।",
        "pay_avg": "हिसाब के बाद औसतन {avg} दिन में भुगतान हुआ।",
        "pay_long": "अभी सबसे लंबा इंतज़ार {longest} दिन का है।",
        "pay_none": "अभी तक किसी हिसाब हुए काम का भुगतान नहीं हुआ, न कोई इंतज़ार में है।",
        "unknown": "मैं देर, कारीगरों के पास सोना, बाकी पैसा, वेस्टेज, तारीखें और भुगतान के दिनों के बारे में बता सकता हूँ।",
        "jobs": "{total} में से {late} देर से", "due_row": "#{no} · {date}",
    },
    "kn": {
        "late": "ಅತಿ ಹೆಚ್ಚು ತಡ ಮಾಡಿದವರು {name}: {total} ರಲ್ಲಿ {late} ಕೆಲಸಗಳು.",
        "late_none": "ಇಲ್ಲಿಯವರೆಗೆ ಯಾವ ಕಾರಿಗರ್ ತಡ ಮಾಡಿಲ್ಲ.",
        "gold": "ಈಗ ಕಾರಿಗರರ ಬಳಿ ಒಟ್ಟು {total} ಚಿನ್ನ ಇದೆ. ಹೆಚ್ಚು {name} ಬಳಿ: {top}.",
        "gold_none": "ಈಗ ಯಾವ ಕಾರಿಗರ್ ಬಳಿಯೂ ಚಿನ್ನ ಇಲ್ಲ.",
        "owe": "ನೀವು ಕಾರಿಗರರಿಗೆ ಒಟ್ಟು {total} ಕೊಡಬೇಕು. ಹೆಚ್ಚು {name} ಅವರಿಗೆ: {top}.",
        "owe_none": "ಈಗ ಯಾವ ಕಾರಿಗರ್‌ಗೂ ಬಾಕಿ ಇಲ್ಲ.",
        "wastage": "ಒಪ್ಪಿದ ವೇಸ್ಟೇಜ್‌ಗಿಂತ ಹೆಚ್ಚು ಚಿನ್ನ {name} ಅವರದು: {n} ಕೆಲಸಗಳಲ್ಲಿ {excess}.",
        "wastage_none": "ಯಾವ ಕಾರಿಗರ್ ಒಪ್ಪಿದ ವೇಸ್ಟೇಜ್ ಮೀರಿಲ್ಲ.",
        "due": "ಮುಂದಿನ 7 ದಿನಗಳಲ್ಲಿ {n} ಕೆಲಸಗಳ ಗಡುವು ಇದೆ.",
        "due_none": "ಮುಂದಿನ 7 ದಿನಗಳಲ್ಲಿ ಯಾವ ಗಡುವೂ ಇಲ್ಲ.",
        "pay_avg": "ಲೆಕ್ಕದ ನಂತರ ಸರಾಸರಿ {avg} ದಿನದಲ್ಲಿ ಪಾವತಿ ಆಗಿದೆ.",
        "pay_long": "ಈಗಿನ ಅತಿ ಹೆಚ್ಚು ಕಾಯುವಿಕೆ {longest} ದಿನ.",
        "pay_none": "ಇನ್ನೂ ಯಾವ ಲೆಕ್ಕ ಮುಗಿದ ಕೆಲಸಕ್ಕೂ ಪಾವತಿ ಆಗಿಲ್ಲ, ಯಾರೂ ಕಾಯುತ್ತಿಲ್ಲ.",
        "unknown": "ತಡ, ಕಾರಿಗರರ ಬಳಿಯ ಚಿನ್ನ, ಬಾಕಿ, ವೇಸ್ಟೇಜ್, ಗಡುವು ಮತ್ತು ಪಾವತಿಯ ದಿನಗಳ ಬಗ್ಗೆ ಹೇಳಬಲ್ಲೆ.",
        "jobs": "{total} ರಲ್ಲಿ {late} ತಡ", "due_row": "#{no} · {date}",
    },
    "te": {
        "late": "ఎక్కువగా ఆలస్యం చేసినవారు {name}: {total} లో {late} పనులు.",
        "late_none": "ఇప్పటివరకు ఏ కారీగర్ ఆలస్యం చేయలేదు.",
        "gold": "ఇప్పుడు కారీగర్ల దగ్గర మొత్తం {total} బంగారం ఉంది. ఎక్కువగా {name} దగ్గర: {top}.",
        "gold_none": "ఇప్పుడు ఏ కారీగర్ దగ్గరా బంగారం లేదు.",
        "owe": "మీరు కారీగర్లకు మొత్తం {total} ఇవ్వాలి. ఎక్కువగా {name} కి: {top}.",
        "owe_none": "ఇప్పుడు ఏ కారీగర్‌కూ బాకీ లేదు.",
        "wastage": "ఒప్పుకున్న వేస్టేజ్ కంటే ఎక్కువ బంగారం {name} దగ్గర పోయింది: {n} పనుల్లో {excess}.",
        "wastage_none": "ఏ కారీగర్ ఒప్పుకున్న వేస్టేజ్ దాటలేదు.",
        "due": "రాబోయే 7 రోజుల్లో {n} పనుల గడువు ఉంది.",
        "due_none": "రాబోయే 7 రోజుల్లో ఏ గడువూ లేదు.",
        "pay_avg": "లెక్క తర్వాత సగటున {avg} రోజుల్లో చెల్లింపు జరిగింది.",
        "pay_long": "ఇప్పటి ఎక్కువ నిరీక్షణ {longest} రోజులు.",
        "pay_none": "ఇంకా ఏ లెక్క తేలిన పనికీ చెల్లింపు జరగలేదు, ఎవరూ ఎదురుచూడటం లేదు.",
        "unknown": "ఆలస్యం, కారీగర్ల దగ్గర బంగారం, బాకీ, వేస్టేజ్, గడువులు, చెల్లింపు రోజుల గురించి చెప్పగలను.",
        "jobs": "{total} లో {late} ఆలస్యం", "due_row": "#{no} · {date}",
    },
}


def intent_of(question: str) -> str | None:
    q = f" {(question or '').lower().strip()} "
    for name, words in INTENTS:
        if any(w in q for w in words):
            return name
    return None


def _num(x: float) -> str:
    return str(int(x)) if float(x).is_integer() else f"{x:.1f}"


def ask(ctx: AppContext, shop_id: str, question: str, lang: str = "en") -> dict[str, Any]:
    t = T.get(lang, T["en"])
    intent = intent_of(question)
    today = ctx.clock.today()
    with ctx.engine.connect() as conn:
        cards = views.list_jobs(ctx, conn, shop_id)
        states = [s for (s,) in conn.execute(select(jobs.c.state).where(jobs.c.shop_id == shop_id))]
        names = {k.id: (k.name_local if lang == "hi" and k.name_local else k.name) or "Karigar"
                 for k in conn.execute(select(karigars.c.id, karigars.c.name, karigars.c.name_local)
                                       .where(karigars.c.shop_id == shop_id))}
    rows: list[dict[str, Any]] = []

    def per_karigar(value) -> list[tuple[str, int]]:
        agg: dict[str, int] = defaultdict(int)
        for c in cards:
            agg[c["karigar"]["id"]] += value(c) or 0
        return sorted(((k, v) for k, v in agg.items() if v > 0), key=lambda kv: kv[1], reverse=True)

    if intent == "late":
        late: dict[str, int] = defaultdict(int)
        total: dict[str, int] = defaultdict(int)
        for s in states:
            back = (s.get("returned_at") or "")[:10]
            if back:
                total[s["karigar_id"]] += 1
                late[s["karigar_id"]] += back > s["due_date"]
            elif s["due_date"] < today.isoformat():
                total[s["karigar_id"]] += 1
                late[s["karigar_id"]] += 1  # still out after the due date
        ranked = sorted((k for k in late if late[k]), key=lambda k: (late[k], late[k] / total[k]), reverse=True)
        rows = [{"label": names.get(k, k), "value": t["jobs"].format(late=late[k], total=total[k]),
                 "karigar_id": k} for k in ranked[:5]]
        answer = t["late"].format(name=names.get(ranked[0], ""), late=late[ranked[0]], total=total[ranked[0]]) \
            if ranked else t["late_none"]
    elif intent == "gold":
        ranked = per_karigar(lambda c: c["gold_held_mg"])
        rows = [{"label": names.get(k, k), "value": format_mg(v), "karigar_id": k} for k, v in ranked[:5]]
        answer = t["gold"].format(total=format_mg(sum(v for _, v in ranked)), name=names.get(ranked[0][0], ""),
                                  top=format_mg(ranked[0][1])) if ranked else t["gold_none"]
    elif intent == "owe":
        ranked = per_karigar(lambda c: c["owed_paise"])
        rows = [{"label": names.get(k, k), "value": format_paise(v), "karigar_id": k} for k, v in ranked[:5]]
        answer = t["owe"].format(total=format_paise(sum(v for _, v in ranked)), name=names.get(ranked[0][0], ""),
                                 top=format_paise(ranked[0][1])) if ranked else t["owe_none"]
    elif intent == "wastage":
        over = [c for c in cards if (c["excess_mg"] or 0) > 0]
        agg: dict[str, list[int]] = defaultdict(list)
        for c in over:
            agg[c["karigar"]["id"]].append(c["excess_mg"])
        ranked = sorted(agg.items(), key=lambda kv: sum(kv[1]), reverse=True)
        rows = [{"label": names.get(k, k), "value": format_mg(sum(v)), "karigar_id": k} for k, v in ranked[:5]]
        answer = t["wastage"].format(name=names.get(ranked[0][0], ""), excess=format_mg(sum(ranked[0][1])),
                                     n=len(ranked[0][1])) if ranked else t["wastage_none"]
    elif intent == "due":
        end = (today + timedelta(days=7)).isoformat()
        soon = sorted((c for c in cards if c["status"] in ("issued", "confirmed", "disputed")
                       and today.isoformat() <= c["due_date"] <= end), key=lambda c: c["due_date"])
        rows = [{"label": names.get(c["karigar"]["id"], c["karigar"]["name"]),
                 "value": t["due_row"].format(no=c["job_no"], date=fmt_date(c["due_date"], lang)), "job_id": c["id"]}
                for c in soon]
        answer = t["due"].format(n=len(soon)) if soon else t["due_none"]
    elif intent == "pay":
        p = desk.pay_days(ctx, shop_id)
        parts = []
        if p["avg_days"] is not None:
            parts.append(t["pay_avg"].format(avg=_num(p["avg_days"])))
        if p["longest_unpaid_days"]:
            parts.append(t["pay_long"].format(longest=p["longest_unpaid_days"]))
        answer = " ".join(parts) or t["pay_none"]
    else:
        answer = t["unknown"]
    return {"intent": intent, "answer": answer, "rows": rows, "via": "record"}
