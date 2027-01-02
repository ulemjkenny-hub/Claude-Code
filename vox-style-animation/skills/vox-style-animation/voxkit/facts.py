"""Scenes for facts: a timeline to travel along, things counted in icons, two sides held against each other, and somebody's own words."""
from __future__ import annotations
import math
import cv2
import numpy as np
import skia
from . import icons as I
from . import marks as M
from . import textures as T
from . import type as Y
from .board import Board
from .camera import Drone, Stop, zoompan
from .chart import fmt
from .core import Camera, LINEAR, clamp, cover, ease, hsh, lerp, lum, paint, prog, put, rgb, smooth, step, to_skia
from .pages import Headline, finish_sheet
from .pictures import crop_alpha, cutout, magazine, scissor
from .stage import H, SAFE, W, Scene, StoryError


def bw(a, seed=0):
    a = np.clip(T.tone(lum(a), .01, .985, .95)[..., None] * np.array([.93, .92, .885]) + np.array([.05, .048, .047]), 0, 1)
    return (a * T.vignette(a.shape[1], a.shape[0], .18)[..., None] + T.grain(a.shape[1], a.shape[0], seed, .8)[..., None] * .02).astype(np.float32)


class Timeline(Scene):
    """A long printed strip. The red line runs to each date as it is named and the camera runs with it.
    spec: events [{when, text, image, name, color, x, cue}], scale true|false, title, sub, paper, tilt, back true|false."""
    corner, vig, U = .7, .5, 1.3
    YL = 820  # where the line lies on the strip

    def build(self):
        s, U, vox = self.s, self.U, self.th["name"] == "vox"
        ev = s["events"]
        if not 2 <= len(ev) <= 7:
            raise StoryError(f"{s['id']}: a timeline takes 2 to 7 events; this one has {len(ev)}")
        num = lambda e: float(e["x"]) if "x" in e else float(str(e["when"]).replace("он", "").strip())
        xs = [0.0]
        if s.get("scale"):
            try:
                v = [num(e) for e in ev]
            except ValueError:
                raise StoryError(f"{s['id']}: with 'scale' every event needs a year in 'when', or a number in 'x'") from None
            if sorted(v) != v or len(set(v)) != len(v):
                raise StoryError(f"{s['id']}: events must run forward in time")
            k = 560 / min(b - a for a, b in zip(v, v[1:]))
            if (v[-1] - v[0]) * k > 9000:
                raise StoryError(f"{s['id']}: on a true scale these dates are too far apart to travel between; drop 'scale' or the crowded dates")
            xs = [(q - v[0]) * k for q in v]
        else:
            xs = [i * 760.0 for i in range(len(ev))]
        self.x0 = 1500
        xs = [x + self.x0 for x in xs]
        ts = self._when(ev)
        zb = min(.95, W * .88 / (xs[-1] - xs[0] + 600))  # far enough back to see every date at once
        back = s.get("back", True) and zb >= .45 and self.dur - ts[-1] >= 3.4
        self.YL = int(max(self.YL, H / zb * .62)) if back else self.YL
        zc = float(s.get("zoom", 1.0)) * 1.22  # a long flight climbs: the strip has to be tall enough for its highest point
        top = min(W / max(f(k / 20)[1] for k in range(21)) for f in (zoompan(b - a, W / zc, W / zc)[1] for a, b in zip(xs, xs[1:])))
        tall = H / top * .74 > self.YL
        self.YL = int(max(self.YL, H / top * .74)) if tall else self.YL
        pw, ph = int(xs[-1] + (1700 if back else 1300)), int(max(1760, self.YL + H / zb * .62)) if back else 1760
        ph = int(max(ph, self.YL + H / top * .74)) if tall else ph
        pw = int(max(pw, xs[-1] + W / top * .55)) if tall else pw
        g = T.paper(2600, int(ph * U), s.get("paper", "newsprint" if vox else "ez"), self.seed % 9, show_through=False)
        g = np.concatenate([g, g[:, ::-1]] * (int(pw * U / 5200) + 1), 1)[:, :int(pw * U)]
        L, YL, pen = Y.Layout(), self.YL, self.th["pen"]
        ttl = s.get("title")
        if ttl:
            sz, _ = Y.fit(ttl, self.th["head"], 640, 260, 92, 40, 1.08)
            y = L.para(ttl, 660, YL - 340, 640, self.th["head"], sz, "#000000", 1.08)
            if s.get("sub"):
                L.para(s["sub"], 660, y + 10, 600, self.th["body"], 32, "#2b2926", 1.3)
        L.rule(0, YL - 3, pw, 6, "#161616")
        if s.get("scale"):
            span = num(ev[-1]) - num(ev[0])
            st = next(q for q in (1, 2, 5, 10, 20, 25, 50, 100, 200, 500, 1000) if span / q <= 26)
            q = math.ceil((num(ev[0]) - 300 / k) / st) * st
            while (q - num(ev[0])) * k + self.x0 < pw - 40:
                x = (q - num(ev[0])) * k + self.x0
                L.rule(x - 1.2, YL - (16 if q % (st * 5) else 30), 2.4, (32 if q % (st * 5) else 60), "#161616")
                q += st
        else:
            for x in np.arange(40, pw, 76):
                L.rule(x, YL - 11, 2, 22, "#6d6962")
        self.ev = []
        for i, (e, x) in enumerate(zip(ev, xs)):
            nxt = (xs[i + 1] if i + 1 < len(xs) else xs[i] + 760) - x
            w = min(600, nxt - 90)
            w0 = str(e["when"])
            fs = min(190, 190 * w / max(Y.width(w0, self.th["title"], 190), 1))
            L.para(w0, x - 6, YL + 44, w + 30, self.th["title"], fs, "#111111", 1)
            if e.get("text"):
                sz, _ = Y.fit(e["text"], self.th["body"], w, 260, 46, 28, 1.22)
                L.para(e["text"], x, YL + 44 + fs * .98, w, self.th["body"], sz, "#1b1a18", 1.22)
        img = Y.print_layout(L, g, U, self.seed, rough=.8)
        self.img, self.pw, self.ph = to_skia(img), pw, ph
        st = [Stop(0, xs[0] - 330, YL - 80, float(s.get("zoom", 1.0)) * .96, float(s.get("tilt", 24)), -3)]
        for i, (e, x, t) in enumerate(zip(ev, xs, ts)):
            im = None
            if e.get("image"):
                a = self.pic(e)[..., :3]
                iw = int(430 * 2)
                a = cover(a, iw, int(iw * clamp(a.shape[0] / a.shape[1], .6, .95)), e.get("focus", (.5, .5)))
                a = a if e.get("color") else bw(a, i)
                b = 26
                f = T.paper(a.shape[1] + 2 * b, a.shape[0] + 2 * b, "white", 30 + i)
                f[b:-b, b:-b] = a
                tag = Board.tag(self, e["name"], e.get("role"), 2.0, 24) if e.get("name") else None
                im = (self.lift(finish_sheet(f, 2.0, (self.seed, i), self.th, fold=False, margin=30, specks=.1), 2.0, 12), f.shape[0] / 2, tag)
            self.ev.append(dict(x=x, t=t, im=im, rot=(hsh(self.seed, i) - .5) * 7))
            st.append(Stop(t, x + 215, YL - 50 if im else YL + 95, float(s.get("zoom", 1.0)) * (1.22 if im else 1.34), float(s.get("tilt", 24)) * (.55 if i % 2 else .8), 2.5 * (-1) ** i, e.get("dur")))
            self.sfx(t - .05, "stamp", .25, .6)
            if im:
                self.sfx(t + .12, "paper", .4, .6)
        if back:  # first the ride, then the whole
            st.append(Stop(min(t + 3.0, self.dur - .9), (xs[0] + xs[-1]) / 2 + 200, YL + 40, zb, 6, 0, 1.6))
            self.sfx(st[-1].t - 1.5, "whoosh", 1.3, .3)
        self.cam = Drone(W, H, st, .004 if back else self.drift, .3, self.seed % 7)
        for t0, t1, *_ in self.cam.seg[:len(ev)]:
            self.sfx(t0, "marker", min(t1 - t0, 2), .5)
        self.red = M.color(pen)

    def _when(self, ev):
        s, ts, n = self.s, [], len(ev)
        for i, e in enumerate(ev):
            last = ts[-1] if ts else 0
            t = float(e["at"]) if "at" in e else self.cue(e.get("cue", str(e["when"])), None)
            ts.append(t if t is not None else last + (self.dur - 1.0 - last) / (n - i))
        if "at" not in ev[0]:  # the title is read before the camera leaves it
            ts[0] = max(.9, ts[0], min(2.5, ts[1] - 1.1) if s.get("title") else 0)
        for i, (a, t) in enumerate(zip([0] + ts, ts)):
            if t - a < .8 or t > self.dur - .4:
                raise StoryError(f"{s['id']}: event {i + 1} comes at {t:.1f}s; leave 0.8s between events and half a second at the end")
        return ts

    def draw(self, c, t):
        c.clear(skia.Color(*rgb("#2a2825" if self.th["name"] == "vox" else "#0c0d10")))
        q = step(t)
        c.save()
        c.concat(self.cam.skia(t))
        g = paint("#000000", .6)
        g.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 30))
        c.drawRect(skia.Rect.MakeXYWH(0, 20, self.pw, self.ph), g)
        c.drawImageRect(self.img, skia.Rect.MakeWH(self.pw, self.ph), LINEAR)
        x = self.ev[0]["x"] - 320  # the line arrives a moment before the camera does
        for e, (t0, t1, a, b, f) in zip(self.ev, self.cam.seg):
            x = lerp(x, e["x"], ease("inout", (t - t0) / max(e["t"] - .05 - t0, .1)))
        p = paint(self.red, 1, StrokeWidth=15)
        c.drawLine(0, self.YL, x, self.YL, p)
        for i, e in enumerate(self.ev):
            k = prog(q, e["t"] - .05, .3, "back")
            c.drawCircle(e["x"], self.YL, 15, paint("#f3efe4"))
            c.drawCircle(e["x"], self.YL, 15, paint("#161616", 1, Style=skia.Paint.kStroke_Style, StrokeWidth=4))
            if k > 0:
                c.drawCircle(e["x"], self.YL, 21 * k, paint(self.red))
                c.drawCircle(e["x"], self.YL, 8 * k, paint("#f6f1e5"))
            if e["im"]:
                im, h, tag = e["im"]
                k = prog(q, e["t"] + .12, .42, "out")
                if k > 0:
                    cy = self.YL - 62 - h / 2
                    put(c, im, e["x"] + 215 + (1 - k) * 50, cy - (1 - k) * 90, lerp(1.2, 1, k) / 2, e["rot"] + (1 - k) * 6, clamp(k * 4 + .3))
                    if tag and q > e["t"] + .45:
                        put(c, tag[0], e["x"] + 250, cy + h / 2 - 2, 1 / tag[3], e["rot"] - 2)
        c.restore()


