"""Type: shaping with kerning, paragraph layout with word positions, and the five-step printed-ink treatment."""
from __future__ import annotations
import re
from dataclasses import dataclass, field
from functools import lru_cache
import cv2
import numpy as np
import skia
import uharfbuzz as hb
from .core import ROOT, blur, clamp, paint, render_rgba, rgb, smooth
from .textures import fibres, noise

FONTS = {
    "serif-bi": "Serif-BoldItalic", "serif-i": "Serif-Italic", "serif": "Serif-Regular", "serif-b": "Serif-Bold",
    "cond": "Condensed-Bold", "cond-m": "Condensed-Medium", "sans-blk": "Sans-Black", "sans-b": "Sans-Bold",
    "sans-sb": "Sans-SemiBold", "sans": "Sans-Regular", "black": "Blackletter", "mast": "Masthead",
    "type": "Typewriter", "hand": "Hand", "icon": "Icons", "ez-blk": "EZ-Black", "ez-m": "EZ-Medium",
}


class FitError(ValueError):
    """Text does not fit or a glyph is missing. Fix the copy or the size; never ship an overflow."""


@lru_cache(None)
def _face(name):
    p = ROOT / "assets" / "fonts" / f"{FONTS[name]}.ttf"
    blob = hb.Blob.from_file_path(str(p))
    face = hb.Face(blob)
    return skia.Typeface.MakeFromFile(str(p)), hb.Font(face), face.upem


def font(name, size):
    f = skia.Font(_face(name)[0], size)
    f.setSubpixel(True)
    f.setHinting(skia.FontHinting.kNone)
    f.setEdging(skia.Font.Edging.kAntiAlias)
    return f


@lru_cache(8192)
def shape(text, name, size, track=0.0):
    """-> (glyph ids, x positions, advance width). Raises on a missing glyph instead of drawing a box."""
    _, hf, upem = _face(name)
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(hf, buf, {"kern": True, "liga": track == 0})
    k, x, ids, xs = size / upem, 0.0, [], []
    for i, p in zip(buf.glyph_infos, buf.glyph_positions):
        if i.codepoint == 0:
            raise FitError(f"font '{name}' has no glyph for {text[i.cluster]!r} in {text!r}")
        ids.append(i.codepoint)
        xs.append(x + p.x_offset * k)
        x += p.x_advance * k + track * size
    return tuple(ids), tuple(xs), x - (track * size if ids else 0)


def width(text, name, size, track=0.0):
    return shape(text, name, size, track)[2]


def draw_text(c, text, x, y, name, size, p, track=0.0, align="left"):
    """y is the baseline. Returns the width."""
    ids, xs, w = shape(text, name, size, track)
    x -= {"left": 0, "center": w / 2, "right": w}[align]
    if ids:
        b = skia.TextBlobBuilder()
        b.allocRunPosH(font(name, size), list(ids), list(xs), 0)
        c.drawTextBlob(b.make(), x, y, p)
    return w


def metrics(name, size):
    m = font(name, size).getMetrics()
    cap = m.fCapHeight or size * .7
    return -m.fAscent, m.fDescent, cap


def wrap(text, name, size, maxw, track=0.0):
    out = []
    for para in str(text).split("\n"):
        line = []
        for w in para.split():
            if line and width(" ".join(line + [w]), name, size, track) > maxw:
                out.append(line)
                line = []
            line.append(w)
        out.append(line)
    return out


def fit(text, name, maxw, maxh, hi, lo=24, lead=1.1, track=0.0):
    """Largest size whose wrapped lines fit the box: -> (size, lines)."""
    s = hi
    while s >= lo:
        ls = wrap(text, name, s, maxw, track)
        if len(ls) * s * lead <= maxh and max((width(" ".join(l), name, s, track) for l in ls), default=0) <= maxw:
            return s, ls
        s *= .96
    raise FitError(f"cannot fit {text!r} in {maxw:.0f}x{maxh:.0f} at {lo} px or larger: shorten it")


