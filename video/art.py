"""Clay-style SVG pieces: round, soft, lit from the top left. Original characters only: a jeweller, a karigar, a necklace."""
from __future__ import annotations

PAL = {  # name: (light, base, dark)
    "red": ("#c8453e", "#8e1c17", "#5a0f0c"), "gold": ("#f6d98a", "#d4a437", "#8a6218"),
    "cream": ("#fffaf0", "#f3e6c9", "#cdb98f"), "skin": ("#f3c19a", "#dc9d6f", "#a9693f"),
    "skin2": ("#e7b185", "#c98a5a", "#935a33"), "blue": ("#7fa6c8", "#456f94", "#2c4a66"),
    "green": ("#7cd39a", "#37a05a", "#1f6b3a"), "grey": ("#b9c0c8", "#7d8791", "#4d555e"),
    "dark": ("#59514c", "#352e2a", "#1d1815"), "paper": ("#ffffff", "#fffdf8", "#e6dccb"),
    "wood": ("#ecd8b0", "#d9bd8a", "#a98a55"), "white": ("#ffffff", "#f4efe6", "#cfc6b6"),
}


def defs() -> str:
    g = []
    for k, (l, b, d) in PAL.items():
        g.append(f'<radialGradient id="c-{k}" cx=".32" cy=".24" r=".95"><stop offset="0" stop-color="{l}"/>'
                 f'<stop offset=".5" stop-color="{b}"/><stop offset="1" stop-color="{d}"/></radialGradient>')
    g.append('<filter id="soft" x="-20%" y="-20%" width="140%" height="150%"><feDropShadow dx="0" dy="10" stdDeviation="9" flood-color="#3a2a14" flood-opacity=".28"/></filter>')
    g.append('<filter id="soft-s" x="-20%" y="-20%" width="140%" height="150%"><feDropShadow dx="0" dy="5" stdDeviation="4" flood-color="#3a2a14" flood-opacity=".3"/></filter>')
    return f'<svg width="0" height="0" style="position:absolute"><defs>{"".join(g)}</defs></svg>'


def ball(cx, cy, rx, ry, c, shine=True, f="soft-s", extra=""):
    s = f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="url(#c-{c})" filter="url(#{f})" {extra}/>' if f else \
        f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="url(#c-{c})" {extra}/>'
    if shine:
        s += f'<ellipse cx="{cx - rx * .35:.1f}" cy="{cy - ry * .5:.1f}" rx="{rx * .3:.1f}" ry="{ry * .16:.1f}" fill="#fff" opacity=".38"/>'
    return s


def block(x, y, w, h, r, c, f="soft-s", extra=""):
    flt = f' filter="url(#{f})"' if f else ""
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="url(#c-{c})"{flt} {extra}/>'
            f'<rect x="{x + w * .1:.1f}" y="{y + h * .06:.1f}" width="{w * .5:.1f}" height="{max(h * .05, 3):.1f}" rx="{max(h * .025, 1.5):.1f}" fill="#fff" opacity=".33"/>')


