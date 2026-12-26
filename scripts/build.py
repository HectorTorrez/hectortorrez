"""Builds the README artwork in assets/ (light + dark).

    pip install uharfbuzz fonttools brotli
    python scripts/build.py ../portfolio/public/fonts

Text is converted to outlines, so the SVGs look the same everywhere and need no
web fonts. Without animation (prefers-reduced-motion) each file shows its final state.
"""
import io
import sys
from pathlib import Path

import uharfbuzz as hb
from fontTools.ttLib import TTFont

FONTS = Path(sys.argv[1])
OUT = Path(__file__).resolve().parent.parent / "assets"

THEMES = {
    "light": dict(bg="#f7f5f1", raised="#fffefc", hover="#edeae4", line="#e7e3dc", strong="#d5d0c7",
                  text="#191816", muted="#5b5750", faint="#757069", accent="#4d6378", ok="#4e7357",
                  mark="#dfe6ec", amber="#fdf3d8", amberline="#ead9a8", amberink="#8a6414"),
    "dark": dict(bg="#141312", raised="#1d1b19", hover="#2a2724", line="#272421", strong="#37332e",
                 text="#f2efe9", muted="#a6a198", faint="#8a857c", accent="#9eb2c2", ok="#93b59a",
                 mark="#2b353d", amber="#2b2415", amberline="#4d4020", amberink="#e0b65a"),
}


def load(name, **axes):
    tt = TTFont(FONTS / name)
    tt.flavor = None
    buf = io.BytesIO()
    tt.save(buf)
    font = hb.Font(hb.Face(buf.getvalue()))
    if axes:
        font.set_variations(axes)
    return font


F = {
    "r": load("dm-sans-latin.woff2", wght=400),
    "m": load("dm-sans-latin.woff2", wght=500),
    "c": load("ibm-plex-mono-latin-400.woff2"),
}


def shape(s, size, f):
    font = F[f]
    buf = hb.Buffer()
    buf.add_str(s)
    buf.guess_segment_properties()
    hb.shape(font, buf, {"liga": False})
    k = size / font.face.upem
    x, out, stops = 0, [], [0]
    for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
        if info.codepoint == 0:
            raise SystemExit(f"missing glyph in {s!r}")
        out.append((x + pos.x_offset * k, info.codepoint))
        x += pos.x_advance * k
        stops.append(x)
    return out, stops, k


def width(s, size, f="r"):
    return shape(s, size, f)[1][-1]