def snug(text, name, size, maxw, track=0.0):
    """Narrowest width that keeps the same number of lines: balanced headlines, no lonely last word."""
    n, w = len(wrap(text, name, size, maxw, track)), maxw
    if n == 1:
        return maxw
    while w > maxw * .5:
        ls = wrap(text, name, size, w * .98, track)
        if len(ls) > n or max(width(" ".join(l), name, size, track) for l in ls) > w * .98:
            break
        w *= .98
    return w + 1


@dataclass
class Word:
    text: str
    x: float
    y: float  # baseline
    w: float
    size: float
    font: str
    color: str
    track: float = 0.0


@dataclass
class Layout:
    """Words with positions, so a phrase can be found again and highlighted, circled or zoomed to."""
    words: list = field(default_factory=list)
    rules: list = field(default_factory=list)  # (x, y, w, h, colour)

    def para(self, text, x, y, w, name, size, color="#000000", lead=1.28, align="left", track=0.0, indent=0, maxh=None):
        """Lay out text from top y. Returns the y below the last line."""
        asc, desc, cap = metrics(name, size)
        space, base, first = width("a a", name, size, track) - 2 * width("a", name, size, track), y + cap, True
        for para in str(text).split("\n"):
            toks, line, lines = para.split(), [], []
            off = indent
            cur = off
            for t in toks:
                tw = width(t, name, size, track)
                if tw > w:
                    raise FitError(f"word {t!r} is wider ({tw:.0f}) than its column ({w:.0f}) at {size:.0f} px")
                if line and cur + tw > w + .5:
                    lines.append((line, off))
                    line, off, cur = [], 0, 0
                line.append((t, tw))
                cur += tw + space
            lines.append((line, off))
            if align == "justify" and any((w - sum(a[1] for a in ln) - space * (len(ln) - 1)) / max(len(ln) - 1, 1) > size * .5 for ln, _ in lines[:-1]):
                align = "left"  # rivers of white look typed, not typeset
            for n, (ln, off) in enumerate(lines):
                tot = sum(a[1] for a in ln) + space * (len(ln) - 1) + off
                gap, x0 = space, x + off
                if align == "justify" and n < len(lines) - 1 and len(ln) > 1:
                    gap += (w - tot) / (len(ln) - 1)
                elif align == "center":
                    x0 = x + (w - tot) / 2
                elif align == "right":
                    x0 = x + w - tot
                for t, tw in ln:
                    self.words.append(Word(t, x0, base, tw, size, name, color, track))
                    x0 += tw + gap
                base += size * lead
        return base - size * lead + desc + size * (lead - 1) * .6

    def rule(self, x, y, w, h, color="#000000"):
        self.rules.append((x, y, w, h, color))

    def find(self, phrase, nth=0):
        """Boxes (x0, y0, x1, y1), one per line, tightly around the phrase. Matching ignores case and punctuation."""
        norm = lambda s: re.sub(r"[^\w%₮$€£¥]+", "", s.lower())
        want = [norm(p) for p in phrase.split() if norm(p)]
        toks = [(norm(w.text), w) for w in self.words if norm(w.text)]
        hits = [i for i in range(len(toks) - len(want) + 1) if all(toks[i + j][0] == want[j] for j in range(len(want)))]
        if not hits:  # allow a phrase that starts or ends inside a word, such as 5% in (5%)
            hits = [i for i in range(len(toks) - len(want) + 1) if all(want[j] in toks[i + j][0] for j in range(len(want)))]
        if len(hits) <= nth:
            raise KeyError(f"phrase not found on the page: {phrase!r}")
        ws, boxes, cur = [t[1] for t in toks[hits[nth]:hits[nth] + len(want)]], [], []
        for w in ws:
            if cur and (abs(w.y - cur[-1].y) > w.size * .4 or w.x < cur[-1].x):
                boxes.append(cur)
                cur = []
            cur.append(w)
        boxes.append(cur)
        return [(b[0].x, b[0].y - metrics(b[0].font, b[0].size)[2] * 1.12, b[-1].x + b[-1].w, b[0].y + b[0].size * .20) for b in boxes]

    def draw(self, c, scale=1.0, dx=0, dy=0, only=None):
        for x, y, w, h, col in self.rules:
            c.drawRect(skia.Rect.MakeXYWH((x + dx) * scale, (y + dy) * scale, w * scale, h * scale), paint(col))
        for w in self.words:
            if only is None or only(w):
                draw_text(c, w.text, (w.x + dx) * scale, (w.y + dy) * scale, w.font, w.size * scale, paint(w.color), w.track)


