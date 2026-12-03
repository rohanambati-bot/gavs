"""Builds one Quick-intro HyperFrames project per language: scene timings follow the real voice lengths.
   python video/build.py quick en kn hi te        (then: npx hyperframes render in each build/<lang>/quick/project)"""
from __future__ import annotations

import json
import math
import re
import shutil
import sys
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import art  # noqa: E402
from script import lines, shown  # noqa: E402

ROOT = Path(__file__).resolve().parent
SR = 24000
FONTS = {"SubLatin": "NotoSans-Bold.ttf", "SubDeva": "NotoSansDevanagari-Bold.ttf", "SubKn": "NotoSansKannada-Bold.ttf", "SubTe": "NotoSansTelugu-Bold.ttf"}
MIN = [4.4, 4.6, 6.2, 5.2, 6.4, 3.4]  # shortest a scene may be (the voice may need more)
LEAD, GAP = 0.35, 0.9
HELLO = {"en": "Hello", "hi": "नमस्ते", "kn": "ನಮಸ್ಕಾರ", "te": "నమస్కారం"}


def wav(path: Path) -> np.ndarray:
    with wave.open(str(path)) as w:
        assert w.getframerate() == SR and w.getnchannels() == 1
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768


def chunks(text: str) -> list[str]:
    parts = [p.strip() for p in re.split(r"(?<=[.।!?])\s+", text) if p.strip()]
    out: list[str] = []
    for p in parts:  # keep a chunk to about 70 characters
        if out and len(out[-1]) + len(p) < 46:
            out[-1] += " " + p
        else:
            out.append(p)
    return out


def tone(t, f, a=1.0):
    return a * np.sin(2 * np.pi * f * t)


def chime(at: float, n: int, vol=0.22):
    t = np.arange(int(0.9 * SR)) / SR
    env = np.exp(-t * 5.5)
    s = (tone(t, 1319, .6) + tone(t, 1976, .35) + tone(t, 2637, .15)) * env * vol
    return at, s


def music(total: float, marks: dict) -> np.ndarray:
    """Original synthesised bed: low pad, a plucked arpeggio that rises, a brighter lift at the reveal, silence before the last line."""
    n = int(total * SR)
    t = np.arange(n) / SR
    out = np.zeros(n, dtype=np.float32)
    chords = [(110.0, 130.8, 164.8), (87.3, 110.0, 130.8), (130.8, 164.8, 196.0), (98.0, 123.5, 146.8)]  # Am F C G
    beat = 60 / 84
    bar = beat * 4
    for i in range(int(total / bar) + 1):
        a, b = int(i * bar * SR), min(int((i + 1) * bar * SR), n)
        if a >= n:
            break
        seg = t[a:b] - i * bar
        env = np.minimum(seg / 0.5, 1) * np.minimum((bar - seg) / 0.6, 1)
        ch = chords[i % 4]
        out[a:b] += sum(tone(seg, f * 0.5 * (1 + 0.002 * k), .3) + tone(seg, f, .12) for k, f in enumerate(ch)) * env * 0.5
        # plucks from the reveal on
        for j in range(8):
            st = i * bar + j * beat / 2
            if st < marks["reveal"] or st >= total:
                continue
            f = ch[j % 3] * 4
            s0 = int(st * SR)
            tt = np.arange(int(0.45 * SR)) / SR
            p = tone(tt, f, .5) * np.exp(-tt * 7)
            e = min(s0 + len(p), n)
            lift = 1.0 if st < marks["peak"] else 1.5
            out[s0:e] += p[: e - s0] * 0.16 * lift
    # shape: quiet for the problem, up at the reveal, up again for the tamper beat, nothing before the last line
    gain = np.interp(t, [0, marks["reveal"] - .5, marks["reveal"] + .8, marks["peak"], marks["peak"] + 1.0, marks["drop"], marks["drop"] + 0.6, total],
                     [.35, .4, .75, .8, 1.0, 1.0, 0.0, 0.0])
    # a soft held chord under the end card
    end = np.zeros(n, dtype=np.float32)
    s0 = int(marks["drop"] + .6) * SR
    seg = t[s0:] - (marks["drop"] + .6)
    env = np.minimum(seg / .4, 1) * np.exp(-seg * 0.9)
    end[s0:] = sum(tone(seg, f, .25) for f in (196.0, 247.0, 392.0, 494.0)) * env * 0.35
    return out * gain + end