class Svg:
    def __init__(self, w, h, title, t):
        self.w, self.h, self.title, self.t = w, h, title, t
        self.body, self.glyphs, self.css, self.base = [], {}, [], []
        self.n = 0

    def add(self, s):
        self.body.append(s)

    def text(self, x, y, s, size, fill="text", f="r", anchor="start"):
        glyphs, stops, k = shape(s, size, f)
        x -= {"start": 0, "end": stops[-1], "middle": stops[-1] / 2}[anchor]
        uses = []
        for gx, gid in glyphs:
            key = f"{f}{gid}"
            if key not in self.glyphs:
                self.glyphs[key] = draw(F[f], gid)
            if self.glyphs[key]:
                uses.append(f'<use href="#{key}" x="{gx / k:.0f}"/>')
        self.add(f'<g fill="{self.t[fill]}" transform="translate({x:.1f} {y}) scale({k:.5f} {-k:.5f})">{"".join(uses)}</g>')
        return x + stops[-1]

    def rect(self, x, y, w, h, r=0, fill=None, stroke=None, extra=""):
        self.add(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{r}" '
                 f'fill="{self.t[fill] if fill else "none"}"'
                 + (f' stroke="{self.t[stroke]}"' if stroke else "") + f' {extra}/>')

    def anim(self, frames, dur, ease="linear", base=""):
        """Returns a class animated through [(seconds, css), ...]."""
        self.n += 1
        c = f"a{self.n}"
        kf = "".join(f"{100 * s / dur:.2f}%{{{css}}}" for s, css in frames)
        self.css.append(f"@keyframes {c}{{{kf}}}.{c}{{animation:{c} {dur}s {ease} infinite}}")
        if base:
            self.base.append(f".{c}{{{base}}}")
        return c

    def fade(self, start, end, dur, dy=6):
        """Fades in at `start`, out at `end`; visible when motion is reduced."""
        hid, vis = f"opacity:0;transform:translateY({dy}px)", "opacity:1;transform:none"
        return self.anim([(0, hid), (start, hid), (start + .45, vis), (end, vis), (end + .3, "opacity:0;transform:none"),
                          (dur, "opacity:0;transform:none")], dur, "cubic-bezier(.23,1,.32,1)")

    def typed(self, x, y, s, size, start, end, dur, cover, fill="text", cps=16, blur=None):
        """Types `s` by shrinking a cover painted in the background colour."""
        stops = shape(s, size, "r")[1]
        total = stops[-1] + 4
        self.text(x, y, s, size, fill)
        times = [start + i / cps for i in range(len(stops))]
        fr = [(0, "transform:scaleX(1)")] + [(tm, f"transform:scaleX({1 - st / total:.3f})") for tm, st in zip(times, stops)]
        fr[-1] = (times[-1], "transform:scaleX(0)")
        fr += [(end, "transform:scaleX(1)"), (dur, "transform:scaleX(1)")]
        c = self.anim(fr, dur, "step-end", "transform:scaleX(0);transform-box:fill-box;transform-origin:100% 50%")
        self.rect(x - 1, y - size, total + 2, size * 1.4, fill=cover, extra=f'class="{c}"')
        # the caret leaves at `blur`, when typing moves on to another line
        fr = [(tm, f"transform:translateX({st:.1f}px);opacity:1") for tm, st in zip(times, stops)]
        fr = ([(0, "opacity:0")] if start else []) + fr + [(blur or end, "opacity:0"), (dur, "opacity:0")]
        c = self.anim(fr, dur, "step-end", "opacity:0")
        self.rect(x + 1.5, y - size * .82, 2, size * 1.05, 1, "accent", extra=f'class="{c}"')
        return times[-1]

    def save(self, name):
        defs = "".join(f'<path id="{k}" d="{d}"/>' for k, d in self.glyphs.items() if d)
        css = "".join(self.base) + "@media (prefers-reduced-motion:no-preference){" + "".join(self.css) + "}"
        (OUT / name).write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" viewBox="0 0 {self.w} {self.h}" role="img">'
            f"<title>{self.title}</title><style>{css}</style><defs>{defs}</defs>"
            f'<rect x=".5" y=".5" width="{self.w - 1}" height="{self.h - 1}" rx="14" fill="{self.t["bg"]}" stroke="{self.t["line"]}"/>'
            + "".join(self.body) + "</svg>\n")


def draw(font, gid):
    d = []
    fn = hb.DrawFuncs()
    fn.set_move_to_func(lambda x, y, _: d.append(f"M{x:.0f} {y:.0f}"))
    fn.set_line_to_func(lambda x, y, _: d.append(f"L{x:.0f} {y:.0f}"))
    fn.set_quadratic_to_func(lambda a, b, x, y, _: d.append(f"Q{a:.0f} {b:.0f} {x:.0f} {y:.0f}"))
    fn.set_cubic_to_func(lambda a, b, c, e, x, y, _: d.append(f"C{a:.0f} {b:.0f} {c:.0f} {e:.0f} {x:.0f} {y:.0f}"))
    fn.set_close_path_func(lambda _: d.append("Z"))
    font.draw_glyph(gid, fn, None)
    return "".join(d)


PALETTE = [("ask my documents", "KnowledgeHub AI", "TypeScript"),
           ("whole car history", "Kilora", "Go"),
           ("quick floating note", "Jotlet", "Swift")]