def person(pid, cx, base, skin, cap, shirt, tie=None, scale=1.0, flip=False):
    """Returns a <g id=pid> with sub-ids: pid-mh (happy mouth), pid-ma (angry mouth), pid-br (brows), pid-ar (right arm), pid-al (left arm)."""
    b = base
    sx = -1 if flip else 1
    arm = lambda aid, ox: (f'<g id="{pid}-{aid}">'
                           f'<rect x="{cx + ox - 17}" y="{b - 205}" width="34" height="120" rx="17" fill="url(#c-{shirt})" filter="url(#soft-s)"/>'
                           f'{ball(cx + ox, b - 82, 24, 24, skin, shine=False, f=None)}</g>')
    body = block(cx - 80, b - 215, 160, 215, 62, shirt)
    tie_s = ""
    if tie:
        tie_s = (f'<path d="M{cx - 14} {b - 208} L{cx + 14} {b - 208} L{cx + 20} {b - 150} L{cx} {b - 118} L{cx - 20} {b - 150} Z" fill="url(#c-{tie})"/>')
    head = ball(cx, b - 288, 70, 68, skin)
    capd = ball(cx, b - 340, 74, 38, cap) if cap != "none" else ball(cx, b - 346, 70, 30, "dark")
    eyes = f'<circle cx="{cx - 24}" cy="{b - 296}" r="7" fill="#2a211c"/><circle cx="{cx + 24}" cy="{b - 296}" r="7" fill="#2a211c"/>'
    cheeks = f'<ellipse cx="{cx - 40}" cy="{b - 272}" rx="11" ry="7" fill="#e5806a" opacity=".45"/><ellipse cx="{cx + 40}" cy="{b - 272}" rx="11" ry="7" fill="#e5806a" opacity=".45"/>'
    mh = f'<path id="{pid}-mh" d="M{cx - 26} {b - 268} Q{cx} {b - 238} {cx + 26} {b - 268}" stroke="#2a211c" stroke-width="7" stroke-linecap="round" fill="none"/>'
    ma = (f'<path id="{pid}-ma" d="M{cx - 22} {b - 250} Q{cx} {b - 272} {cx + 22} {b - 250}" stroke="#2a211c" stroke-width="7" stroke-linecap="round" fill="none" opacity="0"/>')
    br = (f'<g id="{pid}-br" opacity="0"><path d="M{cx - 40} {b - 322} L{cx - 12} {b - 310}" stroke="#2a211c" stroke-width="8" stroke-linecap="round"/>'
          f'<path d="M{cx + 40} {b - 322} L{cx + 12} {b - 310}" stroke="#2a211c" stroke-width="8" stroke-linecap="round"/></g>')
    shadow = f'<ellipse cx="{cx}" cy="{b + 6}" rx="120" ry="18" fill="#3a2a14" opacity=".18"/>'
    inner = arm("al", -88) + body + tie_s + arm("ar", 88) + head + capd + cheeks + eyes + mh + ma + br
    return f'<g id="{pid}" transform="translate({cx * (1 - scale):.1f} {b * (1 - scale):.1f}) scale({scale})">{shadow}{inner}</g>'


def necklace(nid, cx, cy, r=62):
    import math
    beads = []
    for i in range(13):
        a = math.pi * (0.12 + 0.76 * i / 12)
        x, y = cx + r * 1.15 * math.cos(a) * -1 + 0, cy + r * math.sin(a) * 1.25
        beads.append(ball(round(x, 1), round(y, 1), 11, 11, "gold", shine=True, f=None))
    pend = ball(cx, cy + r * 1.25 + 22, 17, 24, "red") + ball(cx, cy + r * 1.25 + 22, 8, 12, "gold", shine=False, f=None)
    return f'<g id="{nid}" filter="url(#soft-s)">{"".join(beads)}{pend}</g>'


def slip(sid, x, y, w=150, h=190, lines=5, c="paper", scribble=False):
    out = [block(x, y, w, h, 14, c, f="soft-s")]
    for i in range(lines):
        ww = w - 44 - (i % 3) * 20
        out.append(f'<rect x="{x + 22}" y="{y + 28 + i * 26}" width="{ww}" height="9" rx="4.5" fill="#cdbfa4"/>')
    if scribble:
        out.append(f'<path d="M{x + 18} {y + h - 40} q14 -22 28 0 t28 0 t28 0 t28 0" stroke="#8e1c17" stroke-width="5" fill="none" stroke-linecap="round" opacity=".7"/>')
    return f'<g id="{sid}">{"".join(out)}</g>'


def tick(tid, cx, cy, r=34):
    return (f'<g id="{tid}" opacity="0">{ball(cx, cy, r, r, "green", f="soft-s")}'
            f'<path d="M{cx - r * .42} {cy + 1} L{cx - r * .1} {cy + r * .32} L{cx + r * .46} {cy - r * .32}" stroke="#fff" stroke-width="{r * .22:.1f}" stroke-linecap="round" stroke-linejoin="round" fill="none"/></g>')


def bubble(bid, x, y, w, h, tail="left", c="paper", inner=""):
    tx = x + 50 if tail == "left" else x + w - 50
    tail_p = f'<path d="M{tx - 22} {y + h - 4} L{tx + (-30 if tail == "left" else 30)} {y + h + 46} L{tx + 22} {y + h - 4} Z" fill="url(#c-{c})"/>'
    return f'<g id="{bid}" opacity="0">{block(x, y, w, h, 36, c, f="soft-s")}{tail_p}{inner}</g>'


