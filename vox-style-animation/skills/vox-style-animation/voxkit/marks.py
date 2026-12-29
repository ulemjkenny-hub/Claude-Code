"""Marker strokes, pen circles, arrows, underlines, boxes, handwriting. No two are ever the same."""
from __future__ import annotations
import math
import cv2
import numpy as np
import skia
from .core import blur, clamp, hsh, lerp, paint, render_rgba, rgb, smooth, step, to_skia, LINEAR
from .textures import noise, rng

PEN = {"red": "#d2281e", "blue": "#3b3fc4", "teal": "#0f8a86", "black": "#1b1b1f", "yellow": "#ffee3d", "white": "#f4f1e8"}


def color(name):
    return PEN.get(name, name)


class Mark:
    """A baked mark: texture + the path the hand took, so it is revealed the way it was drawn."""

    def __init__(self, tex, x, y, pts, reach, unit, blend, dur, sound):
        self.im, self.x, self.y, self.pts, self.reach, self.unit, self.blend, self.dur, self.sound = to_skia(tex), x, y, pts, reach, unit, blend, dur, sound
        d = np.hypot(*np.diff(pts, axis=0).T)
        self.cum = np.concatenate([[0], np.cumsum(d)])

    def draw(self, c, k, alpha=1.0):
        """k 0..1 = how much is drawn. Coordinates are the page's own."""
        if k <= 0 or alpha <= 0:
            return
        r = skia.Rect.MakeXYWH(self.x, self.y, self.im.width() / self.unit, self.im.height() / self.unit)
        p = skia.Paint(BlendMode=self.blend, Alphaf=clamp(alpha))
        if k >= 1:
            c.drawImageRect(self.im, r, LINEAR, p)
            return
        c.saveLayer(r, p)
        c.drawImageRect(self.im, r, LINEAR)
        L = self.cum[-1] * k
        n = int(np.searchsorted(self.cum, L))
        path = skia.Path()
        path.moveTo(*map(float, self.pts[0]))
        for q in self.pts[1:n]:
            path.lineTo(*map(float, q))
        if 0 < n < len(self.pts):
            f = (L - self.cum[n - 1]) / max(self.cum[n] - self.cum[n - 1], 1e-6)
            path.lineTo(*map(float, self.pts[n - 1] * (1 - f) + self.pts[n] * f))
        q = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=self.reach, StrokeCap=skia.Paint.kRound_Cap, StrokeJoin=skia.Paint.kRound_Join)
        c.saveLayer(r, skia.Paint(BlendMode=skia.BlendMode.kDstIn))
        c.drawPath(path, q)
        c.restore()
        c.restore()


def highlighter(x0, y0, x1, y1, seed=0, col="yellow", unit=2.0, low=False):
    """Broad marker over a text box. Varies tilt, bow, opacity, end shape and bristle streaks every time.
    low=True is the screen version: 30% shorter than the line and sitting low on it."""
    r = rng("hl", seed)
    if low:
        y0 = y0 + (y1 - y0) * .30
    pad = (y1 - y0) * .5
    X, Y = x0 - pad * 1.6, y0 - pad
    W, H = int((x1 - x0 + pad * 3.2) * unit), int((y1 - y0 + pad * 2) * unit)
    L, hh = (x1 - x0) * unit, (y1 - y0) * unit
    tilt = clamp(r.normal(0, .9), -2.2, 2.2) * min(1, 420 / max(x1 - x0, 1))
    bow = r.uniform(-.09, .09) * hh * min(1, L / (hh * 6))
    op = r.uniform(.84, .97)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    s0, s1 = pad * 1.6 * unit - r.uniform(.10, .34) * hh, pad * 1.6 * unit + L + r.uniform(.10, .40) * hh
    u = (xx - s0) / (s1 - s0)
    mid = pad * unit + hh / 2 + math.tan(math.radians(tilt)) * (xx - W / 2) + bow * (1 - (2 * u - 1) ** 2)
    v = (yy - mid) / (hh * r.uniform(.49, .55))  # -1..1 across the nib
    edge_n = (noise(W, H, 34 * unit, (seed, 1), 3, stretch=(3, .5)) - .5) * .20
    slant = r.uniform(-.16, .16) * hh
    end_n = (noise(W, H, 9 * unit, (seed, 2), 3, stretch=(3.0, .5)) - .5) * hh * .42
    a = 1 - smooth(np.abs(v) + edge_n, .90, 1.02)
    xs = xx + slant * v + end_n
    a *= smooth(xs, s0 - 1.5 * unit, s0 + 1.5 * unit) * (1 - smooth(xs, s1 - 1.5 * unit, s1 + 1.5 * unit))
    streak = noise(W, H, 3.2 * unit, (seed, 3), 2, stretch=(60, 1))
    dry = smooth(u, r.uniform(.62, .80), 1.05)  # the marker runs dry towards the end
    a *= 1 - smooth(streak, .58 - .22 * dry.astype(np.float32), .86) * (.16 + .62 * dry)
    a *= .90 + .20 * (noise(W, H, 40 * unit, (seed, 4), 3) - .5)
    pool = np.exp(-((np.abs(v) - .90) / .10) ** 2) * .10 + np.exp(-((xx - s0) / (hh * .16)) ** 2) * .12  # ink pools at the rim and where it lands
    a = np.clip(a * (1 + pool), 0, 1) * op
    c = np.array(rgb(color(col)), np.float32) / 255
    tex = np.dstack([np.broadcast_to(c, (H, W, 3)) * (1 - pool[..., None] * .5 * np.array([.4, .6, 1])), blur(a.astype(np.float32), .4 * unit)])
    t = np.linspace(0, 1, 24)
    pts = np.stack([X + (s0 + (s1 - s0) * t) / unit, Y + (pad * unit + hh / 2 + math.tan(math.radians(tilt)) * (s0 + (s1 - s0) * t - W / 2) + bow * (1 - (2 * t - 1) ** 2)) / unit], 1)
    pts[0, 0] -= pad * .5
    pts[-1, 0] += pad * .6
    return Mark(tex, X, Y, pts, (y1 - y0) * 1.9, unit, skia.BlendMode.kMultiply, clamp((x1 - x0) / 1100, .28, .75), "marker")