def palette(s, x, y, w):
    """The portfolio's command palette, searching for each project in turn."""
    seg, dur, rowh = 4, 12, 42
    s.rect(x, y + 5, w, 204, 14, "text", extra='opacity=".05"')
    s.rect(x, y, w, 204, 14, "raised", "strong")
    s.add(f'<g fill="none" stroke="{s.t["faint"]}" stroke-width="2" stroke-linecap="round">'
          f'<circle cx="{x + 25}" cy="{y + 27}" r="6"/><path d="M{x + 29.5} {y + 31.5}l4.500 4.500"/></g>')
    done = []
    for i, (q, _, _) in enumerate(PALETTE):
        a, b = i * seg, (i + 1) * seg
        on = "opacity:1"
        off = "opacity:0"
        fr = [(0, on if i == 0 else off)] + ([(a, on)] if i else []) + [(b, off if i < 2 else on)] + ([(dur, off)] if i < 2 else [])
        c = s.anim(fr, dur, "step-end", on if i == 0 else off)
        s.add(f'<g class="{c}">')
        done.append(s.typed(x + 46, y + 33, q, 17, a + (.25 if i else 0), b - .1, dur, "raised"))
        s.add("</g>")
    s.rect(x + w - 50, y + 15, 34, 24, 6, "hover")
    # IBM Plex Mono's latin subset has no command sign, so it is drawn
    s.add(f'<path transform="translate({x + w - 44} {y + 21.5})" d="M4 4V2.200A1.800 1.800 0 1 0 2.200 4H8.800A1.800 1.800 0 1 0 7 2.200V8.800'
          f'A1.800 1.800 0 1 0 8.800 7H2.200A1.800 1.800 0 1 0 4 8.800Z" fill="none" stroke="{s.t["faint"]}" stroke-width="1.200"/>')
    s.text(x + w - 30, y + 32, "K", 13, "faint", "c")
    s.add(f'<path d="M{x} {y + 54}h{w}" stroke="{s.t["line"]}"/>')
    p = lambda i: f"transform:translateY({i * rowh}px)"
    fr = [(0, p(2)), (done[0], p(2)), (done[0] + .35, p(0)), (done[1], p(0)), (done[1] + .35, p(1)),
          (done[2], p(1)), (done[2] + .35, p(2)), (dur, p(2))]
    c = s.anim(fr, dur, "cubic-bezier(.23,1,.32,1)")
    s.rect(x + 9, y + 65, w - 18, rowh, 9, "hover", extra=f'class="{c}"')
    for i, (_, name, lang) in enumerate(PALETTE):
        yy = y + 65 + i * rowh + 27
        s.text(x + 22, yy, name, 17, "text", "m")
        s.text(x + w - 22, yy, lang, 14, "faint", "c", "end")


ALT = "Hector Torrez, full-stack software engineer"


def hero(t, n):
    s = Svg(846, 300, ALT, t)
    x = s.text(44, 104, "Hector", 62, "text", "m")
    s.text(x + 11, 104, "Torrez", 31, "faint")
    s.text(45, 146, "full-stack software engineer", 21, "text", "m")
    for i, l in enumerate(["I build digital products and tools", "end to end, caring for the details", "that make them feel good to use."]):
        s.text(45, 180 + i * 27, l, 19, "muted")
    palette(s, 482, 48, 320)
    s.save(f"hero-{n}.svg")

    s = Svg(420, 480, ALT, t)
    x = s.text(28, 82, "Hector", 58, "text", "m")
    s.text(x + 10, 82, "Torrez", 29, "faint")
    s.text(29, 122, "full-stack software engineer", 21, "text", "m")
    for i, l in enumerate(["I build digital products and tools end", "to end, caring for the details that", "make them feel good to use."]):
        s.text(29, 155 + i * 27, l, 19, "muted")
    palette(s, 28, 244, 364)
    s.save(f"hero-mobile-{n}.svg")