# ---------------------------------------------------------------- the printed look
def printed(cov, base, ink=None, seed=0, unit=1.0, rough=1.0, soft=.55, black=.98, grain=.15, fib=.55, wear=.35):
    """Put ink on paper.
    cov   HxW ink coverage 0..1 (razor-sharp digital text)
    base  HxWx3 paper already textured
    ink   HxWx3 ink colour, or None for black
    unit  px per 1080p px, so the treatment looks the same at every bake size
    Steps: 1 rough edges, 2 very slight blur, 3 black at 98%, 4 about 15% of the paper grain in the ink, 5 paper fibres in the ink."""
    h, w = cov.shape
    m = cov.astype(np.float32)
    if rough:  # 1
        a = .75 * rough * unit
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        c = max(2.2, 3.2 * unit)
        m = cv2.remap(m, xx + (noise(w, h, c, (seed, 1), 2) - .5) * 2 * a, yy + (noise(w, h, c, (seed, 2), 2) - .5) * 2 * a, cv2.INTER_LINEAR)
        m = smooth(blur(m, .5 * unit) + (noise(w, h, max(2, 2.4 * unit), (seed, 3), 1) - .5) * .42 * rough, .30, .70)
    m = blur(m, soft * unit)  # 2
    L = base.mean(2)
    g = (L - blur(L, 9 * unit))
    g = np.clip(.5 + g / (g.std() * 5 + 1e-6), 0, 1)  # the same paper, as a 0..1 grain map
    mott = noise(w, h, 26 * unit, (seed, 4), 3)
    show = grain * 2 * g * (.45 + 1.1 * mott)  # 4
    n = int(w * h / (900 * unit * unit))
    fb = fibres(w, h, n, (seed, 5), 22 * unit, .75 * unit) * fib * smooth(mott, .35, .75) * .5  # 5
    spots = smooth(noise(w, h, 3.2 * unit, (seed, 6), 1), .90, .985) * wear * smooth(noise(w, h, 70 * unit, (seed, 7), 2), .45, .7)
    thru = np.clip(show + fb + spots, 0, .85)
    col = np.zeros_like(base) + .012 if ink is None else ink
    k = (m * black * (1 - thru))[..., None]  # 3
    # multiply keeps the paper texture alive inside coloured ink as well
    return base * (1 - k) + (base * .10 + col * .90) * k if ink is not None else base * (1 - k) + col * k


def print_layout(lay, base, unit=2.0, seed=0, **kw):
    """Bake a Layout (in 1080p px) on a paper array of size unit x layout size."""
    h, w = base.shape[:2]
    im = render_rgba(w, h, lambda c: lay.draw(c, unit))
    cov = im[..., 3]
    dark = all(sum(rgb(x.color)) < 90 for x in lay.words)
    ink = None
    if not dark:
        rgbm = im[..., :3] * cov[..., None]
        s = 3 * unit
        ink = cv2.GaussianBlur(rgbm, (0, 0), s) / np.maximum(cv2.GaussianBlur(cov, (0, 0), s), 1e-3)[..., None]
        hard = cov > .5
        ink[hard] = im[..., :3][hard]
    return printed(cov, base, ink, seed, unit, **kw)