def glitch(n=0.3) -> np.ndarray:
    rng = np.random.default_rng(7)
    k = int(n * SR)
    x = rng.uniform(-1, 1, k).astype(np.float32)
    x = np.round(x * 4) / 4  # bit-crush
    x *= (np.sin(np.arange(k) / SR * 2 * np.pi * 32) > 0) * np.linspace(1, 0, k)
    return x * 0.35


def build(lang: str) -> dict:
    rows = lines(lang, "Quick intro")
    d = ROOT / "build" / lang / "quick"
    vo = [wav(d / f"{r['n']:02d}.wav") for r in rows]
    adur = [len(v) / SR for v in vo]
    dur = [max(a + GAP + LEAD * (i == 0), MIN[i]) for i, a in enumerate(adur)]
    start = [sum(dur[:i]) for i in range(len(dur))]
    total = round(sum(dur) + 0.4, 2)
    # scene event times (seconds from the scene's start) shared by the picture and the sound
    e1 = dict(chime1=2.1, chime2=2.8)
    e3 = [dur[2] * f for f in (.42, .52, .62, .72)]
    e5 = dict(swap=dur[4] * .50, verify=dur[4] * .74)
    marks = dict(reveal=start[1], peak=start[4], drop=start[5] - 0.2)
    # ---------------- sound
    mix = np.zeros(int(total * SR) + SR, dtype=np.float32)
    voice = np.zeros_like(mix)
    for i, v in enumerate(vo):
        s0 = int((start[i] + LEAD) * SR)
        voice[s0:s0 + len(v)] += v * 0.95
    mus = music(total, marks)
    duck = np.ones_like(mix)
    env = np.abs(voice)
    k = int(0.25 * SR)
    sm = np.convolve(env, np.ones(k) / k, mode="same")
    duck = 1 - 0.45 * np.clip(sm * 12, 0, 1)  # music under the voice
    mix[: len(mus)] += mus * 0.5 * duck[: len(mus)]
    sfx = []
    sfx += [chime(start[2] + t, 0, .14) for t in e3]
    sfx.append(chime(start[4] + e5["verify"], 0, .26))
    for at, s in sfx:
        a = int(at * SR)
        mix[a:a + len(s)] += s[: len(mix) - a]
    g = glitch()
    a = int((start[4] + e5["swap"]) * SR)
    mix[a:a + len(g)] += g
    mix += voice
    peak = np.max(np.abs(mix)) or 1
    mix = (mix / max(peak / 0.6, 1)).astype(np.float32)
    # ---------------- project
    proj = d / "project"
    shutil.rmtree(proj, ignore_errors=True)
    (proj / "assets" / "fonts").mkdir(parents=True)
    for f in set(FONTS.values()):
        shutil.copy(Path("/usr/share/fonts/noto") / f, proj / "assets" / "fonts" / f)
    shutil.copy("/home/siddi/.npm/_npx/56d07fea2d9f6f1f/node_modules/hyperframes/dist/vendor/npm/gsap@3.15.0/dist/gsap.min.js", proj / "assets" / "gsap.min.js")
    with wave.open(str(proj / "assets" / "mix.wav"), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(mix[: int(total * SR)], -1, 1) * 32767).astype(np.int16).tobytes())
    # ---------------- captions (burned in) and the VTT
    caps, vtt = [], ["WEBVTT", ""]
    for i, r in enumerate(rows):
        text = shown(r["text"])
        cs = chunks(text) if i < 5 else [text]
        tot = sum(len(c) for c in cs)
        t0 = start[i] + LEAD
        for j, c in enumerate(cs):
            span = adur[i] * len(c) / tot
            caps.append((t0, span + (GAP - 0.15 if j == len(cs) - 1 and i < 5 else 0), c))  # last chunk stays up through the pause
            t0 += span
    def ts(x): return f"{int(x // 60):02d}:{x % 60:06.3f}"
    for n, (a, span, c) in enumerate(caps, 1):
        vtt += [str(n), f"{ts(a)} --> {ts(a + span)}", c, ""]
    (d / "intro.vtt").write_text("\n".join(vtt), encoding="utf-8")
    html = compose(lang, rows, start, dur, total, e1, e3, e5, caps)
    (proj / "index.html").write_text(html, encoding="utf-8")
    (proj / "hyperframes.json").write_text(json.dumps({"name": f"intro-{lang}-quick"}), encoding="utf-8") if False else None
    return dict(total=total, start=start, dur=dur, caps=len(caps))


