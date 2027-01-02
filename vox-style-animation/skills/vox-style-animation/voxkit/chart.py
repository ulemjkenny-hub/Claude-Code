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
    """spec: kind 'line'|'bar', title, unit (prefix/suffix), data [[x, y], ...] or series [{name, data, color, cue}], source (required), highlight x, note {x, text}, ring {x, cue}, y0,
    follow true (the camera rides the line, then shows the whole), band {from, to, label, cue} (a shaded period), bench {y, label, cue} (a line to beat)."""
    corner, U = .55, 2.0

    def build(self):
        s, U, mn = self.s, self.U, self.show["lang"] == "mn"
        if not s.get("source"):
            raise StoryError(f"{s['id']}: a chart needs a 'source'")
        kind, ser = s.get("kind", "line"), s.get("series")
        if bool(ser) == bool(s.get("data")):
            raise StoryError(f"{s['id']}: give a chart either 'data' (one line or bars) or 'series' (two or three lines)")
        if ser:
            if kind != "line" or not 2 <= len(ser) <= 3 or any(not q.get("name") or len(q.get("data", [])) < 2 for q in ser):
                raise StoryError(f"{s['id']}: 'series' takes two or three lines, each with a 'name' and at least two values")
            if s.get("note") or s.get("highlight") is not None:
                raise StoryError(f"{s['id']}: 'note' and 'highlight' belong to a single line; with 'series' use 'ring'")
            at_x = {}
            for q in ser:
                for x, y in q["data"]:
                    at_x.setdefault(float(x), []).append(float(y))
            data = [(f"{x:g}", max(at_x[x])) for x in sorted(at_x)]
        else:
            data = [(str(x), float(y)) for x, y in s["data"]]
        if len(data) < 2:
            raise StoryError(f"{s['id']}: a chart needs at least two values")
        self.data = data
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
        ys = [v for _, v in data] if not ser else [float(y) for q in ser for _, y in q["data"]]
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
        tdec = next(d for d in range(9) if abs(round(tick, d) - tick) < 1e-9)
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
        every = 1
        while any(px[i + every] - px[i] < max(Y.width(data[i][0], "sans-sb", 29) + 20, 40) for i in range(0, n - every, every)):
            every += 1
        show = {i for i in range(n) if (n - 1 - i) % every == 0}
        yrs = [int(q) if q.isdigit() else None for q, _ in data]
        if every > 1 and None not in yrs and all(b - a == 1 for a, b in zip(yrs, yrs[1:])):  # a run of years: round ones, plus both ends
            every = next(e for e in (2, 5, 10, 20, 25, 50, 100) if e >= every)
            gap = Y.width("2000", "sans-sb", 29) + 20
            show = {0, n - 1} | {i for i, y_ in enumerate(yrs) if y_ % every == 0 and px[i] - px[0] > gap and px[-1] - px[i] > gap}
        for i, (q, _) in enumerate(data):
            if i in show:
                w = Y.width(q, "sans-sb", 29) + 4
                L.para(q.replace(" ", "\u00a0"), px[i] - w / 2, bot + 24, w, "sans-sb", 29, "#1c1c1c", align="center")
        self.img = to_skia(Y.print_layout(L, base, U, self.seed, rough=.7))
        self.org, self.pp = (OX, OY), (pw, ph)
        P = [(x - OX, py(v) - OY) for x, (_, v) in zip(px, data)]
        self.P, self.kind, self.bot = P, kind, bot - OY
        self.note, self.labels, self.lines = None, [], []
        self.extra, self.xy_ = [], (x0 - OX, x1 - OX, top - OY, bot - OY)
        end_ = self._band_bench(s, P, py, OY)
        if ser:
            if s.get("follow"):
                raise StoryError(f"{s['id']}: 'follow' rides one line; with 'series' use 'push'")
            return self._series(ser, P, py, OY)
        t0, self.draw_d = .7, clamp(self.dur * .42, 1.2, 3.4)
        fol = s.get("follow") and kind == "line"
        if fol:
            t0, self.draw_d = .8, max(clamp(self.dur * .55, 2.4, 7.0), 2.4)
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
                if i % -(-n // 10) == 0:  # a long row rustles, it does not rattle
                    self.sfx(t0 + self.draw_d * i / n, "paper", .25, .45, (x - 960) / 1000)
        # value labels: the highlighted point always, bars all of them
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
        end = t0 + self.draw_d
        if s.get("note"):
            nt = s["note"]
            i = [q for q, _ in data].index(str(nt["x"]))
            nx, ny = P[i]
            side = nt.get("side", "left" if nx > W * .6 else "right")
            hand = "hand" if not ez else "sans-b"
            sz = int(nt.get("size", 46 if not ez else 32))
            bw_ = max(430, sz * 7)
            lines = [" ".join(q) for q in Y.wrap(nt["text"], hand, sz, bw_)]
            # balance the lines: no lonely last word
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
        if fol:
            if self.dur - end < 1.5:
                raise StoryError(f"{s['id']}: after the ride the whole chart needs 1.5s on screen; give the scene a longer line or 'dur'")
            self.tags = [(data[i][0], pre + fmt(data[i][1], dec, mn) + suf) for i in range(n)]
            self.cam = Ride(self, t0, end, float(s.get("push", 2.0)))
            self.sfx(end - .1, "whoosh", 1.1, .35)

    def _band_bench(self, s, P, py, OY):
        """A shaded period and a line to beat: printed tint and a ruled dash, both with their own words."""
        x0, x1, top, bot = self.xy_
        keys, nums = [q for q, _ in self.data], all(q.replace(".", "", 1).isdigit() for q, _ in self.data)

        def at(v):
            v = str(v)
            if v in keys:
                return P[keys.index(v)][0]
            if nums and float(keys[0]) <= float(v) <= float(keys[-1]):
                return float(np.interp(float(v), [float(k) for k in keys], [p[0] for p in P]))
            raise StoryError(f"{s['id']}: {v!r} is not on the x axis")
        b = s.get("band")
        if b:
            a, e = at(b["from"]), at(b["to"])
            if e - a < 8:
                raise StoryError(f"{s['id']}: the band runs from {b['from']} to {b['to']}: nothing to shade")
            w, h = int((e - a) * 1.5), int((bot - top + 30) * 1.5)
            yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
            ht = .5 + .5 * np.sin((xx + yy) * 2 * np.pi / 15)
            al = (.13 + .15 * np.clip((ht - .55) * 4, 0, 1)) * (.75 + .5 * T.noise(w, h, 40, (self.seed, 9), 3))
            col = np.array(M.rgb(M.color(b.get("color", self.th["pen2"])))) / 255
            t = self.cue(b.get("cue", b.get("label")), self.dur * .5)
            self.extra.append(("band", to_skia(np.dstack([np.broadcast_to(col, (h, w, 3)).astype(np.float32), al])), a, top - 30, e - a, bot - top + 30, t, b.get("label"), M.color(b.get("color", self.th["pen2"]))))
            self.sfx(t, "marker", .6, .7)
        b = s.get("bench")
        if b:
            y = py(float(b["y"])) - OY
            if not top - 20 < y < bot + 1:
                raise StoryError(f"{s['id']}: the line to beat ({b['y']}) lies off this chart")
            t = self.cue(b.get("cue", b.get("label")), self.dur * .5)
            self.extra.append(("bench", y, t, b.get("label"), M.color(b.get("color", "black"))))
            self.sfx(t, "pen", .6, .8)

    def _extras(self, c, t, q):
        x0, x1, top, bot = self.xy_
        for e in self.extra:
            f = self.th["label"]
            if e[0] == "band":
                _, im, x, y, w, h, t0, lab, col = e
                k = prog(q, t0, .5, "inout")
                if k > 0:
                    c.save()
                    c.clipRect(skia.Rect.MakeXYWH(x, y, w * k, h))
                    c.drawImageRect(im, skia.Rect.MakeXYWH(x, y, w, h), LINEAR, skia.Paint(BlendMode=skia.BlendMode.kMultiply))
                    c.restore()
                    if lab:
                        sz = min(30, 30 * max(w - 16, 120) / Y.width(lab, f, 30))
                        Y.draw_text(c, lab, x + 8, y + sz * 1.05, f, sz, paint(col, prog(q, t0 + .3, .3)))
            else:
                _, y, t0, lab, col = e
                k = prog(q, t0, .6, "inout")
                if k > 0:
                    p = paint(col, .9, Style=skia.Paint.kStroke_Style, StrokeWidth=4)
                    p.setPathEffect(skia.DashPathEffect.Make([18, 11], 0))
                    c.drawLine(x0, y, lerp(x0, x1, k), y, p)
                    if lab:
                        Y.draw_text(c, lab, x0 + 14, y - 13, f, 30, paint(col, prog(q, t0 + .35, .3)))

    def _series(self, ser, P, py, OY):
        """Two or three lines: each is drawn when it is named, and its name stands where no line runs."""
        s, U = self.s, self.U
        xs = {float(q): p[0] for (q, _), p in zip(self.data, P)}
        cols = ["blue", "red", "black"]
        runs = [np.array([(xs[float(x)], py(float(y)) - OY) for x, y in q["data"]]) for q in ser]
        dense = [np.concatenate([np.linspace(a, b, max(4, int(abs(b[0] - a[0]) / 5)), endpoint=False) for a, b in zip(r, r[1:])] + [r[-1:]]) for r in runs]
        z = float(s.get("push", 1.9 if s.get("ring") else 1.0))  # with a ring the camera ends close on it
        if 1.04 < z < 1.5:
            raise StoryError(f"{s['id']}: push {z} would cut through the title; use up to 1.04, or 1.5 and more for a close-up")
        n, last = len(ser), self.dur - (3.1 if z > 1.04 else 1.3)
        t0 = [max(.6, self.cue(q.get("cue") or q["name"], .6 + (last - .6) * i / n)) for i, q in enumerate(ser)]
        if sorted(t0) != t0:
            raise StoryError(f"{s['id']}: list the series in the order they are named")
        taken, sz = [], 54
        for i, (q, r, d) in enumerate(zip(ser, runs, dense)):
            col = q.get("color", cols[i])
            dd = clamp((t0[i + 1] if i + 1 < n else last) - t0[i] - .25, .9, 4.6)
            self.lines.append((M._pen(d, 8, col, (self.seed, i), U, dd), t0[i], dd, tuple(r[-1]), M.color(col)))
            self.sfx(t0[i], "pen", dd, .9)
            w, spot = Y.width(q["name"], self.th["num"], sz), None
            for f in (.84, .76, .9, .68, .6, .5, .4, .3, .2):
                cx = lerp(d[0][0], d[-1][0], f)
                a, b = cx - w / 2 - 10, cx + w / 2 + 10
                if b > W - SAFE - 40:
                    continue
                own = d[(d[:, 0] > a) & (d[:, 0] < b)][:, 1]
                for up in (True, False):
                    base = own.min() - 22 if up else own.max() + 22 + sz * .74
                    top_, bot_ = base - sz * .78 - 8, base + 8
                    hit = any(((o[:, 0] > a) & (o[:, 0] < b) & (o[:, 1] > top_) & (o[:, 1] < bot_)).any() for k, o in enumerate(dense) if k != i)
                    hit |= any(a < z[2] and b > z[0] and top_ < z[3] and bot_ > z[1] for z in taken) or bot_ > self.bot - 12 or top_ < 150
                    if not hit and not spot:
                        spot = (cx - w / 2, base, f)
                        taken.append((a, top_, b, bot_))
            if not spot:
                raise Y.FitError(f"{s['id']}: no free spot for the name {q['name']!r}")
            self.labels.append((q["name"], spot[0], spot[1], sz, t0[i] + dd * spot[2], M.color(col)))
        end, ends = self.lines[-1][1] + self.lines[-1][2], [l[3] for l in self.lines]
        if end > self.dur - .5:
            raise StoryError(f"{s['id']}: the scene is too short ({self.dur:.1f}s) to draw {n} lines; give it a longer line or 'dur'")
        fx, fy = sum(p[0] for p in ends) / n, sum(p[1] for p in ends) / n
        if s.get("ring"):
            x = float(s["ring"]["x"])
            pts = [(xs[x], py(float(dict((float(a), b) for a, b in q["data"])[x])) - OY) for q in ser]
            fx, ys_ = pts[0][0], [p[1] for p in pts]
            fy, at = sum(ys_) / n, max(end + .55, self.cue(s["ring"].get("cue"), 0) or 0)
            m = max(26, (max(ys_) - min(ys_)) * .3)
            self.marks.append((M.circle(fx - 34, min(ys_) - m, fx + 34, max(ys_) + m, seed=self.seed, col="black", wid=6), at))
            self.sfx(at, "pen", .6, .9)
        if z > 1.04:  # the end of the lines sits right of centre, the way there on the left; never past the paper
            vw, vh = W / z, H / z
            cx, cy = min(fx - vw * .16, W + 130 - vw / 2), min(fy + vh * .12, H - 150 - vh / 2)
        else:
            cx, cy = W / 2, H / 2
        go = end - .35
        self.cam = Camera(W, H, [(0, W / 2, H / 2, 1.0, 0), (go, W / 2, H / 2, 1.015, 0), (min(go + 1.0, self.dur - .3), cx, cy, max(z, 1.02), 0)], .004, seed=self.seed % 7)

    def draw(self, c, t):
        c.clear(skia.ColorBLACK)
        self.cam.apply(c, t)
        c.save()
        c.translate(-self.org[0], -self.org[1])
        c.drawImageRect(self.img, skia.Rect.MakeWH(*self.pp), LINEAR)
        c.restore()
        q = step(t)
        self._extras(c, t, q)
        if self.lines:
            for ln, at, dd, tip, col in self.lines:
                if q >= at:
                    ln.draw(c, prog(t, at, dd, "inout") * .4 + prog(t, at, dd, "linear") * .6)
                k = prog(q, at + dd, .2, "back")
                if k > 0:
                    c.drawCircle(*tip, 11 * k, paint(col))
        elif self.kind == "line":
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
        if self.kind == "line" and not self.lines:
            k = prog(q, self.t0 + self.draw_d * self.hl / max(len(self.P) - 1, 1), .2, "back")
            if k > 0:
                c.drawCircle(*self.P[self.hl], 11 * k, paint(M.color(self.th["pen"])))
        if isinstance(self.cam, Ride):
            self.cam.tag(c, t, q)
        self.draw_marks(c, t)
        if self.note:
            lines, x, y, sz, f, at, colr = self.note
            n = int(prog(q, at, .8, "linear") * sum(map(len, lines)))
            for i, l in enumerate(lines):
                if n > 0:
                    Y.draw_text(c, l[:n], x, y + i * sz, f, sz, paint(colr, .95))
                n -= len(l)


class Ride(Camera):
    """Sits on the tip of the line while it is drawn, then steps back to show where it went."""

    def __init__(self, ch, t0, end, z):
        super().__init__(W, H, [(0, W / 2, H / 2, 1, 0)], .004, seed=ch.seed % 7)
        self.c, self.t0, self.end, self.z = ch, t0, end, z
        P = ch.P
        self.pts = np.array(P, float)
        seg = np.hypot(*np.diff(self.pts, axis=0).T)
        self.cum = np.concatenate([[0], np.cumsum(seg)])
        self.keys = [(0, *P[0], z, 0), (end, *P[-1], z, 0), (end + 1.0, W / 2, H / 2, 1, 0)]

    def tip(self, t):
        d = self.c.draw_d
        k = prog(t, self.t0, d, "inout") * .4 + prog(t, self.t0, d, "linear") * .6
        s = k * self.cum[-1]
        return float(np.interp(s, self.cum, self.pts[:, 0])), float(np.interp(s, self.cum, self.pts[:, 1])), s

    def _raw(self, t):
        w = np.linspace(-.45, .25, 9)  # the operator's hand smooths the corners and looks a little ahead
        x, y = np.mean([self.tip(t + d + .1)[:2] for d in w], 0)
        k = ease("inout", (t - self.end + .15) / 1.15)
        a = ease("out", t / .9)
        z = math.exp(lerp(math.log(lerp(self.z * .86, self.z, a)), 0, k))
        x, y = max(x + W * .06 / z, W / 2 / z - 130), min(y - H * .02 / z, H + 90 - H / 2 / z)  # never past the paper
        return lerp(x, W / 2, k), lerp(y, H / 2, k), z, 0

    def tag(self, c, t, q):
        """The last value passed, riding beside the tip."""
        al = clamp((self.end + .1 - t) / .25) * clamp((t - .35) / .25)
        if al <= 0:
            return
        x, y, s = self.tip(t)
        i = int(np.searchsorted(self.cum, s + 1e-6) - 1)
        a, b = self.c.tags[clamp(i, 0, len(self.c.tags) - 1)]
        f, g = self.c.th["num"], "sans-sb"
        w = max(Y.width(b, f, 34), Y.width(a, g, 17))
        up = i + 1 < len(self.pts) and self.pts[i + 1][1] < self.pts[i][1]
        bx, by = x - w - 46 if up else x + 22, y - 74
        r = skia.Rect.MakeXYWH(bx, by, w + 24, 64)
        sh = paint("#000000", .4 * al)
        sh.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 4))
        c.drawRect(r.makeOffset(2, 4), sh)
        c.drawRect(r, paint("#fbf8ef", al))
        Y.draw_text(c, a, bx + 12, by + 21, g, 17, paint("#3a3835", al))
        Y.draw_text(c, b, bx + 12, by + 53, f, 34, paint(M.color(self.c.th["pen"]), al))
        c.drawCircle(x, y, 9, paint(M.color(self.c.th["pen"]), al))