class Count(Scene):
    """A number you can see. With an icon, one picture stands for 'per' things and the rows compare themselves; without, the number runs up and lands.
    spec: title, icon, per, groups [{value, label, color, icon, cue, from}], prefix, suffix, decimals, unit, paper, source."""
    corner, U = .5, 1.5

    def build(self):
        s, U, vox, mn = self.s, self.U, self.th["name"] == "vox", self.show["lang"] == "mn"
        gs = s["groups"]
        if not s.get("source"):
            raise StoryError(f"{s['id']}: numbers need a 'source'")
        if not 1 <= len(gs) <= 5:
            raise StoryError(f"{s['id']}: give 1 to 5 groups")
        icon, per = s.get("icon"), float(s.get("per", 1))
        iconic = bool(icon or any(g.get("icon") for g in gs))
        if iconic and max(g["value"] for g in gs) / per > 240:
            raise StoryError(f"{s['id']}: {max(g['value'] for g in gs) / per:.0f} icons in one row; nobody counts past 240. Raise 'per'")
        if iconic and min(g["value"] for g in gs) / per < .2:
            raise StoryError(f"{s['id']}: {min(g['value'] for g in gs)} would be less than a fifth of an icon; lower 'per' or say the small number in words")
        OX, OY = 130, 80
        base = T.paper(int((W + 2 * OX) * U), int((H + 2 * OY) * U), s.get("paper", self.th["ground"] if vox else "ez"), self.seed % 9, show_through=False)
        L, x0, y = Y.Layout(), 150 + OX, 96 + OY
        if s.get("title"):
            sz, _ = Y.fit(s["title"], self.th["head"], W - 300, 130, 74, 40, 1.08)
            y = L.para(s["title"], x0, y, W - 300, self.th["head"], sz, "#000000", 1.08) + 8
        if s.get("sub"):
            y = L.para(s["sub"], x0, y, W - 300, self.th["body"], 36, "#2b2926", 1.25)
        y += 26
        pre, suf, dec = s.get("prefix", ""), s.get("suffix", ""), int(s.get("decimals", 0))
        self.f = lambda v: pre + fmt(v, dec, mn) + suf
        foot = 176 if iconic else 130
        top, bot, n = y - OY, H - foot, len(gs)
        cols = ["red", "blue", "black", "teal", "red"] if vox else [self.th["pen"], "#161616", "#8a8175", "#5b544a", "#161616"]
        self.g = []
        step_ = (bot - top) / n
        last = self.dur - 1.3
        for i, g in enumerate(gs):
            at = float(g["at"]) if "at" in g else self.cue(g.get("cue", g["label"]), .6 + (last - .6) * i / n)
            nxt = None
            self.g.append(dict(v=float(g["value"]), at=at, col=M.color(g.get("color", cols[i])), ic=[], lab=g["label"], fr=float(g.get("from", 0))))
        if any(b["at"] <= a["at"] for a, b in zip(self.g, self.g[1:])):
            raise StoryError(f"{s['id']}: list the groups in the order they are named")
        for i, g in enumerate(self.g):
            room = (self.g[i + 1]["at"] if i + 1 < n else self.dur - .5) - g["at"] - .15
            if room < .7:
                raise StoryError(f"{s['id']}: {g['lab']!r} has only {room:.1f}s before the next thing happens; give the scene a longer 'dur' or other cues")
            g["d"] = clamp(room, .7, 2.2)
        if iconic:
            nw = 520
            ix, iw = 150 + nw + 40, W - 150 - (150 + nw + 40)
            cnt = [g["v"] / per for g in self.g]
            px = 150.0
            while True:  # the largest icon at which every row fits its band: same size everywhere, or the eye is lied to
                asp = [I.masks(q.get("icon", icon), 120)[0].shape for q in gs]
                cell = max(a[1] / a[0] for a in asp) * px * 1.20
                per_row = int(iw // cell)
                if per_row and all(math.ceil(k / per_row) * px * 1.14 <= step_ * .88 for k in cnt):
                    break
                px *= .96
                if px < 22:
                    raise StoryError(f"{s['id']}: too many icons for the frame; raise 'per'")
            r = T.rng("ic", self.seed)
            for i, (g, q) in enumerate(zip(self.g, gs)):
                im = [to_skia(I.stamp(q.get("icon", icon), px, g["col"], (self.seed, i, j), 2.0)) for j in range(3)]
                rows = math.ceil(cnt[i] / per_row)
                yc = top + step_ * (i + .5)
                m = math.ceil(cnt[i] - 1e-9)
                for j in range(m):
                    x = ix + (j % per_row + .5) * cell + r.normal(0, px * .012)
                    yy = yc + (j // per_row - (rows - 1) / 2) * px * 1.14 + r.normal(0, px * .012)
                    g["ic"].append((im[j % 3], x, yy, r.normal(0, 1.6), min(1, cnt[i] - j), g["at"] + g["d"] * j / max(m, 1)))
                g["y"], g["x"], g["w"], g["size"] = yc, 150, nw, min(108, step_ * .58)
                self.events += [(t, "stamp" if len(g["ic"]) < 14 else "tick", .1, .35, (x - 960) / 1400) for _, x, _, _, _, t in g["ic"][::max(1, len(g["ic"]) // 12)]]
            self.unit = (to_skia(I.stamp(icon or gs[0]["icon"], 44, "#1c1c1c", 3, 2.5)), " = " + (fmt(per, 0 if per >= 1 else 2, mn) + " " + s.get("unit", "")).strip())
        else:
            self.unit = None
            for i, g in enumerate(self.g):
                big = {1: 380, 2: 250, 3: 170, 4: 130, 5: 104}[n]
                txt = max((self.f(v) for v in (g["v"], g["fr"])), key=len)
                g["size"] = min(big, big * (W - 300) / Y.width(txt, self.th["title"], big))
                g["y"], g["x"], g["w"] = top + step_ * (i + .5), 150, W - 300
                self.sfx(g["at"], "riser" if n == 1 else "tick", g["d"], .4)
                self.sfx(g["at"] + g["d"] - .03, "stamp", .3, .9)
        for g in self.g:
            while Y.width(self.f(g["v"]), self.th["title"], g["size"]) > g["w"]:
                g["size"] *= .96
            nw_ = Y.width(self.f(g["v"]), self.th["title"], g["size"]) + 26
            ls = clamp(g["size"] * .62, 40, 54)
            if iconic and n >= 3 and Y.width(g["lab"], self.th["body"], ls) <= g["w"] - nw_:  # many rows: the name stands beside its number, large enough for a phone
                g["by"], g["lay"] = g["y"] + g["size"] * .38, Y.Layout()
                g["lay"].para(g["lab"], g["x"] + nw_ + OX, g["by"] - ls + OY, g["w"] - nw_ + 40, self.th["body"], ls, "#1b1a18", 1.0)
                g["clip"] = (g["x"] + nw_ - 8, g["by"] - ls * 1.3, g["w"] - nw_ + 20, ls * 1.9)
                continue
            # label under its number
            sz, ln = Y.fit(g["lab"], self.th["body"], g["w"], 120, min(42, g["size"] * .40) if iconic else clamp(g["size"] * .26, 44, 64), 24, 1.15)
            low = 46 if s.get("circle") else max(20, g["size"] * .17) if s.get("decimals") and not iconic else 20  # clear of the comma's tail
            hh = g["size"] * .76 + low - 6 + len(ln) * sz * 1.15
            g["by"] = g["y"] - hh / 2 + g["size"] * .76
            g["lay"] = Y.Layout()
            g["lay"].para(g["lab"], g["x"] + OX, g["by"] + low + OY, g["w"], self.th["body"], sz, "#1b1a18", 1.15)
            g["clip"] = (0, g["by"] + 8, g["x"] + g["w"] + 10, low + len(ln) * sz * 1.25)
        self.blank = to_skia(Y.print_layout(L, base, U, self.seed))
        allL = Y.Layout(L.words + [w for g in self.g for w in g["lay"].words], L.rules)
        self.full = to_skia(Y.print_layout(allL, base, U, self.seed))
        self.pp, self.org = (W + 2 * OX, H + 2 * OY), (OX, OY)
        end = self.g[-1]["at"] + self.g[-1]["d"]
        if s.get("circle"):
            g = self.g[int(s["circle"]) if s["circle"] is not True else -1]
            w = Y.width(self.f(g["v"]), self.th["title"], g["size"])
            at = min(end + .15, self.dur - .8)
            x0, y0, x1, y1 = g["x"], g["by"] - g["size"] * .84, g["x"] + w, g["by"] + g["size"] * .10
            self.marks.append((M.circle(x0 - 26, y0, x1 + 26, y1, seed=self.seed, col=self.th["pen2"], wid=6) if w < 700 else M.underline(x0, y0, x1, g["by"] + 14, seed=self.seed, col=self.th["pen2"], wid=8), at))
            self.sfx(at, "pen", .6, .9)
        self.cam = Camera(W, H, [(0, W / 2, H / 2, 1.0, 0), (self.dur, W / 2, H / 2, 1.045, .3)], .002, "linear", self.seed % 7)

    def draw(self, c, t):
        c.clear(skia.ColorBLACK)
        self.cam.apply(c, t)
        q = step(t)
        R = skia.Rect.MakeXYWH(-self.org[0], -self.org[1], *self.pp)
        c.drawImageRect(self.blank, R, LINEAR)
        mul = skia.Paint(BlendMode=skia.BlendMode.kMultiply)
        for g in self.g:
            if q < g["at"] - 1e-6:
                continue
            c.save()
            x, y, w, h = g["clip"]
            c.clipRect(skia.Rect.MakeXYWH(x, y, w * clamp((q - g["at"]) / .35), h))
            c.drawImageRect(self.full, R, LINEAR)
            c.restore()
            for im, x, y, rot, part, at in g["ic"]:
                k = prog(q, at, .16, "back")
                if k <= 0:
                    continue
                w, h = im.width() / 2, im.height() / 2
                c.save()
                c.translate(x, y)
                c.rotate(rot)
                c.scale(lerp(1.3, 1, k), lerp(1.3, 1, k))
                if part < 1:
                    c.clipRect(skia.Rect.MakeXYWH(-w / 2, -h / 2, w * part, h))
                c.drawImageRect(im, skia.Rect.MakeXYWH(-w / 2, -h / 2, w, h), LINEAR, mul)
                c.restore()
            k = clamp((q - g["at"]) / g["d"])
            v = g["v"] if k >= 1 else lerp(g["fr"], g["v"], k if g["ic"] else ease("out", k))
            land = prog(q, g["at"] + g["d"], .25, "back") if k >= 1 else 1
            z = lerp(1.05, 1, land)
            c.save()
            c.translate(g["x"], g["by"])
            c.scale(z, z)
            self._digits(c, self.f(v), g["size"], g["col"])
            c.restore()
        if self.unit and q > .3:
            im, tx = self.unit
            w, h = im.width() / 2.5, im.height() / 2.5
            x, y = W - 150 - Y.width(tx, self.th["label"], 34) - w, H - 118
            c.drawImageRect(im, skia.Rect.MakeXYWH(x, y - h / 2, w, h), LINEAR, mul)
            Y.draw_text(c, tx, x + w, y + 12, self.th["label"], 34, paint("#1c1c1c", .95))
        self.draw_marks(c, t)

    def _digits(self, c, s, size, col):
        """Every digit as wide as a zero, so a running number does not shake."""
        f, z = self.th["title"], Y.width("0", self.th["title"], size)
        tot = sum(z if ch.isdigit() else Y.width(ch, f, size) for ch in s)
        k = Y.width(s, f, size) / tot if s else 1
        x = 0.0
        for ch in s:
            w = Y.width(ch, f, size)
            cell = (z if ch.isdigit() else w) * max(k, .97)
            Y.draw_text(c, ch, x + (cell - w) / 2, 0, f, size, paint(col, .97, BlendMode=skia.BlendMode.kMultiply))
            x += cell


class Compare(Scene):
    """Two sides of one frame. mode 'split': a torn edge down the middle; 'wipe': the same place, then and now, the new one pulled over the old.
    spec: left, right {image, crop, focus, color, title, role, value, text, tone, cue}, mode, tilt."""
    corner, vig = .5, .5

    def build(self):
        s, vox = self.s, self.th["name"] == "vox"
        self.mode = s.get("mode", "split")
        if self.mode not in ("split", "wipe"):
            raise StoryError(f"{s['id']}: mode must be split or wipe")
        U = 1.25
        self.side = []
        for j, d in enumerate((s["left"], s["right"])):
            bad = set(d) - {"image", "crop", "focus", "color", "title", "role", "value", "text", "paper", "cue", "at"}
            if bad:
                raise StoryError(f"{s['id']}: unknown keys {sorted(bad)} in {'left' if not j else 'right'}")
            wd = W if self.mode == "wipe" or j == 0 else W // 2 + 130
            if d.get("image"):
                a = cover(self.pic(d)[..., :3], int(wd * 1.1 * U), int(H * 1.1 * U), d.get("focus", (.5, .5)))
                a = a if d.get("color") else bw(a, j)
                a = a + T.grain(a.shape[1], a.shape[0], j + 3, .8)[..., None] * .016
                if d.get("value") or d.get("text"):
                    yy = np.linspace(0, 1, a.shape[0])[:, None, None]
                    a = a * (1 - .66 * smooth(yy, .42, .92))
                ink = "#fbf6e8"
            elif self.mode == "wipe":
                raise StoryError(f"{s['id']}: a wipe needs a picture on both sides")
            else:
                a = T.paper(int(wd * 1.1 * U), int(H * 1.1 * U), d.get("paper", ("newsprint", "slate")[j] if vox else ("ez", "night")[j]), j + 2, show_through=False)
                ink = "#111111" if a.mean() > .5 else "#f3eee0"
            at = float(d["at"]) if "at" in d else self.cue(d.get("cue", d.get("title")), 0 if j == 0 else self.dur * .42)
            at = -1 if j == 0 and "at" not in d and not d.get("cue") else at
            tag = Board.tag(self, d["title"], d.get("role"), 2.0, 34) if d.get("title") else None
            self.side.append(dict(im=to_skia(a), at=at, tag=tag, d=d, ink=ink, w=wd))
            if at >= 0:
                self.sfx(at, "paper", .6, .9, -.4 + .8 * j)
                self.sfx(at + .4, "thud", .25, .4)
        n = int(H * 1.5)
        e = (T.noise(n, 1, 120, (self.seed, 1), 3)[0] - .5) * 46 + (T.noise(n, 1, 9, (self.seed, 2), 2)[0] - .5) * 9
        self.edge, self.lip = e, 5 + 9 * T.noise(n, 1, 50, (self.seed, 3), 2)[0]

    def _edge_path(self, x, off, lip=0):
        """Everything right of a torn line."""
        p = skia.Path()
        ys = np.arange(0, len(self.edge), 5)
        sl = .05  # the tear leans a little, like a hand pulled it
        pts = [(x + self.edge[y] - off * (self.lip[y] + lip) - (y - len(self.edge) / 2) * sl, y - 200) for y in ys]
        p.addPoly([skia.Point(float(a), float(b)) for a, b in pts] + [skia.Point(W + 900, H + 400), skia.Point(W + 900, -400)], True)
        return p

    def _half(self, c, j, t, cx):
        o = self.side[j]
        z = (1.0 + .035 * t / self.dur * (1 if j else -1) + .035) / 1.25 / 1.05
        k = t / self.dur - .5
        put(c, o["im"], cx + k * 26 * (1 if j else -1), H / 2, z)

    def _words(self, c, j, q, x, w):
        o = self.side[j]
        d, t0 = o["d"], max(o["at"], 0)
        y = H - 210
        if d.get("text"):
            sz, ln = Y.fit(d["text"], self.th["body"], w, 190, 44, 26, 1.2)
            y -= (len(ln) - 1) * sz * 1.2
            k = prog(q, t0 + .55, .3)
            for i, l in enumerate(ln):
                Y.draw_text(c, " ".join(l), x, y + i * sz * 1.2, self.th["body"], sz, paint(o["ink"], k))
            y -= sz * 1.35
        if d.get("value"):
            v = str(d["value"])
            sz = min(190, 190 * w / Y.width(v, self.th["title"], 190))
            k = prog(q, t0 + .35, .28, "back")
            if k > 0:
                c.save()
                c.translate(x, y)
                c.scale(lerp(1.12, 1, k), lerp(1.12, 1, k))
                Y.draw_text(c, v, 0, 0, self.th["title"], sz, paint(o["ink"], clamp(k * 2)))
                c.restore()
            y -= sz * .9
        if o["tag"]:
            im, tw, th, u = o["tag"]
            k = prog(q, t0 + .2, .3, "out")
            put(c, im, x + tw / 2, (96 if not d.get("value") and not d.get("text") else max(y - th * .6, 96)), 1 / u, -1.2 + 2 * j, k)

    def draw(self, c, t):
        c.clear(skia.ColorBLACK)
        q, (a, b) = step(t), self.side
        z = 1 + .010 * t
        c.translate(W / 2, H / 2)
        c.scale(z, z)
        c.translate(-W / 2, -H / 2)
        if self.mode == "wipe":
            self._half(c, 0, t, W / 2)
            k = prog(t, b["at"], float(self.s.get("slow", 1.5)), "inout")
            stay = float(self.s.get("stop", .0))
            x = lerp(W + 130, W * stay - 130 if not stay else W * stay, k)
            self._words(c, 0, q, 130, W * .6)
        else:
            k = prog(q, b["at"], .6, "out")
            self._half(c, 0, t, lerp(W / 2, W / 4 - 20, k))
            x = lerp(W + 130, W / 2, k)
            self._words(c, 0, q, 120, W / 2 - 220)
        if k > 0:
            p = self._edge_path(x, 1)
            sh = paint("#000000", .62)
            sh.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 18))
            c.save()
            c.translate(-8, 4)
            c.drawPath(p, sh)
            c.restore()
            c.drawPath(p, paint("#f6f3ea"))
            c.save()
            c.clipPath(self._edge_path(x, 0), True)
            if self.mode == "wipe":
                self._half(c, 1, t, W / 2)
            else:
                self._half(c, 1, t, x + W / 4 + 40)
            self._words(c, 1, q, (W * .5 if self.mode == "wipe" else x + 110), W / 2 - 220)
            c.restore()


class Quote(Headline):
    """Somebody's own words, printed large beside their picture. spec: text, name, role, image (cutout true|false), marks, source (required)."""
    left, measure, big = 800, 940, 104

    def build(self):
        s = self.s
        if not s.get("source"):
            raise StoryError(f"{s['id']}: a quote needs a 'source': where and when it was said")
        if not s.get("name"):
            raise StoryError(f"{s['id']}: a quote needs the 'name' of the person who said it")
        if not s.get("image"):
            self.left, self.measure = 330, 1260
        else:
            self.edge = 130  # the picture stays whole when the camera leans in
        q = ("«", "»") if self.show["lang"] == "mn" else ("“", "”")
        t = s["text"].strip()
        self.s = s = dict(s, text=t if t[0] in "«“\"" else q[0] + t + q[1])
        super().build()
        U, self.por = 1.6, None
        if s.get("image"):
            if s.get("cutout", True):
                a = crop_alpha(cutout(self.show["dir"] / s["image"], cut=s.get("cut"), crop=s.get("crop")))
                h = 900
                k = min(h / a.shape[0], 720 / a.shape[1]) * U
                a = np.clip(cv2.resize(a, (int(a.shape[1] * k), int(a.shape[0] * k)), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC), 0, 1)
                a = np.dstack([magazine(a[..., :3], U, self.seed, color=bool(s.get("color"))), a[..., 3]])
                a = scissor(a, U, self.seed)
                im = self.lift(cv2.copyMakeBorder(a, 30, 50, 30, 50, cv2.BORDER_CONSTANT), U, 14)
                self.por = (im, 400, H - a.shape[0] / U / 2 + 34, U, 0)
            else:
                a = self.pic(s)[..., :3]
                w = int(520 * U)
                a = cover(a, w, int(w * clamp(a.shape[0] / a.shape[1], .8, 1.3)), s.get("focus", (.5, .5)))
                a, b = (a if s.get("color") else bw(a, 1)), int(18 * U)
                f = T.paper(a.shape[1] + 2 * b, a.shape[0] + 2 * b, "white", 22)
                f[b:-b, b:-b] = a
                self.por = (self.lift(finish_sheet(np.clip(f, 0, 1), U, self.seed, self.th, fold=False, margin=34, specks=.1), U, 14), 430, H / 2 - 30, U, -2.5)
            self.sfx(.05, "paper", .45, .8, -.4)
        self.nt = Board.tag(self, s["name"], s.get("role"), 2.0, 32)

    def draw(self, c, t):
        super().draw(c, t)
        q = step(t)
        im, w, h, u = self.nt
        if self.por:
            p, x, y, U, rot = self.por
            k = 1 if self.arrive else prog(q, .05, .45, "out")
            put(c, p, x - (1 - k) * 160, y + (1 - k) * 40, 1 / U, rot - (1 - k) * 5, clamp(k * 3))
            yy = min(y + p.height() / U / 2 - 40, H - 190) if rot else H - 200
            put(c, im, max(x, w / 2 + 70), yy, 1 / u, -2.4, prog(q, .5, .3))
        else:
            b = max(o.y for o in self.lay.words[self.n0:self.n1])
            put(c, im, self.left + w / 2 + 6, min(b + 90 + h / 2, H - 150), 1 / u, -1.2, prog(q, .5, .3))