def compose(lang, rows, start, dur, total, e1, e3, e5, caps) -> str:
    T = []  # timeline lines
    def tw(sel, frm, to, at, dur_=0.5, ease="power2.out"):
        T.append(f'tl.fromTo("{sel}", {json.dumps(frm)}, {{...{json.dumps(to)}, duration: {dur_}, ease: "{ease}"}}, {at:.2f});')
    def st(sel, props, at):
        T.append(f'tl.set("{sel}", {json.dumps(props)}, {at:.2f});')
    scenes = []
    # ---- S1: today
    s0 = start[0]
    J, K = 290, 800
    base = 800
    svg = (art.person("jw", J, base, "skin", "red", "cream", tie="red") + art.person("kr", K, base, "skin2", "none", "blue") +
           '<rect x="0" y="705" width="1080" height="400" fill="url(#c-wood)"/><rect x="0" y="705" width="1080" height="16" fill="#fff" opacity=".35"/>' +
           '<g id="nk">' + art.necklace("nkb", 490, 640) + "</g>" + art.slip("sl", 560, 560, 130, 160, scribble=True) +
           art.bubble("bb1", 70, 150, 270, 190, "left", inner='<path d="M110 250 q20 -40 40 0 t40 0 t40 0 t40 0" stroke="#8e1c17" stroke-width="9" fill="none" stroke-linecap="round" transform="translate(0 -10)"/><path d="M118 300 q18 -30 36 0 t36 0 t36 0" stroke="#8e1c17" stroke-width="8" fill="none" stroke-linecap="round"/>') +
           art.bubble("bb2", 740, 150, 270, 190, "right", inner='<path d="M780 250 q20 40 40 0 t40 0 t40 0 t40 0" stroke="#8e1c17" stroke-width="9" fill="none" stroke-linecap="round" transform="translate(0 -10)"/><path d="M790 300 q18 -30 36 0 t36 0 t36 0" stroke="#8e1c17" stroke-width="8" fill="none" stroke-linecap="round"/>'))
    scenes.append((0, dur[0], svg))
    a = s0
    tw("#jw, #kr", {"opacity": 0, "y": 40}, {"opacity": 1, "y": 0}, a + .05, .6)
    tw("#nk", {"opacity": 0, "x": 0, "y": 0}, {"opacity": 1, "x": 0, "y": 0}, a + .3, .4)
    st("#sl", {"opacity": 0}, a)
    st("#bb1, #bb2", {"opacity": 0}, a)
    T.append(f'tl.fromTo("#jw-ar", {{rotation: 0, svgOrigin: "{J + 88} {base - 190}"}}, {{rotation: -78, svgOrigin: "{J + 88} {base - 190}", duration: .7, ease: "power2.out"}}, {a + .9:.2f});')
    T.append(f'tl.fromTo("#kr-al", {{rotation: 0, svgOrigin: "{K - 88} {base - 190}"}}, {{rotation: 78, svgOrigin: "{K - 88} {base - 190}", duration: .7, ease: "power2.out"}}, {a + 1.1:.2f});')
    tw("#nk", {"x": 0, "y": 0}, {"x": 112, "y": -30}, a + 1.5, .55)
    tw("#nk", {"x": 112, "y": -30}, {"x": 190, "y": 8}, a + 2.05, .45)
    tw("#nk", {"opacity": 1}, {"opacity": 0}, a + 2.6, .3)
    tw("#sl", {"opacity": 0, "scale": .6, "svgOrigin": "625 640"}, {"opacity": 1, "scale": 1, "svgOrigin": "625 640"}, a + 2.6, .45, "back.out(1.6)")
    for sid in ("jw", "kr"):
        tw(f"#{sid}-mh", {"opacity": 1}, {"opacity": 0}, a + 3.1, .15)
        tw(f"#{sid}-ma", {"opacity": 0}, {"opacity": 1}, a + 3.1, .15)
        tw(f"#{sid}-br", {"opacity": 0}, {"opacity": 1}, a + 3.1, .15)
    tw("#bb1", {"opacity": 0, "scale": .6, "svgOrigin": "200 340"}, {"opacity": 1, "scale": 1, "svgOrigin": "200 340"}, a + 3.3, .4, "back.out(1.5)")
    tw("#bb2", {"opacity": 0, "scale": .6, "svgOrigin": "880 340"}, {"opacity": 1, "scale": 1, "svgOrigin": "880 340"}, a + 3.6, .4, "back.out(1.5)")
    for sid, ox in (("jw-ar", J + 88), ("kr-al", K - 88)):
        T.append(f'tl.to("#{sid}", {{rotation: "+=22", svgOrigin: "{ox} {base - 190}", duration: .22, yoyo: true, repeat: 3, ease: "sine.inOut"}}, {a + 3.5:.2f});')
    # ---- S2: many karigars have only a keypad phone: no app, no website
    a = start[1]
    cross = lambda cid, x, y: (f'<g id="{cid}" opacity="0"><circle cx="{x}" cy="{y}" r="46" fill="#d33a2f" filter="url(#soft-s)"/>'
                               f'<path d="M{x - 18} {y - 18} L{x + 18} {y + 18} M{x + 18} {y - 18} L{x - 18} {y + 18}" stroke="#fff" stroke-width="11" stroke-linecap="round"/></g>')
    s2 = (art.keypad_phone("kp2", 540, 520) +
          '<g id="ap">' + art.phone("p1", 190, 440, 190, 330) + '<text x="190" y="450" text-anchor="middle" font-family="SubLatin" font-size="46" fill="#8e1c17" font-weight="700">App</text></g>' + cross("x1", 250, 330) +
          '<g id="wb">' + art.block(770, 340, 270, 200, 22, "paper", f="soft-s") + '<rect x="770" y="340" width="270" height="44" rx="22" fill="#cdbfa4"/><circle cx="798" cy="362" r="7" fill="#d33a2f"/><circle cx="822" cy="362" r="7" fill="#d4a437"/><circle cx="846" cy="362" r="7" fill="#37a05a"/><text x="905" y="470" text-anchor="middle" font-family="SubLatin" font-size="42" fill="#8e1c17" font-weight="700">www</text></g>' + cross("x2", 1000, 330))
    scenes.append((1, dur[1], s2))
    tw("#kp2", {"opacity": 0, "y": 80}, {"opacity": 1, "y": 0}, a + .1, .6)
    tw("#ap, #wb", {"opacity": 0}, {"opacity": 1}, a + 1.0, .4)
    tw("#x1", {"opacity": 0, "scale": 0, "svgOrigin": "250 330"}, {"opacity": 1, "scale": 1, "svgOrigin": "250 330"}, a + 2.2, .35, "back.out(2)")
    tw("#x2", {"opacity": 0, "scale": 0, "svgOrigin": "1000 330"}, {"opacity": 1, "scale": 1, "svgOrigin": "1000 330"}, a + 3.0, .35, "back.out(2)")
    # ---- S3: the agent calls
    a = start[2]
    kx, ky = 470, 560
    keys = [(0, 0), (1, 1), (2, 2), (0, 2)]
    kpos = lambda r, c: (kx - 130 + 58 + c * 72, ky - 235 + 170 + r * 66)
    s3 = (art.keypad_phone("kp", kx, ky) + art.person("kb", 880, 800, "skin2", "none", "blue") +
          f'<g id="ai">{art.ball(200, 300, 74, 74, "red")}<text x="200" y="322" text-anchor="middle" font-family="SubLatin" font-size="62" fill="#e9c46a">AI</text>'
          '<path id="rg1" d="M300 250 q40 50 0 100" stroke="#d4a437" stroke-width="10" fill="none" stroke-linecap="round"/><path id="rg2" d="M330 220 q64 80 0 160" stroke="#d4a437" stroke-width="10" fill="none" stroke-linecap="round"/></g>' +
          art.bubble("hb", 680, 180, 300, 130, "right", inner=f'<text x="830" y="270" text-anchor="middle" font-family="SubKn, SubTe, SubDeva, SubLatin, sans-serif" font-size="58" fill="#3d322b" font-weight="700">{HELLO[lang]}</text>') +
          f'<g id="fg">{art.ball(kpos(*keys[0])[0] + 8, kpos(*keys[0])[1] + 70, 28, 28, "skin", f="soft-s")}</g>')
    scenes.append((2, dur[2], s3))
    st("#hb", {"opacity": 0}, a)
    tw("#kp, #kb, #ai", {"opacity": 0, "y": 50}, {"opacity": 1, "y": 0}, a + .1, .6)
    for i, (r, c) in enumerate(keys):
        x, y = kpos(r, c)
        tt = a + e3[i]
        tw("#fg", {"x": x - kpos(*keys[0])[0], "y": y - kpos(*keys[0])[1]}, {"x": x - kpos(*keys[0])[0], "y": y - kpos(*keys[0])[1]}, tt - .35, .3)
        st(f"#kp-d{i}", {"opacity": 1}, tt)
        T.append(f'tl.fromTo("#kp-k{r * 3 + c}", {{scale: 1, svgOrigin: "{x} {y}"}}, {{scale: .8, svgOrigin: "{x} {y}", duration: .12, yoyo: true, repeat: 1}}, {tt:.2f});')
    for i in range(4):
        T.append(f'tl.fromTo("#rg1, #rg2", {{opacity: .2}}, {{opacity: 1, duration: .25, yoyo: true, repeat: 3, stagger: .1}}, {a + .4 + i * .01:.2f});') if i == 0 else None
    tw("#hb", {"opacity": 0, "scale": .6, "svgOrigin": "830 310"}, {"opacity": 1, "scale": 1, "svgOrigin": "830 310"}, a + 1.3, .45, "back.out(1.6)")
    # ---- S4: more time, live
    a = start[3]
    s4 = (art.person("k4", 230, 800, "skin2", "none", "blue") +
          art.bubble("b4", 120, 160, 270, 150, "left", inner='<rect x="150" y="190" width="86" height="80" rx="14" fill="#f3e6c9"/><rect x="150" y="190" width="86" height="24" rx="12" fill="#8e1c17"/><text x="193" y="258" text-anchor="middle" font-family="SubLatin" font-size="38" fill="#3d322b" font-weight="700">+2</text><circle cx="300" cy="235" r="18" fill="#37a05a"/>') +
          "".join(f'<rect id="w{i}" x="{330 + i * 22}" y="{470 - 18}" width="12" height="36" rx="6" fill="#37a05a"/>' for i in range(5)) +
          art.laptop("lp", 770, 560) +
          '<g id="cd" opacity="0"><g transform="translate(0 -160)">' + art.block(640, 440, 260, 130, 20, "paper", f="soft-s") +
          '<rect x="662" y="462" width="70" height="64" rx="12" fill="#f3e6c9"/><rect x="662" y="462" width="70" height="20" rx="10" fill="#8e1c17"/><text x="697" y="514" text-anchor="middle" font-family="SubLatin" font-size="30" fill="#3d322b" font-weight="700">+2</text>'
          '<path d="M748 494 h50" stroke="#a97b25" stroke-width="8" stroke-linecap="round"/><circle cx="858" cy="494" r="22" fill="#37a05a"/></g></g>'
          '<circle id="sig" cx="400" cy="235" r="14" fill="#d4a437" opacity="0"/><circle id="lv" cx="900" cy="400" r="14" fill="#d33a2f"/>')
    scenes.append((3, dur[3], s4))
    st("#b4, #cd", {"opacity": 0}, a)
    tw("#k4, #lp", {"opacity": 0, "y": 40}, {"opacity": 1, "y": 0}, a + .1, .55)
    tw("#b4", {"opacity": 0, "scale": .6, "svgOrigin": "200 310"}, {"opacity": 1, "scale": 1, "svgOrigin": "200 310"}, a + .9, .4, "back.out(1.6)")
    for i in range(5):
        T.append(f'tl.fromTo("#w{i}", {{scaleY: .3, svgOrigin: "{336 + i * 22} 470"}}, {{scaleY: 1.5, svgOrigin: "{336 + i * 22} 470", duration: .3, yoyo: true, repeat: {int(dur[3] / .3)}, ease: "sine.inOut"}}, {a + .3 + i * .06:.2f});')
    t_sig = a + dur[3] * .38
    tw("#sig", {"opacity": 1, "x": 0, "y": 0}, {"opacity": 1, "x": 340, "y": 160}, t_sig, .8, "power1.inOut")
    tw("#sig", {"opacity": 1}, {"opacity": 0}, t_sig + .8, .1)
    tw("#cd", {"opacity": 0, "y": 30}, {"opacity": 1, "y": 0}, t_sig + .8, .45, "back.out(1.4)")
    tw("#lp-lit", {"opacity": 0}, {"opacity": 1}, t_sig + .8, .3)
    T.append(f'tl.fromTo("#lv", {{scale: 1, svgOrigin: "900 400"}}, {{scale: 1.7, svgOrigin: "900 400", duration: .4, yoyo: true, repeat: {int(dur[3] / .4)}}}, {a + .2:.2f});')
    # ---- S5: tamper-evident
    a = start[4]
    cols = ["red", "gold", "red", "gold", "red", "gold"]
    bx = [70 + i * 160 for i in range(6)]
    s5 = ("".join(art.brick(f"br{i}", bx[i] if i < 6 else 0, 420, cols[i]) for i in range(6)) +
          "".join(f'<g id="lk{i}"><rect x="{bx[i] + 140}" y="458" width="30" height="20" rx="10" fill="none" stroke="#8a6218" stroke-width="7"/></g>' for i in range(5)) +
          art.ball(0, 0, 1, 1, "gold", f=None, shine=False) +
          f'<g id="hd" opacity="0">{art.ball(0, 0, 40, 40, "skin", f="soft-s")}<rect x="-14" y="30" width="28" height="90" rx="14" fill="url(#c-skin)"/></g>'
          '<circle id="ring" cx="0" cy="0" r="86" stroke="#d33a2f" stroke-width="12" fill="none" opacity="0"/>'
          f'<g id="vf" opacity="0">{art.block(380, 700, 320, 100, 40, "green", f="soft")}<path d="M470 752 L505 786 L610 722" stroke="#fff" stroke-width="16" stroke-linecap="round" stroke-linejoin="round" fill="none"/></g>')
    scenes.append((4, dur[4], s5))
    x3 = bx[2] + 75
    st("#hd, #ring, #vf", {"opacity": 0}, a)
    for i in range(6):
        tw(f"#br{i}", {"opacity": 0, "y": -60}, {"opacity": 1, "y": 0}, a + .2 + i * .22, .4, "bounce.out" if False else "back.out(1.4)")
    tw("#lk0, #lk1, #lk2, #lk3, #lk4", {"opacity": 0}, {"opacity": 1}, a + 1.6, .4)
    ts_ = a + e5["swap"]
    st("#hd", {"x": x3 + 140, "y": 250, "opacity": 1}, ts_ - .6)
    tw("#hd", {"x": x3 + 140, "y": 250}, {"x": x3, "y": 440}, ts_ - .6, .5)
    tw("#br2", {"opacity": 1, "y": 0, "rotation": 0}, {"opacity": 1, "y": -26, "rotation": 6, "svgOrigin": f"{x3} 468"}, ts_, .15)
    T.append(f'tl.to("#br3, #br4, #br5, #lk2, #lk3, #lk4", {{x: 6, duration: .06, yoyo: true, repeat: 5}}, {ts_:.2f});')
    tw("#hd", {"opacity": 1}, {"opacity": 0}, ts_ + .5, .3)
    tw("#ring", {"opacity": 0, "x": x3, "y": 468, "scale": 1.6}, {"opacity": 1, "x": x3, "y": 468, "scale": 1}, a + e5["verify"], .4, "back.out(2)")
    tw("#vf", {"opacity": 0, "y": 40}, {"opacity": 1, "y": 0}, a + e5["verify"] - .1, .4, "back.out(1.6)")
    # ---- S6: end card
    a = start[5]
    tour = shown(rows[5]["text"])
    s6 = (f'<rect width="1080" height="1080" fill="#8e1c17"/>{art.brand(540, 330, 1.0)}'
          '<text x="540" y="560" text-anchor="middle" font-family="SubLatin" font-size="76" fill="#fbeee0" font-weight="700">Har Gram Hisab</text>'
          f'<text id="tour" x="540" y="680" text-anchor="middle" font-family="SubKn, SubTe, SubDeva, SubLatin, sans-serif" font-size="56" fill="#e9c46a" font-weight="700">{tour}</text>')
    scenes.append((5, round(total - start[5], 2), s6))
    tw("#end-wrap", {"opacity": 0}, {"opacity": 1}, a, .5)
    tw("#tour", {"opacity": 0, "y": 20}, {"opacity": 1, "y": 0}, a + .5, .5)
    # captions
    cap_html = []
    for i, (t0, span, c) in enumerate(caps):
        if t0 >= start[5]:  # the end card already shows this line in large type
            continue
        cap_html.append(f'<div id="cap{i}" class="clip cap" data-start="{t0:.2f}" data-duration="{span:.2f}" data-track-index="5"><span>{c}</span></div>')
        tw(f"#cap{i}", {"opacity": 0, "y": 10}, {"opacity": 1, "y": 0}, t0, .2)
    scene_html = []
    for idx, dd, svg in scenes:
        sid = f"s{idx + 1}"
        inner = svg
        if idx == 5:
            inner = f'<g id="end-wrap">{svg}</g>'
        bg = '' if idx in (0, 5) else ''
        scene_html.append(f'<div id="{sid}" class="clip scene" data-start="{start[idx]:.2f}" data-duration="{dd:.2f}" data-track-index="1"><svg viewBox="0 0 1080 1080" width="1080" height="1080">{inner}</svg></div>')
    face = "".join(f'@font-face{{font-family:"{k}";src:url("assets/fonts/{v}");font-weight:700}}' for k, v in FONTS.items())
    fam = '"SubKn","SubTe","SubDeva","SubLatin",sans-serif'
    return f'''<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8"><style>
{face}
html,body{{margin:0;background:#f8f3e9}}
#root{{position:relative;width:1080px;height:1080px;overflow:hidden;background:radial-gradient(circle at 50% 30%,#fffaf0,#f1e6cf)}}
.scene{{position:absolute;left:0;top:0;width:1080px;height:1080px}}
.cap{{position:absolute;left:60px;right:60px;bottom:44px;text-align:center;font-family:{fam};font-weight:700;font-size:40px;line-height:1.35}}
.cap span{{display:inline-block;background:rgba(255,253,248,.94);color:#211915;border-radius:30px;padding:14px 30px;box-shadow:0 8px 24px rgba(58,42,20,.22)}}
</style></head><body>
<div id="root" data-composition-id="main" data-start="0" data-duration="{total}" data-width="1080" data-height="1080">
{art.defs()}
{"".join(scene_html)}
{"".join(cap_html)}
<audio id="mix" src="assets/mix.wav" data-start="0" data-duration="{total}" data-track-index="9" data-volume="1"></audio>
</div>
<script src="assets/gsap.min.js"></script>
<script>
window.__timelines = window.__timelines || {{}};
const tl = gsap.timeline({{ paused: true }});
{chr(10).join(T)}
window.__timelines["main"] = tl;
</script></body></html>'''


if __name__ == "__main__":
    kind, langs = sys.argv[1], sys.argv[2:]
    for l in langs:
        print(l, build(l))