def pen_tex(pts, wid, col, seed, unit, pad):
    """Render a hand-drawn line: pressure varies, edges are rough, the ball skips here and there."""
    x0, y0 = pts.min(0) - pad
    x1, y1 = pts.max(0) + pad
    W, H = int((x1 - x0) * unit) + 1, int((y1 - y0) * unit) + 1
    n = len(pts)
    pr = np.interp(np.arange(n), np.linspace(0, n - 1, 14), rng("pr", seed).uniform(.78, 1.18, 14))
    pr *= np.interp(np.arange(n) / max(n - 1, 1), [0, .03, .93, 1], [.7, 1, 1, .45])

    def d(c):
        p = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeCap=skia.Paint.kRound_Cap)
        for i in range(n - 1):
            p.setStrokeWidth(float(wid * pr[i] * unit))
            c.drawLine(*[float(v) for v in ((pts[i] - (x0, y0)) * unit)], *[float(v) for v in ((pts[i + 1] - (x0, y0)) * unit)], p)
    a = render_rgba(W, H, d)[..., 3]
    a = smooth(blur(a, .45 * unit) + (noise(W, H, 2.4 * unit, (seed, 1), 2) - .5) * .5, .32, .68)
    a *= 1 - smooth(noise(W, H, 2.6 * unit, (seed, 2), 1), .70, .92) * .55 * smooth(noise(W, H, 50 * unit, (seed, 3), 2), .40, .7)
    a *= .90 + .12 * noise(W, H, 16 * unit, (seed, 4), 2)
    tex = np.dstack([np.broadcast_to(np.array(rgb(color(col)), np.float32) / 255, (H, W, 3)), np.clip(blur(a.astype(np.float32), .35 * unit), 0, 1) * .95])
    return tex, x0, y0


def _pen(pts, wid, col, seed, unit, dur):
    pts = np.asarray(pts, np.float64)
    tex, x, y = pen_tex(pts, wid, col, seed, unit, wid * 2 + 4)
    light = sum(rgb(color(col))) > 500
    return Mark(tex, x, y, pts, wid * 3.2, unit, skia.BlendMode.kSrcOver if light else skia.BlendMode.kMultiply, dur, "pen")


def _wobble(n, seed, amp, waves=5):
    r, t = rng("wob", seed), np.linspace(0, 1, n)
    return sum(r.normal(0, amp / (k + 1)) * np.sin(2 * np.pi * (k + 1) * t * waves / 5 + r.uniform(0, 6.28)) for k in range(waves))


