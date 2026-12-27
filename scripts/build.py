"""Builds the README artwork in assets/ (light + dark).

    pip install uharfbuzz fonttools brotli
    python scripts/build.py ../portfolio/public/fonts

Text is converted to outlines, so the SVGs look the same everywhere and need no
web fonts. Without animation (prefers-reduced-motion) the first phrase stays visible.
"""
import io
import sys
from pathlib import Path

import uharfbuzz as hb
from fontTools.ttLib import TTFont

FONTS = Path(sys.argv[1])
OUT = Path(__file__).resolve().parent.parent / "assets"

THEMES = {
    "light": dict(text="#191816", faint="#757069"),
    "dark": dict(text="#f2efe9", faint="#8a857c"),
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

    def anim(self, frames, dur, ease="linear", base=""):
        """Returns a class animated through [(seconds, css), ...]."""
        self.n += 1
        c = f"a{self.n}"
        kf = "".join(f"{100 * s / dur:.2f}%{{{css}}}" for s, css in frames)
        self.css.append(f"@keyframes {c}{{{kf}}}.{c}{{animation:{c} {dur}s {ease} infinite}}")
        if base:
            self.base.append(f".{c}{{{base}}}")
        return c

    def save(self, name):
        defs = "".join(f'<path id="{k}" d="{d}"/>' for k, d in self.glyphs.items() if d)
        css = "".join(self.base) + "@media (prefers-reduced-motion:no-preference){" + "".join(self.css) + "}"
        (OUT / name).write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" viewBox="0 0 {self.w} {self.h}" role="img">'
            f"<title>{self.title}</title><style>{css}</style><defs>{defs}</defs>"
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


PHRASES = ["answers that cite their source.", "a memory for every car.", "notes that stay out of the way."]


def hero(t, name):
    s = Svg(846, 150, "Hector Torrez, full-stack software engineer", t)
    x = s.text(0, 62, "Hector", 60, "text", "m")
    s.text(x + 11, 62, "Torrez", 30, "faint")
    x = s.text(1, 120, "I build ", 27, "faint")
    seg, dur = 4, 4 * len(PHRASES)
    below, shown, above = (f"opacity:{o};transform:translateY({y}px)" for o, y in [(0, 7), (1, 0), (0, -7)])
    for i, phrase in enumerate(PHRASES):
        a, b = i * seg, (i + 1) * seg
        frames = [(0, below)] + ([(a, below)] if i else []) + [(a + .6, shown), (b - .5, shown), (b, above)]
        if b < dur:
            frames.append((dur, above))
        c = s.anim(frames, dur, "cubic-bezier(.23,1,.32,1)", "opacity:0" if i else "")
        s.add(f'<g class="{c}">')
        s.text(x, 120, phrase, 27, "text")
        s.add("</g>")
    s.save(f"hero-{name}.svg")


OUT.mkdir(exist_ok=True)
for name, theme in THEMES.items():
    hero(theme, name)