def keypad_phone(pid, cx, cy):
    x, y, w, h = cx - 130, cy - 235, 260, 470
    out = [block(x, y, w, h, 46, "dark", f="soft"), block(x + 24, y + 28, w - 48, 92, 14, "green", f=None)]
    out.append(f'<g id="{pid}-dots" >' + "".join(f'<circle id="{pid}-d{i}" cx="{x + 74 + i * 38}" cy="{y + 74}" r="11" fill="#14331f" opacity="0"/>' for i in range(4)) + "</g>")
    for r in range(4):
        for c in range(3):
            kx, ky = x + 58 + c * 72, y + 170 + r * 66
            out.append(f'<g id="{pid}-k{r * 3 + c}">{ball(kx, ky, 27, 24, "grey", f=None)}</g>')
    return f'<g id="{pid}">{"".join(out)}</g>'


def phone(pid, cx, cy, w=300, h=520):
    x, y = cx - w // 2, cy - h // 2
    return f'<g id="{pid}">{block(x, y, w, h, 48, "dark", f="soft")}{block(x + 16, y + 18, w - 32, h - 36, 34, "cream", f=None)}</g>'


def laptop(pid, cx, cy):
    """Screen with 3 big rows (gold icon + bar). `{pid}-lit` is the middle row lit green as "just updated", with a call icon; it starts hidden."""
    out = [block(cx - 220, cy - 150, 440, 270, 24, "dark", f="soft"), block(cx - 200, cy - 132, 400, 234, 14, "cream", f=None),
           block(cx - 270, cy + 118, 540, 34, 16, "grey", f="soft-s")]
    ry = lambda i: cy - 120 + i * 72
    for i in range(3):
        out.append(f'<rect x="{cx - 188}" y="{ry(i)}" width="376" height="60" rx="14" fill="#f1e6cc"/><circle cx="{cx - 156}" cy="{ry(i) + 30}" r="19" fill="#d4a437"/>'
                   f'<rect x="{cx - 120}" y="{ry(i) + 20}" width="{210 - i * 40}" height="20" rx="10" fill="#bcae8c"/>')
    y = ry(1)
    out.append(f'<g id="{pid}-lit" opacity="0"><rect x="{cx - 188}" y="{y}" width="376" height="60" rx="14" fill="#ffe9a0" stroke="#37a05a" stroke-width="4"/>'
               f'<circle cx="{cx - 156}" cy="{y + 30}" r="19" fill="#d4a437"/><rect x="{cx - 120}" y="{y + 20}" width="170" height="20" rx="10" fill="#37a05a"/>'
               f'<circle cx="{cx + 146}" cy="{y + 30}" r="24" fill="#37a05a"/>'
               f'<path d="M{cx + 135} {y + 21} q-4 0 -4 5 q2 14 16 18 q5 1 5 -4 l-1 -4 l-6 -2 l-3 3 q-6 -2 -8 -8 l3 -3 l-2 -6 z" fill="#fff"/></g>')
    return f'<g id="{pid}">{"".join(out)}</g>'


def brick(bid, x, y, c):
    return f'<g id="{bid}">{block(x, y, 150, 96, 22, c, f="soft")}<rect x="{x + 22}" y="{y + 36}" width="106" height="9" rx="4.5" fill="#fff" opacity=".35"/><rect x="{x + 22}" y="{y + 56}" width="70" height="9" rx="4.5" fill="#fff" opacity=".3"/></g>'


def brand(cx, cy, s=1.0):
    return (f'<g transform="translate({cx - 20 * s * 5} {cy - 20 * s * 5}) scale({s * 5})"><rect x="1" y="1" width="38" height="38" rx="11" fill="#8e1c17"/>'
            '<g fill="none" stroke="#e9c46a" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 9v20"/><path d="M11 13h18"/><path d="M11 13l-4 9h8z"/><path d="M29 13l-4 9h8z"/><path d="M14 31h12"/></g>'
            '<circle cx="20" cy="9" r="1.8" fill="#e9c46a"/></g>')