def circle(x0, y0, x1, y1, seed=0, col="red", wid=5.0, unit=2.0, pad=(.0, .0)):
    """Hand-drawn ring: starts upper left, overshoots its own start, never closes neatly."""
    r = rng("cir", seed)
    h = y1 - y0
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    rx, ry = (x1 - x0) / 2 * 1.07 + h * .34 + pad[0], h * .5 * 1.22 + h * .20 + pad[1]
    n = 150
    a0 = math.radians(r.uniform(205, 240))
    a = a0 + np.linspace(0, 2 * np.pi * r.uniform(1.05, 1.12), n)
    grow = np.linspace(r.uniform(.95, 1.0), r.uniform(1.04, 1.11), n)
    p = 2.35  # slightly squarer than an ellipse, as hands draw round words
    ca, sa = np.cos(a), np.sin(a)
    X = np.sign(ca) * np.abs(ca) ** (2 / p) * rx * grow + _wobble(n, (seed, 1), h * .035)
    Y = np.sign(sa) * np.abs(sa) ** (2 / p) * ry * grow + _wobble(n, (seed, 2), h * .035)
    t = math.radians(r.uniform(-3.2, 2.3))
    pts = np.stack([cx + X * math.cos(t) - Y * math.sin(t), cy + X * math.sin(t) + Y * math.cos(t)], 1)
    return _pen(pts, wid, col, seed, unit, clamp((rx + ry) / 700, .45, .9))


def underline(x0, y0, x1, y1, seed=0, col="red", wid=5.0, unit=2.0, double=False):
    n, r = 60, rng("und", seed)
    y = y1 + (y1 - y0) * .10
    t = np.linspace(0, 1, n)
    a = np.stack([x0 - 6 + (x1 - x0 + 14) * t, y + _wobble(n, seed, 2.2) + r.uniform(-4, 4) * t + r.uniform(-5, 5) * 4 * t * (1 - t)], 1)
    if double:
        b = a[::-1] + (0, wid * 2.6 + 4 + r.uniform(-2, 2))
        a = np.concatenate([a, b[2:]])
    return _pen(a, wid, col, seed, unit, clamp((x1 - x0) / 900, .3, .7) * (1.6 if double else 1))


def strike(x0, y0, x1, y1, seed=0, col="red", wid=6.0, unit=2.0):
    m = (y1 - y0) * .55
    return underline(x0, y0 - m, x1, y1 - m, seed, col, wid, unit)


def box(x0, y0, x1, y1, seed=0, col="red", wid=5.0, unit=2.0):
    g, r = (y1 - y0) * .16 + 8, rng("box", seed)
    j = lambda: r.uniform(-g * .3, g * .3)
    cs = [(x0 - g + j(), y0 - g + j()), (x1 + g + j(), y0 - g + j()), (x1 + g + j(), y1 + g + j()), (x0 - g + j(), y1 + g + j()), (x0 - g * 1.1 + j(), y0 - g * 1.5)]
    pts = np.concatenate([np.linspace(a, b, 36) for a, b in zip(cs, cs[1:])])
    pts += np.stack([_wobble(len(pts), (seed, 1), 1.8, 9), _wobble(len(pts), (seed, 2), 1.8, 9)], 1)
    return _pen(pts, wid, col, seed, unit, .9)


def arrow(x0, y0, x1, y1, seed=0, col="red", wid=6.0, unit=2.0, bend=.22, head=34):
    """From (x0, y0) to the tip (x1, y1): one shaft, then two flicks for the head."""
    r = rng("arr", seed)
    a, b = np.array([x0, y0], float), np.array([x1, y1], float)
    d = b - a
    nrm = np.array([-d[1], d[0]])
    m = (a + b) / 2 + nrm * bend * (1 if bend and hsh(seed) >= 0 else 1)
    t = np.linspace(0, 1, 70)[:, None]
    p = (1 - t) ** 2 * a + 2 * t * (1 - t) * m + t ** 2 * b
    p += np.stack([_wobble(70, (seed, 1), 1.6), _wobble(70, (seed, 2), 1.6)], 1)
    p[-1] = b
    ang = math.atan2(*(p[-1] - p[-8])[::-1])
    q = lambda s: b - np.array([math.cos(ang + s), math.sin(ang + s)]) * head * r.uniform(.9, 1.15)
    h1, h2 = q(.55 + r.uniform(-.06, .1)), q(-.55 + r.uniform(-.1, .06))
    pts = np.concatenate([p, np.linspace(b, h1, 14), np.linspace(h1, b, 8), np.linspace(b, h2, 14)])
    return _pen(pts, wid, col, seed, unit, clamp(np.hypot(*d) / 700, .4, .9))


def make(kind, box_, seed, col=None, unit=2.0, **kw):
    f = {"highlight": highlighter, "circle": circle, "underline": underline, "box": box, "strike": strike}[kind]
    return f(*box_, seed=seed, col=col or ("yellow" if kind == "highlight" else "red"), unit=unit, **kw)