def knowledgehub(t, n):
    dur, end = 9, 8.4
    s = Svg(846, 230, "A question answered with a citation that points to a highlighted line in a document", t)
    # question
    q = "How long do refunds take?"
    s.rect(44, 40, width(q, 23) + 44, 52, 14, "hover")
    typed = s.typed(66, 74, q, 23, .3, end, dur, "hover", cps=18)
    # answer
    s.add(f'<g class="{s.fade(typed + .5, end, dur)}">')
    x = s.text(46, 138, "Five business days, once the", 23)
    x = s.text(46, 170, "return is approved.", 23)
    s.rect(x + 10, 150, 28, 26, 7, "mark")
    s.text(x + 24, 169, "1", 16, "accent", "c", "middle")
    s.add("</g>")
    # link to the source
    y = 124
    c = s.anim([(0, "stroke-dashoffset:1"), (typed + 1.1, "stroke-dashoffset:1"), (typed + 1.8, "stroke-dashoffset:0"),
                (end, "stroke-dashoffset:0;opacity:1"), (end + .3, "stroke-dashoffset:0;opacity:0"), (dur, "stroke-dashoffset:1;opacity:0")], dur, "ease-in-out")
    s.add(f'<path class="{c}" pathLength="1" stroke-dasharray="1" d="M{x + 42:.0f} 163C{x + 170:.0f} 163 440 {y} 556 {y}" '
          f'fill="none" stroke="{t["accent"]}" stroke-width="2"/>')
    # document
    s.rect(556, 28, 246, 230, 10, "raised", "strong")
    s.text(580, 62, "refund-policy.pdf", 16, "faint", "c")
    c = s.anim([(0, "transform:scaleX(0)"), (typed + 1.7, "transform:scaleX(0)"), (typed + 2.2, "transform:scaleX(1)"),
                (end, "transform:scaleX(1);opacity:1"), (end + .3, "transform:scaleX(1);opacity:0"), (dur, "transform:scaleX(0);opacity:0")],
               dur, "cubic-bezier(.23,1,.32,1)", "transform-box:fill-box;transform-origin:0 50%")
    s.rect(572, 109, 214, 30, 6, "mark", extra=f'class="{c}"')
    s.text(580, 130, "within 5 business days", 18)
    for yy, w in [(84, 190), (98, 150), (154, 198), (170, 176), (186, 192), (202, 120)]:
        s.rect(580, yy, w, 6, 3, "line")
    s.add(f'<path d="M548 229.500H810" stroke="{t["line"]}"/><path d="M548 231H810" stroke="{t["bg"]}"/>')
    s.save(f"knowledgehub-{n}.svg")


def kilora(t, n):
    dur, end = 9, 8.4
    s = Svg(846, 230, "One car's service history, continuing across two workshops and a receipt photo", t)
    y, stops = 116, [(130, "Oil change", "45,000 km", "Workshop A"), (423, "Brake pads", "52,300 km", "Workshop B"),
                     (716, "New battery", "58,100 km", "Receipt photo")]
    s.add(f'<path d="M44 {y}H802" stroke="{t["strong"]}" stroke-width="2" stroke-dasharray="2 7" stroke-linecap="round"/>')
    c = s.anim([(0, "stroke-dashoffset:1"), (.3, "stroke-dashoffset:1"), (4.3, "stroke-dashoffset:0"), (end, "stroke-dashoffset:0;opacity:1"),
                (end + .3, "stroke-dashoffset:0;opacity:0"), (dur, "stroke-dashoffset:1;opacity:0")], dur)
    s.add(f'<path class="{c}" pathLength="1" stroke-dasharray="1" d="M44 {y}H716" stroke="{t["ok"]}" stroke-width="3" stroke-linecap="round"/>')
    for x, what, km, who in stops:
        at = .3 + 4 * (x - 44) / (716 - 44)
        s.add(f'<circle cx="{x}" cy="{y}" r="9" fill="{t["bg"]}" stroke="{t["strong"]}" stroke-width="2"/>')
        s.add(f'<g class="{s.fade(at, end, dur, 0)}"><circle cx="{x}" cy="{y}" r="10" fill="{t["ok"]}"/>'
              f'<path d="M{x - 4} {y}l3 3l5.500-6" fill="none" stroke="{t["bg"]}" stroke-width="2.200" stroke-linecap="round" stroke-linejoin="round"/></g>')
        s.add(f'<g class="{s.fade(at + .1, end, dur)}">')
        s.text(x, y - 34, what, 25, "text", "m", "middle")
        s.text(x, y + 46, km, 20, "muted", "c", "middle")
        s.text(x, y + 74, who, 18, "faint", "r", "middle")
        s.add("</g>")
    s.save(f"kilora-{n}.svg")


