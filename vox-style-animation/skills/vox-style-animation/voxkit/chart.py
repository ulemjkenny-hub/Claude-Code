"""Charts printed on paper with the story drawn on by hand. Values are plotted exactly; only the ink is rough."""
from __future__ import annotations
import math
import numpy as np
import skia
from . import marks as M
from . import textures as T
from . import type as Y
from .core import Camera, LINEAR, clamp, ease, lerp, paint, prog, step, to_skia
from .stage import H, SAFE, W, Scene, StoryError


def fmt(v, dec, mn):
    s = f"{v:,.{dec}f}"
    return s.replace(",", " ").replace(".", ",") if mn else s


class Chart(Scene):
    """spec: kind 'line'|'bar', title, unit (prefix/suffix), data [[x, y], ...], source (required), highlight x, note {x, text}, y0."""
    corner, U = .55, 2.0

    def build(self):
        s, U, mn = self.s, self.U, self.show["lang"] == "mn"
        if not s.get("source"):
            raise StoryError(f"{s['id']}: a chart needs a 'source'")
        data = [(str(x), float(y)) for x, y in s["data"]]
        if len(data) < 2:
            raise StoryError(f"{s['id']}: a chart needs at least two values")
        self.data, kind = data, s.get("kind", "line")
        ez = self.th["name"] == "ez"
        OX, OY = 150, 100
        pw, ph = W + 2 * OX, H + 2 * OY
        base = T.paper(int(pw * U), int(ph * U), s.get("paper", "white" if not ez else "ez"), self.seed % 9, show_through=False)
        L = Y.Layout()
        wide = Y.width(s.get("prefix", "") + fmt(max(v for _, v in data) * 1.25, 0, mn) + s.get("suffix", ""), "sans-sb", 27)
        x0, x1 = max(210, 200 + wide) + OX, W - 190 + OX  # the axis numbers stay clear of the edge when the camera goes in
        size, ls = Y.fit(s["title"], self.th["head"], x1 - x0, 150, 74, 40, 1.08)
        y = L.para(s["title"], x0, 92 + OY, Y.snug(s["title"], self.th["head"], size, x1 - x0), self.th["head"], size, "#000000", 1.08) + 6
        if s.get("sub"):
            y = L.para(s["sub"], x0, y, x1 - x0, self.th["body"], 37, "#000000", 1.25)
        top, bot = y + 74, H - 232 + OY
        ys = [v for _, v in data]
        lo = 0.0 if kind == "bar" or min(ys) >= 0 and s.get("y0", 0) == 0 else float(s.get("y0", min(ys)))
        lo = min(lo, min(ys))
        if kind == "bar" and min(ys) < 0:
            raise StoryError(f"{s['id']}: negative bars are not supported; use kind 'line'")
        raw = (max(ys) - lo) / 4 or 1
        mag = 10 ** math.floor(math.log10(raw))
        tick = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)
        hi = math.ceil(max(ys) / tick - 1e-9) * tick
        if hi - max(ys) < (hi - lo) * .06:
            hi += tick * .5
        lo = math.floor(lo / tick) * tick
        pre, suf, dec = s.get("prefix", ""), s.get("suffix", ""), int(s.get("decimals", 0))
        tdec = max(0, -math.floor(math.log10(tick) + 1e-9)) if tick < 1 else (1 if tick % 1 else 0)
        py = lambda v: bot - (v - lo) / (hi - lo) * (bot - top)
        v = lo
        while v <= hi + 1e-9:
            if v <= hi:
                L.rule(x0, py(v) - (.6 if v > lo else 1.4), x1 - x0, 1.2 if v > lo else 2.8, "#000000" if v == lo else "#8d8a82")
                tw = Y.width(pre + fmt(v, tdec, mn) + suf, "sans-sb", 27)
                L.para((pre + fmt(v, tdec, mn) + suf).replace(" ", "\u00a0"), x0 - 22 - tw, py(v) - 10, tw + 2, "sans-sb", 27, "#2a2a2a")
            v += tick
        nums = all(q.replace(".", "", 1).isdigit() for q, _ in data) and kind == "line"
        n = len(data)
        if nums:  # true time scale: gaps in the years stay gaps
            a, b = float(data[0][0]), float(data[-1][0])
            px = [x0 + 50 + (float(q) - a) / (b - a) * (x1 - x0 - 120) for q, _ in data]
        else:
            slot = (x1 - x0) / n
            px = [x0 + slot * (i + .5) for i in range(n)]
        every, last = 1, -1e9
        while any(px[i + every] - px[i] < max(Y.width(data[i][0], "sans-sb", 29) + 20, 40) for i in range(0, n - every, every)):
            every += 1
        for i, (q, _) in enumerate(data):
            if i % every == 0 or i == n - 1 and px[i] - last > Y.width(q, "sans-sb", 29) + 20:
                w = Y.width(q, "sans-sb", 29) + 4
                L.para(q.replace(" ", "\u00a0"), px[i] - w / 2, bot + 24, w, "sans-sb", 29, "#1c1c1c", align="center")
                last = px[i]
        self.img = to_skia(Y.print_layout(L, base, U, self.seed, rough=.7))
        self.org, self.pp = (OX, OY), (pw, ph)
        P = [(x - OX, py(v) - OY) for x, (_, v) in zip(px, data)]
        self.P, self.kind, self.bot = P, kind, bot - OY
        t0, self.draw_d = .7, clamp(self.dur * .42, 1.2, 3.4)
        self.t0 = t0
        hl = str(s["highlight"]) if s.get("highlight") is not None else None
        if hl and hl not in [q for q, _ in data]:
            raise StoryError(f"{s['id']}: highlight {hl!r} is not one of the x values")
        self.hl = [q for q, _ in data].index(hl) if hl else n - 1
        pen = self.th["pen"]
        if kind == "line":
            seg = [np.linspace(P[i], P[i + 1], max(4, int(abs(P[i + 1][0] - P[i][0]) / 6)))[:-1] for i in range(n - 1)] + [np.array([P[-1]])]
            self.line = M._pen(np.concatenate(seg), 7.5, pen, self.seed, U, self.draw_d)
            self.sfx(t0, "pen", self.draw_d, .9)
        else:
            self.bars, bw = [], min(150, (x1 - x0) / n * .62)
            for i, (x, y_) in enumerate(P):
                h = self.bot - y_
                img = T.paper(int(bw * U), max(int(h * U), 2), "white", 3, show_through=False)
                ink = np.array([.055, .055, .06] if i != self.hl else np.array(M.rgb(M.color(pen))) / 255, np.float32)
                cov = np.ones(img.shape[:2], np.float32)
                self.bars.append((to_skia(Y.printed(cov, img, np.broadcast_to(ink, img.shape).astype(np.float32), (self.seed, i), U, rough=0, soft=0, wear=.55, grain=.2)), x, y_, bw))
                self.sfx(t0 + self.draw_d * i / n, "paper", .25, .45, (x - 960) / 1000)
        # value labels: the highlighted point always, bars all of them
        self.labels = []
        for i in (range(n) if kind == "bar" and n <= 8 else sorted({self.hl, 0} if s.get("first", True) else {self.hl})):
            big = i == self.hl
            txt = pre + fmt(data[i][1], dec, mn) + suf
            sz = 58 if big else 34
            w = Y.width(txt, self.th["num"], sz)
            lx = P[i][0] - w / 2
            ly = P[i][1] - (26 if kind == "bar" else 34)
            if kind == "line" and i == n - 1:
                lx = min(lx, W - SAFE - 70 - w)
            at = t0 + (self.draw_d * (i / max(n - 1, 1)) if kind == "line" else self.draw_d * i / n + .4)
            self.labels.append((txt, lx, ly, sz, at, "#141414" if not big or kind == "bar" and ez else M.color(pen)))
        self.note = None
        end = t0 + self.draw_d
        if s.get("note"):
            nt = s["note"]
            i = [q for q, _ in data].index(str(nt["x"]))
            nx, ny = P[i]
            side = nt.get("side", "left" if nx > W * .6 else "right")
            hand = "hand" if not ez else "sans-b"
            sz = 46 if not ez else 32
            lines = [" ".join(q) for q in Y.wrap(nt["text"], hand, sz, 430)]
            bw_ = 430  # balance the lines: no lonely last word
            while len(tryl := Y.wrap(nt["text"], hand, sz, bw_ - 12)) == len(lines) and bw_ > 120 and max(Y.width(" ".join(q), hand, sz) for q in tryl) <= bw_ - 12:
                bw_, lines = bw_ - 12, [" ".join(q) for q in tryl]
            at = max(end + .15, self.cue(nt.get("cue"), 0) or 0)
            wmax = max(Y.width(q, hand, sz) for q in lines)
            nlab = 26 + (58 if i == self.hl else 34) + 6 if kind == "bar" else 0  # over a bar, start above its number
            ny -= nlab
            busy = [(min(a[0], b[0]), min(a[1], b[1]), a, b) for a, b in zip(P, P[1:])] if kind == "line" else []

            def place(sx, up, L_, rise):
                src = (nx + sx * L_, ny - rise if up else ny + rise)
                tx = src[0] + (14 if sx > 0 else -14 - wmax)
                ty = src[1] - (len(lines) - 1) * sz - 4 if up else src[1] + sz * .8
                r = (tx - 16, ty - sz, tx + wmax + 16, ty + (len(lines) - 1) * sz + sz * .4)
                if r[0] < SAFE or r[2] > W - SAFE or r[1] < top - OY - 40 or r[3] > bot - OY - 8:
                    return None
                for _, _, a, b in busy:  # the words never touch the line they explain
                    for f in np.linspace(0, 1, 40):
                        x, y = lerp(a[0], b[0], f), lerp(a[1], b[1], f)
                        if r[0] < x < r[2] and r[1] - 12 < y < r[3] + 12:
                            return None
                if kind == "bar" and any(r[0] < x + bw / 2 + 12 and r[2] > x - bw / 2 - 12 and r[3] > y - 12 for x, y in P):
                    return None
                for _, lx, ly, z, _, _ in self.labels:
                    if r[0] < lx + z * 2.4 and r[2] > lx and r[1] < ly + 8 and r[3] > ly - z:
                        return None
                return src, tx, ty
            s0 = -1 if side == "left" else 1
            got = None
            for up in ([nt["up"]] if "up" in nt else [True] if kind == "bar" else [True, False]):
                for sx in (s0, -s0) if "side" not in nt else (s0,):
                    for rise in (140, 190, 250, 320, 390, 110) if kind == "line" else (110, 80, 50, 24, 0):
                        for L_ in ([nt["len"]] if "len" in nt else [170, 120, 80, 230, 300]):
                            got = got or (*(place(sx, up, L_, rise) or ()), sx, up) if not got or len(got) < 5 else got
                            got = got if got and len(got) == 5 else None
            if not got:
                raise Y.FitError(f"{s['id']}: no free spot for the note {nt['text']!r}; shorten it")
            src, tx, ty, sx, up = got
            tip = (nx + sx * 14, ny - 16 if up else ny + 18)
            ar = M.arrow(*src, *tip, seed=self.seed, col=self.th["pen2"], bend=.16 * sx, head=26, wid=5)
            self.marks.append((ar, at))
            self.sfx(at, "pen", .5, .8)
            self.note = (lines, tx, ty, sz, hand, at + .35, M.color(self.th["pen2"]))
        hx, hy = P[self.hl]
        self.cam = Camera(W, H, [(0, W / 2, H / 2, 1.0, 0), (max(end - .3, 1), W / 2, H / 2, 1.015, 0), (min(end + .5, self.dur - .1), lerp(W / 2, hx, .05), lerp(H / 2, hy, .06), 1.05, 0)], .004, seed=self.seed % 7)
        if end > self.dur - .6:
            raise StoryError(f"{s['id']}: the scene is too short ({self.dur:.1f}s) for its chart; give it a longer line or 'dur'")

    def draw(self, c, t):
        c.clear(skia.ColorBLACK)
        self.cam.apply(c, t)
        c.save()
        c.translate(-self.org[0], -self.org[1])
        c.drawImageRect(self.img, skia.Rect.MakeWH(*self.pp), LINEAR)
        c.restore()
        q = step(t)
        if self.kind == "line":
            self.line.draw(c, prog(t, self.t0, self.draw_d, "inout") * .4 + prog(t, self.t0, self.draw_d, "linear") * .6)
        else:
            n = len(self.bars)
            for i, (im, x, y, bw) in enumerate(self.bars):
                k = prog(q, self.t0 + self.draw_d * i / n, .5, "out")
                if k > 0:
                    h = (self.bot - y)
                    c.save()
                    c.clipRect(skia.Rect.MakeLTRB(x - bw, self.bot - h * k, x + bw, self.bot + 1))
                    c.drawImageRect(im, skia.Rect.MakeLTRB(x - bw / 2, y, x + bw / 2, self.bot), LINEAR, skia.Paint(BlendMode=skia.BlendMode.kMultiply))
                    c.restore()
        for txt, x, y, sz, at, colr in self.labels:
            if q >= at:
                k = prog(q, at, .25, "back")
                c.save()
                c.translate(x, y)
                c.scale(lerp(1.15, 1, k), lerp(1.15, 1, k))
                Y.draw_text(c, txt, 0, 0, self.th["num"], sz, paint(colr, .97))
                c.restore()
        if self.kind == "line":
            k = prog(q, self.t0 + self.draw_d * self.hl / max(len(self.P) - 1, 1), .2, "back")
            if k > 0:
                c.drawCircle(*self.P[self.hl], 11 * k, paint(M.color(self.th["pen"])))
        self.draw_marks(c, t)
        if self.note:
            lines, x, y, sz, f, at, colr = self.note
            n = int(prog(q, at, .8, "linear") * sum(map(len, lines)))
            for i, l in enumerate(lines):
                if n > 0:
                    Y.draw_text(c, l[:n], x, y + i * sz, f, sz, paint(colr, .95))
                n -= len(l)
