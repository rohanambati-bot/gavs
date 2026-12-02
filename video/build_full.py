"""Full story (10 beats): one HyperFrames project per language, scene lengths follow the real voice.
   python video/build_full.py en hi      (then render + encode.sh full <lang>)"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import art  # noqa: E402
from build import FONTS, HELLO, LEAD, ROOT, SR, chime, chunks, glitch, music, wav  # noqa: E402
from script import lines, shown  # noqa: E402

CAP = {  # on-screen captions (the words are in the language; figures stay Latin)
    "en": {"ex": "Example: 500 g a month at ₹12,313/g (22K, IBJA, 17 Nov 2026)", "pay": "Pay: World Gold Council, ₹15,000-16,000 a month",
           "demo": "Demo data", "tested": "Tested · switched on after pilot"},
    "hi": {"ex": "उदाहरण: महीने में 500 ग्राम, ₹12,313/ग्राम पर (22K, IBJA, 17 नवं 2026)", "pay": "कमाई: वर्ल्ड गोल्ड काउंसिल, ₹15,000-16,000 महीना",
           "demo": "डेमो डेटा", "tested": "परीक्षित · पायलट के बाद चालू"},
}
GAP = 0.4            # a short hold between beats (the Quick videos use 0.9)
SPEED = 1.1          # ffmpeg atempo on the existing Aditya audio: pitch kept, no new Sarvam characters
MIN = [4, 6, 3, 6, 6, 5, 4, 5, 6, 3.5]
FAM = "SubKn, SubTe, SubDeva, SubLatin, sans-serif"


def txt(x, y, s, size=56, fill="#3d322b", anchor="middle", extra=""):
    return f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-family="{FAM}" font-size="{size}" font-weight="700" fill="{fill}" {extra}>{s}</text>'


def build(lang: str) -> dict:
    rows = lines(lang, "Full story")
    d = ROOT / "build" / lang / "full"
    (d / "fast").mkdir(exist_ok=True)
    for r in rows:  # sped copies; the originals stay as recorded
        src, dst = d / f"{r['n']:02d}.wav", d / "fast" / f"{r['n']:02d}.wav"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-filter:a", f"atempo={SPEED}", "-ar", str(SR), "-ac", "1", str(dst)], check=True)
    vo = [wav(d / "fast" / f"{r['n']:02d}.wav") for r in rows]
    adur = [len(v) / SR for v in vo]
    dur = [max(a + GAP + (LEAD if i == 0 else 0), MIN[i]) for i, a in enumerate(adur)]
    start = [sum(dur[:i]) for i in range(10)]
    total = round(sum(dur) + 0.4, 2)
    marks = dict(reveal=start[2], peak=start[8], drop=start[9] - 0.2)
    # ---- sound
    n = int(total * SR) + SR
    voice = np.zeros(n, dtype=np.float32)
    for i, v in enumerate(vo):
        s0 = int((start[i] + LEAD) * SR); voice[s0:s0 + len(v)] += v * 0.95
    mus = music(total, marks)
    k = int(0.25 * SR)
    duck = 1 - 0.45 * np.clip(np.convolve(np.abs(voice), np.ones(k) / k, mode="same") * 12, 0, 1)
    mix = np.zeros(n, dtype=np.float32); mix[:len(mus)] += mus * 0.5 * duck[:len(mus)]
    ticks = [(start[4] + dur[4] * f, .2) for f in (.62, .72)] + [(start[2] + .4, .22), (start[7] + dur[7] * .55, .2), (start[8] + dur[8] * .74, .26)]
    for at, vol in ticks:
        t, s = chime(at, 0, vol); a = int(t * SR); mix[a:a + len(s)] += s[:n - a]
    g = glitch(); a = int((start[8] + dur[8] * .5) * SR); mix[a:a + len(g)] += g
    mix += voice
    mix = (mix / max(np.max(np.abs(mix)) / 0.6, 1)).astype(np.float32)
    proj = d / "project"; shutil.rmtree(proj, ignore_errors=True); (proj / "assets" / "fonts").mkdir(parents=True)
    for f in set(FONTS.values()):
        shutil.copy(Path("/usr/share/fonts/noto") / f, proj / "assets" / "fonts" / f)
    shutil.copy("/home/siddi/.npm/_npx/56d07fea2d9f6f1f/node_modules/hyperframes/dist/vendor/npm/gsap@3.15.0/dist/gsap.min.js", proj / "assets" / "gsap.min.js")
    with wave.open(str(proj / "assets" / "mix.wav"), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(mix[:int(total * SR)], -1, 1) * 32767).astype(np.int16).tobytes())
    # ---- captions + VTT
    caps, vtt = [], ["WEBVTT", ""]
    for i, r in enumerate(rows):
        cs = chunks(shown(r["text"])); tot = sum(len(c) for c in cs); t0 = start[i] + LEAD
        for j, c in enumerate(cs):
            span = adur[i] * len(c) / tot
            caps.append((t0, span + (GAP - .15 if j == len(cs) - 1 else 0), c, i)); t0 += span
    ts = lambda x: f"{int(x // 60):02d}:{x % 60:06.3f}"
    for q, (a, sp, c, _) in enumerate(caps, 1):
        vtt += [str(q), f"{ts(a)} --> {ts(a + sp)}", c, ""]
    (d / "intro.vtt").write_text("\n".join(vtt), encoding="utf-8")
    (proj / "index.html").write_text(compose(lang, rows, start, dur, total, caps), encoding="utf-8")
    return dict(total=total, dur=[round(x, 1) for x in dur])


def compose(lang, rows, start, dur, total, caps) -> str:
    C = CAP[lang]
    T: list[str] = []
    def tw(sel, frm, to, at, du=.5, ease="power2.out"):
        T.append(f'tl.fromTo("{sel}", {json.dumps(frm)}, {{...{json.dumps(to)}, duration: {du}, ease: "{ease}"}}, {at:.2f});')
    def st(sel, props, at): T.append(f'tl.set("{sel}", {json.dumps(props)}, {at:.2f});')
    def rot(sel, ox, oy, deg, at, du=.7): T.append(f'tl.fromTo("{sel}", {{rotation: 0, svgOrigin: "{ox} {oy}"}}, {{rotation: {deg}, svgOrigin: "{ox} {oy}", duration: {du}, ease: "power2.out"}}, {at:.2f});')
    S: list[tuple[int, str]] = []
    pop = lambda sel, cx, cy, at, du=.4: tw(sel, {"opacity": 0, "scale": .6, "svgOrigin": f"{cx} {cy}"}, {"opacity": 1, "scale": 1, "svgOrigin": f"{cx} {cy}"}, at, du, "back.out(1.6)")
    # 1 problem
    a, J, K, base = start[0], 290, 800, 800
    S.append((0, art.person("jw", J, base, "skin", "red", "cream", tie="red") + art.person("kr", K, base, "skin2", "none", "blue") +
              '<rect x="0" y="705" width="1080" height="400" fill="url(#c-wood)"/><rect x="0" y="705" width="1080" height="16" fill="#fff" opacity=".35"/>' +
              '<g id="nk">' + art.necklace("nkb", 490, 640) + "</g>" + art.slip("sl", 560, 560, 130, 160, scribble=True)))
    tw("#jw, #kr", {"opacity": 0, "y": 40}, {"opacity": 1, "y": 0}, a + .05, .6); tw("#nk", {"opacity": 0}, {"opacity": 1}, a + .3, .4); st("#sl", {"opacity": 0}, a)
    rot("#jw-ar", J + 88, base - 190, -78, a + 1.2); rot("#kr-al", K - 88, base - 190, 78, a + 1.4)
    tw("#nk", {"x": 0, "y": 0}, {"x": 112, "y": -30}, a + 2.0, .55); tw("#nk", {"x": 112, "y": -30}, {"x": 190, "y": 8}, a + 2.55, .45); tw("#nk", {"opacity": 1}, {"opacity": 0}, a + 3.1, .3)
    tw("#sl", {"opacity": 0, "scale": .6, "svgOrigin": "625 640"}, {"opacity": 1, "scale": 1, "svgOrigin": "625 640"}, a + 3.1, .45, "back.out(1.6)")
    # 2 the numbers (figures only, words in the captions)
    a = start[1]; d2 = dur[1]
    S.append((1, txt(540, 200, "500 g", 130, "#8a6218", extra='id="n1"') + txt(540, 350, "≈ ₹61.5 lakh", 110, "#8e1c17", extra='id="n2"') +
              art.block(110, 420, 860, 180, 40, "paper") + txt(540, 535, "1% = 5 g = ₹61,565", 84, "#3d322b", extra='id="n3"') + 
              txt(540, 700, "≈ 4 ×  ₹16,000", 90, "#37a05a", extra='id="n4"') + txt(540, 775, C["pay"], 30, "#6b5d52", extra='id="n5"') + txt(540, 830, C["ex"], 26, "#6b5d52", extra='id="n6"')))
    for i, f in enumerate((.04, .28, .5, .74)):
        tw(f"#n{i + 1}", {"opacity": 0, "y": 30}, {"opacity": 1, "y": 0}, a + d2 * f, .5)
    tw("#n5, #n6", {"opacity": 0}, {"opacity": 1}, a + d2 * .74, .5)
    # 3 brand
    a = start[2]
    S.append((2, f'<rect width="1080" height="1080" fill="#8e1c17"/>{art.brand(540, 440, 1.2)}' + txt(540, 720, "Har Gram Hisab", 84, "#fbeee0")))
    # 4 keypad phone: no app, no website, then they call / AI calls
    a, d4 = start[3], dur[3]; kx, ky = 540, 560
    S.append((3, art.keypad_phone("kp2", kx, ky) + '<g id="ap">' + art.phone("p1", 190, 440, 190, 330) + txt(190, 450, "App", 46, "#8e1c17") + '</g>' +
              f'<g id="x1" opacity="0"><circle cx="250" cy="330" r="46" fill="#d33a2f"/><path d="M232 312 L268 348 M268 312 L232 348" stroke="#fff" stroke-width="11" stroke-linecap="round"/></g>' +
              '<g id="wb">' + art.block(770, 340, 270, 200, 22, "paper") + '<rect x="770" y="340" width="270" height="44" rx="22" fill="#cdbfa4"/>' + txt(905, 470, "www", 42, "#8e1c17") + '</g>' +
              f'<g id="x2" opacity="0"><circle cx="1000" cy="330" r="46" fill="#d33a2f"/><path d="M982 312 L1018 348 M1018 312 L982 348" stroke="#fff" stroke-width="11" stroke-linecap="round"/></g>' +
              f'<g id="ai4">{art.ball(190, 760, 74, 74, "red")}' + txt(190, 782, "AI", 62, "#e9c46a") + '<path id="rg1" d="M290 710 q40 50 0 100" stroke="#d4a437" stroke-width="10" fill="none" stroke-linecap="round"/></g>' +
              art.bubble("hb", 700, 700, 300, 130, "right", inner=txt(850, 790, HELLO[lang], 58))))
    tw("#kp2", {"opacity": 0, "y": 80}, {"opacity": 1, "y": 0}, a + .1, .6); tw("#ap, #wb", {"opacity": 0}, {"opacity": 1}, a + .8, .4)
    tw("#x1", {"opacity": 0, "scale": 0, "svgOrigin": "250 330"}, {"opacity": 1, "scale": 1, "svgOrigin": "250 330"}, a + 1.6, .35, "back.out(2)")
    tw("#x2", {"opacity": 0, "scale": 0, "svgOrigin": "1000 330"}, {"opacity": 1, "scale": 1, "svgOrigin": "1000 330"}, a + 2.2, .35, "back.out(2)")
    st("#ai4, #hb", {"opacity": 0}, a); tw("#ai4", {"opacity": 0, "y": 40}, {"opacity": 1, "y": 0}, a + d4 * .42, .5)
    T.append(f'tl.fromTo("#rg1", {{opacity: .2}}, {{opacity: 1, duration: .25, yoyo: true, repeat: 5}}, {a + d4 * .45:.2f});')
    pop("#hb", 850, 830, a + d4 * .62)
    # 5 jeweller speaks, form fills, karigar confirms
    a, d5 = start[4], dur[4]
    rowsF = "".join(f'<rect id="f{i}" x="640" y="{330 + i * 60}" width="{300 - i * 20}" height="24" rx="12" fill="#37a05a" opacity="0"/>' for i in range(4))
    S.append((4, art.person("j5", 220, 800, "skin", "red", "cream", tie="red") + art.bubble("sp", 70, 140, 300, 140, "left", inner="".join(f'<rect id="w5{i}" x="{120 + i * 40}" y="{180}" width="18" height="60" rx="9" fill="#8e1c17"/>' for i in range(5))) +
              art.block(600, 260, 380, 330, 30, "paper") + rowsF + f'<g id="tk5">{art.tick("tt5", 880, 640, 40)}</g>' +
              art.phone("pk", 780, 800, 150, 240) + art.tick("tt6", 800, 800, 34) + f'<path id="lk5" d="M640 640 Q540 760 600 800" stroke="#d4a437" stroke-width="10" fill="none" stroke-linecap="round" opacity="0"/>'))
    st("#sp", {"opacity": 0}, a); pop("#sp", 200, 290, a + .6)
    for i in range(5): T.append(f'tl.fromTo("#w5{i}", {{scaleY: .3, svgOrigin: "{129 + i * 40} 210"}}, {{scaleY: 1.5, svgOrigin: "{129 + i * 40} 210", duration: .3, yoyo: true, repeat: {int(d5 * .4 / .3)}}}, {a + .8 + i * .05:.2f});')
    for i in range(4): tw(f"#f{i}", {"opacity": 0, "scaleX": .1, "svgOrigin": f"640 {342 + i * 60}"}, {"opacity": 1, "scaleX": 1, "svgOrigin": f"640 {342 + i * 60}"}, a + d5 * (.28 + .07 * i), .4)
    tw("#tt5", {"opacity": 0, "scale": 0, "svgOrigin": "880 640"}, {"opacity": 1, "scale": 1, "svgOrigin": "880 640"}, a + d5 * .62, .35, "back.out(2)")
    tw("#tt6", {"opacity": 0, "scale": 0, "svgOrigin": "800 800"}, {"opacity": 1, "scale": 1, "svgOrigin": "800 800"}, a + d5 * .72, .35, "back.out(2)")
    # 6 date change live
    a, d6 = start[5], dur[5]
    S.append((5, art.person("k4", 230, 800, "skin2", "none", "blue") + art.bubble("b4", 120, 160, 270, 150, "left", inner='<rect x="150" y="190" width="86" height="80" rx="14" fill="#f3e6c9"/><rect x="150" y="190" width="86" height="24" rx="12" fill="#8e1c17"/>' + txt(193, 258, "+2", 38) + '<circle cx="300" cy="235" r="18" fill="#37a05a"/>') +
              "".join(f'<rect id="w{i}" x="{330 + i * 22}" y="452" width="12" height="36" rx="6" fill="#37a05a"/>' for i in range(5)) + art.laptop("lp", 770, 560) +
              '<g id="cd" opacity="0"><g transform="translate(0 -160)">' + art.block(640, 440, 260, 130, 20, "paper") + '<rect x="662" y="462" width="70" height="64" rx="12" fill="#f3e6c9"/><rect x="662" y="462" width="70" height="20" rx="10" fill="#8e1c17"/>' + txt(697, 514, "+2", 30) + '<path d="M748 494 h50" stroke="#a97b25" stroke-width="8" stroke-linecap="round"/><circle cx="858" cy="494" r="22" fill="#37a05a"/></g></g><circle id="sig" cx="400" cy="235" r="14" fill="#d4a437" opacity="0"/><circle id="lv" cx="900" cy="400" r="14" fill="#d33a2f"/>'))
    st("#b4, #cd", {"opacity": 0}, a); tw("#k4, #lp", {"opacity": 0, "y": 40}, {"opacity": 1, "y": 0}, a + .1, .55); pop("#b4", 200, 310, a + .9)
    for i in range(5): T.append(f'tl.fromTo("#w{i}", {{scaleY: .3, svgOrigin: "{336 + i * 22} 470"}}, {{scaleY: 1.5, svgOrigin: "{336 + i * 22} 470", duration: .3, yoyo: true, repeat: {int(d6 / .3)}}}, {a + .3 + i * .06:.2f});')
    ts_ = a + d6 * .45
    tw("#sig", {"opacity": 1, "x": 0, "y": 0}, {"opacity": 1, "x": 340, "y": 160}, ts_, .8, "power1.inOut"); tw("#sig", {"opacity": 1}, {"opacity": 0}, ts_ + .8, .1)
    tw("#cd", {"opacity": 0, "y": 30}, {"opacity": 1, "y": 0}, ts_ + .8, .45, "back.out(1.4)")
    tw("#lp-lit", {"opacity": 0}, {"opacity": 1}, ts_ + .8, .3)
    T.append(f'tl.fromTo("#lv", {{scale: 1, svgOrigin: "900 400"}}, {{scale: 1.7, svgOrigin: "900 400", duration: .4, yoyo: true, repeat: {int(d6 / .4)}}}, {a + .2:.2f});')
    # 7 reminder call, with the honest caption
    a = start[6]
    S.append((6, art.block(120, 250, 300, 300, 40, "paper") + '<rect x="120" y="250" width="300" height="80" rx="40" fill="#8e1c17"/>' + txt(270, 480, "+1", 150, "#3d322b") +
              '<g id="ph7">' + art.keypad_phone("kp7", 760, 560) + '</g><path id="r7a" d="M590 330 q40 40 0 80" stroke="#d4a437" stroke-width="10" fill="none" stroke-linecap="round"/><path id="r7b" d="M620 300 q64 70 0 140" stroke="#d4a437" stroke-width="10" fill="none" stroke-linecap="round"/>' +
              art.bubble("wa", 150, 570, 300, 120, "left", inner=f'{art.ball(230, 630, 36, 36, "green", f=None)}' + txt(350, 650, "WA", 56, "#3d322b")) + art.block(250, 770, 580, 70, 35, "gold") + txt(540, 820, C["tested"], 34, "#3d322b")))
    tw("#kp7, #ph7", {"opacity": 0, "y": 50}, {"opacity": 1, "y": 0}, a + .2, .5); T.append(f'tl.fromTo("#r7a, #r7b", {{opacity: .2}}, {{opacity: 1, duration: .25, yoyo: true, repeat: 7, stagger: .1}}, {a + 1.0:.2f});')
    st("#wa", {"opacity": 0}, a); pop("#wa", 300, 700, a + dur[6] * .6)
    # 8 same-day loss check
    a = start[7]
    S.append((7, '<path d="M540 280 L540 650" stroke="#8a6218" stroke-width="16" stroke-linecap="round"/><path d="M270 300 H810" stroke="#8a6218" stroke-width="16" stroke-linecap="round" id="beam"/>' +
              art.ball(300, 480, 90, 40, "gold") + art.ball(780, 480, 90, 40, "red") + art.block(400, 650, 280, 40, 20, "wood") +
              art.block(160, 700, 760, 160, 36, "paper") + txt(540, 765, "1.620 g", 66, "#8e1c17", extra='id="ls1"') + txt(540, 835, "₹19,947", 66, "#3d322b", extra='id="ls2"') + txt(540, 882, C["demo"], 26, "#6b5d52")))
    tw("#ls1", {"opacity": 0, "y": 20}, {"opacity": 1, "y": 0}, a + dur[7] * .35, .5); tw("#ls2", {"opacity": 0, "y": 20}, {"opacity": 1, "y": 0}, a + dur[7] * .5, .5)
    T.append(f'tl.fromTo("#beam", {{rotation: 0, svgOrigin: "540 300"}}, {{rotation: 4, svgOrigin: "540 300", duration: 1, ease: "sine.inOut"}}, {a + .4:.2f});')
    # 9 tamper-evident + code
    a, d9 = start[8], dur[8]; cols = ["red", "gold", "red", "gold", "red", "gold"]; bx = [70 + i * 160 for i in range(6)]; x3 = bx[2] + 75
    S.append((8, "".join(art.brick(f"br{i}", bx[i], 420, cols[i]) for i in range(6)) + "".join(f'<g id="lk{i}"><rect x="{bx[i] + 140}" y="458" width="30" height="20" rx="10" fill="none" stroke="#8a6218" stroke-width="7"/></g>' for i in range(5)) +
              f'<g id="hd" opacity="0">{art.ball(0, 0, 40, 40, "skin")}<rect x="-14" y="30" width="28" height="90" rx="14" fill="url(#c-skin)"/></g><circle id="ring" cx="0" cy="0" r="86" stroke="#d33a2f" stroke-width="12" fill="none" opacity="0"/>' +
              f'<g id="vf" opacity="0">{art.block(380, 700, 320, 100, 40, "green", f="soft")}<path d="M470 752 L505 786 L610 722" stroke="#fff" stroke-width="16" stroke-linecap="round" stroke-linejoin="round" fill="none"/></g>' +
              f'<g id="cc" opacity="0">{art.block(300, 200, 480, 110, 30, "paper")}' + txt(540, 275, "3DEF-33F7", 56, "#8e1c17") + txt(540, 345, C["demo"], 26, "#6b5d52") + '</g>'))
    st("#hd, #ring, #vf, #cc", {"opacity": 0}, a)
    for i in range(6): tw(f"#br{i}", {"opacity": 0, "y": -60}, {"opacity": 1, "y": 0}, a + .2 + i * .22, .4, "back.out(1.4)")
    tw("#lk0, #lk1, #lk2, #lk3, #lk4", {"opacity": 0}, {"opacity": 1}, a + 1.6, .4)
    sw = a + d9 * .5
    st("#hd", {"x": x3 + 140, "y": 250, "opacity": 1}, sw - .6); tw("#hd", {"x": x3 + 140, "y": 250}, {"x": x3, "y": 440}, sw - .6, .5)
    tw("#br2", {"opacity": 1, "y": 0, "rotation": 0}, {"opacity": 1, "y": -26, "rotation": 6, "svgOrigin": f"{x3} 468"}, sw, .15)
    T.append(f'tl.to("#br3, #br4, #br5, #lk2, #lk3, #lk4", {{x: 6, duration: .06, yoyo: true, repeat: 5}}, {sw:.2f});'); tw("#hd", {"opacity": 1}, {"opacity": 0}, sw + .5, .3)
    tw("#ring", {"opacity": 0, "x": x3, "y": 468, "scale": 1.6}, {"opacity": 1, "x": x3, "y": 468, "scale": 1}, a + d9 * .74, .4, "back.out(2)")
    tw("#vf", {"opacity": 0, "y": 40}, {"opacity": 1, "y": 0}, a + d9 * .74 - .1, .4, "back.out(1.6)"); tw("#cc", {"opacity": 0, "y": -20}, {"opacity": 1, "y": 0}, a + d9 * .88, .4)
    # 10 close
    a = start[9]
    S.append((9, f'<rect width="1080" height="1080" fill="#8e1c17"/>{art.brand(540, 340, 1.0)}' + txt(540, 560, "Har Gram Hisab", 76, "#fbeee0") +
              txt(540, 680, shown(rows[9]["text"]).split("Har Gram Hisab.")[-1].strip().split(".")[-2].strip() if False else "", 40)))
    tw("#s10w", {"opacity": 0}, {"opacity": 1}, a, .5)
    cap_html = []
    for i, (t0, sp, c, bi) in enumerate(caps):
        if bi == 9 and t0 >= start[9] + .1 and False: continue
        cap_html.append(f'<div id="cap{i}" class="clip cap" data-start="{t0:.2f}" data-duration="{sp:.2f}" data-track-index="5"><span>{c}</span></div>'); tw(f"#cap{i}", {"opacity": 0, "y": 10}, {"opacity": 1, "y": 0}, t0, .2)
    sh = []
    for idx, svg in S:
        du = round(total - start[idx], 2) if idx == 9 else round(dur[idx], 2)
        inner = f'<g id="s10w">{svg}</g>' if idx == 9 else svg
        sh.append(f'<div id="s{idx + 1}" class="clip scene" data-start="{start[idx]:.2f}" data-duration="{du}" data-track-index="1"><svg viewBox="0 0 1080 1080" width="1080" height="1080">{inner}</svg></div>')
    face = "".join(f'@font-face{{font-family:"{k}";src:url("assets/fonts/{v}");font-weight:700}}' for k, v in FONTS.items())
    return f'''<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8"><style>
{face}
html,body{{margin:0;background:#f8f3e9}}
#root{{position:relative;width:1080px;height:1080px;overflow:hidden;background:radial-gradient(circle at 50% 30%,#fffaf0,#f1e6cf)}}
.scene{{position:absolute;left:0;top:0;width:1080px;height:1080px}}
.cap{{position:absolute;left:60px;right:60px;bottom:44px;text-align:center;font-family:{FAM};font-weight:700;font-size:38px;line-height:1.35}}
.cap span{{display:inline-block;background:rgba(255,253,248,.94);color:#211915;border-radius:30px;padding:14px 30px;box-shadow:0 8px 24px rgba(58,42,20,.22)}}
</style></head><body>
<div id="root" data-composition-id="main" data-start="0" data-duration="{total}" data-width="1080" data-height="1080">
{art.defs()}
{"".join(sh)}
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
    for l in sys.argv[1:]:
        print(l, build(l))