def jotlet(t, n):
    dur, end = 9, 8.4
    s = Svg(846, 230, "A small floating note opens over an editor with a keyboard shortcut", t)
    # editor in the background
    for i, (ind, parts) in enumerate([(0, (70, 120, 50)), (1, (110, 180)), (1, (60, 90, 140)), (2, (150, 80)), (2, (90, 60, 110)), (1, (40,)), (0, (30,)), (0, (100, 160))]):
        x = 84 + ind * 28
        s.text(60, 45 + i * 24, str(i + 1), 13, "faint", "c", "end")
        for j, w in enumerate(parts):
            s.rect(x, 36 + i * 24, w, 8, 4, "strong" if j == 0 else "line")
            x += w + 10
    # shortcut
    for i, k in enumerate(["ctrl", "opt", "B"]):
        w, x = (66, 66, 44)[i], (596, 670, 744)[i]
        c = s.anim([(0, "transform:none"), (.5, "transform:none"), (.62, "transform:translateY(3px)"), (.9, "transform:translateY(3px)"),
                    (1.05, "transform:none"), (dur, "transform:none")], dur)
        s.rect(x, 97, w, 42, 9, "strong")
        s.add(f'<g class="{c}">')
        s.rect(x, 93, w, 42, 9, "raised", "strong")
        s.text(x + w / 2, 120, k, 18, "muted", "c", "middle")
        s.add("</g>")
    # note
    hid = "opacity:0;transform:translateY(10px) scale(.97)"
    c = s.anim([(0, hid), (.8, hid), (1.2, "opacity:1;transform:none"), (end, "opacity:1;transform:none"), (end + .3, hid), (dur, hid)],
               dur, "cubic-bezier(.23,1,.32,1)", "transform-box:fill-box;transform-origin:50% 50%")
    s.add(f'<g class="{c}">')
    s.rect(236, 37, 316, 164, 16, "text", extra='opacity=".07"')
    s.rect(236, 31, 316, 164, 16, "amber", "amberline")
    s.text(262, 70, "Before I forget", 22, "text", "m")
    for i, (line, a, blur) in enumerate([("send the invoice", 1.5, 2.8), ("reply to Ana", 2.8, 3.8), ("water the plants", 3.8, 5.1)]):
        y = 104 + i * 32
        s.rect(262, y - 15, 18, 18, 5, None, "amberink", 'stroke-width="1.6"')
        if i < 2:
            s.add(f'<g class="{s.fade(5.4 + i * .7, end, dur, 0)}">')
            s.rect(262, y - 15, 18, 18, 5, "amberink")
            s.add(f'<path d="M267 {y - 6}l3 3l5.500-6" fill="none" stroke="{t["amber"]}" stroke-width="2.200" stroke-linecap="round" stroke-linejoin="round"/></g>')
        s.typed(292, y, line, 20, a, end + .4, dur, "amber", blur=blur)
    s.add("</g>")
    s.save(f"jotlet-{n}.svg")


OUT.mkdir(exist_ok=True)
for name, theme in THEMES.items():
    for art in (hero, knowledgehub, kilora, jotlet):
        art(theme, name)
