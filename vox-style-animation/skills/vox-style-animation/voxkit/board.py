"""The wall of evidence, and the long look at one picture. The camera goes from proof to proof while the story is told."""
from __future__ import annotations
import math
import cv2
import numpy as np
import skia
from . import marks as M
from . import textures as T
from . import type as Y
from .camera import Drone, Stop
from .core import LINEAR, blur, clamp, cover, ease, fit_width, hsh, lerp, lum, paint, prog, put, rgb, smooth, step, to_skia
from .pages import finish_sheet, greek, pdf_page
from .stage import H, W, Scene, StoryError


def xerox(img, unit, seed, edge=1.0):
    """A copy of a copy: hard blacks, dirty black edges, streaks from the glass."""
    h, w = img.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    g = T.tone(lum(img), .10, .93, 1.0, 1.25)
    d = np.minimum.reduce([xx, yy, w - 1 - xx, h - 1 - yy]) / unit
    n = T.noise(w, h, 90 * unit, (seed, 1), 3) * .8 + T.noise(w, h, 7 * unit, (seed, 2), 2) * .2
    lim = np.clip((n - .38) * 46, 0, 30) * edge
    dirt = (1 - smooth(d, lim * .55 - 1, lim + .6)) * (.72 + .28 * T.noise(w, h, 4 * unit, (seed, 3), 2))
    sp = smooth(T.noise(w, h, 2.6 * unit, (seed, 4), 1), .975, .995) * .8
    st = smooth(T.noise(w, 1, 5 * unit, (seed, 5), 2), .86, .97) * .10
    k = np.clip((1 - g) + dirt + sp * .7 + st, 0, 1)
    p = T.paper(w, h, "white", seed % 7)
    return np.clip(p * np.array([.965, .96, .93]) * (1 - .93 * k[..., None]) + .035 * k[..., None], 0, 1).astype(np.float32)


class Board(Scene):
    """spec: wall 'felt'|'cloth'|'cork'|'kraft'|'desk', title, items [{kind, ...}], links [{from, to, cue}], path [{item, zoom, tilt, turn, cue}], tilt, turn.
    kinds: photo {image, name, role, caption}, page {org, title, body, meta | image}, clipping {headline, body}, note {text}, strip {text}."""
    corner, vig = .75, .60
    KINDS = {"photo": 470, "page": 400, "clipping": 440, "note": 270, "strip": 400}

    def build(self):
        s = self.s
        its = s["items"]
        if not 2 <= len(its) <= 12:
            raise StoryError(f"{s['id']}: a board holds 2 to 12 items; this one has {len(its)}")
        self.wall = s.get("wall", self.show.get("art", {}).get("wall", "felt" if self.th["name"] == "vox" else "night"))
        self.path_ = s.get("path", [])
        for p in self.path_:
            if "item" in p and not 0 <= p["item"] < len(its):
                raise StoryError(f"{s['id']}: path asks for item {p['item']}; items are counted from 0 to {len(its) - 1}")
        n, rows = len(its), 1 if len(its) <= 3 else 2 if len(its) <= 8 else 3
        self.items = []
        for i, it in enumerate(its):
            k = it.get("kind", "photo" if it.get("image") else "page")
            if k not in self.KINDS:
                raise StoryError(f"{s['id']}: item kind {k!r}; use one of {list(self.KINDS)}")
            rot = it.get("rot", (hsh(self.seed, i, 3) - .5) * 6)
            z = max([float(p.get("zoom", 0)) or 2.0 for p in self.path_ if p.get("item") == i] + [1.15])
            o = self.item(k, it, i, float(it.get("w", self.KINDS[k])), clamp(z * 1.05, 1.1, 2.5))
            at = float(it["at"]) if "at" in it else self.cue(it["cue"], None) if it.get("cue") else -1
            if at is None:
                raise StoryError(f"{s['id']}: the words {it['cue']!r} are not in this scene's 'say'")
            self.items.append(dict(o, rot=rot, at=at, spec=it))
            if at >= 0:
                self.sfx(at, "paper", .4, .7)
                self.sfx(at + .22, "thud", .2, .35)
        self._hang(rows)
        x0 = min(o["x"] - o["w"] / 2 for o in self.items)
        x1 = max(o["x"] + o["w"] / 2 for o in self.items)
        y0 = min(o["y"] - o["h"] / 2 for o in self.items)
        y1 = max(o["y"] + o["h"] / 2 for o in self.items)
        self._route((x0 + x1) / 2, (y0 + y1) / 2, clamp(min(W * .90 / (x1 - x0), H * .88 / (y1 - y0)), .45, 1.3))
        a = self.cam.span(self.dur, 80)
        k = min(1.0, 4600 / (a[2] - a[0]))
        self.bg, self.area = to_skia(T.table(int((a[2] - a[0]) * k), int((a[3] - a[1]) * k), self.wall, 3)), a
        self._links()
        self._item_marks()

    def _hang(self, rows):
        """Packed the way a person hangs a wall: even gaps, nothing on a grid, no two edges in line."""
        rs = [self.items[i::rows] for i in range(rows)]
        ws = [sum(o["w"] for o in r) + 62 * (len(r) - 1) for r in rs]
        hs = [max(o["h"] + (o["tag"][2] * .7 if o["tag"] else 0) for o in r) for r in rs]
        y = -(sum(hs) + 46 * (rows - 1)) / 2
        for k, r in enumerate(rs):
            gap = 62 + min(max(ws) - ws[k], 150 * (len(r) - 1)) / max(len(r) - 1, 1)
            x = -(ws[k] + (gap - 62) * (len(r) - 1)) / 2
            for o in r:
                j = lambda q: hsh(self.seed, o["w"], o["h"], q) - .5
                slack = hs[k] - o["h"] - (o["tag"][2] * .7 if o["tag"] else 0)
                o["x"] = float(o["spec"].get("x", x + o["w"] / 2 + j(1) * 26))
                o["y"] = float(o["spec"].get("y", y + o["h"] / 2 + slack * (.5 + j(2) * .5) + j(3) * 16))
                x += o["w"] + gap
            y += hs[k] + 46

    # ---- what hangs there
    def item(self, k, it, i, w, U):
        vox, seed = self.th["name"] == "vox", (self.seed, i)
        lay, mn = None, self.show["lang"] == "mn"
        if k in ("page", "clipping") and not it.get("image") and not self.s.get("source"):
            raise StoryError(f"{self.s['id']}: a typed page or clipping needs the scene's 'source': quote it exactly and say where it is from")
        if k == "photo" or it.get("image"):
            a = self.pic(it)[..., :3]
            if k == "photo":
                b, foot = 13, 13 if not it.get("caption") else 54
                iw = int((w - 2 * b) * U)
                a = cover(a, iw, int(iw * it.get("ratio", clamp(a.shape[0] / a.shape[1], .62, 1.3))), it.get("focus", (.5, .5)))
                if not it.get("color"):
                    a = np.clip(T.tone(lum(a), .01, .985, .95)[..., None] * np.array([.93, .92, .885]) + np.array([.05, .048, .047]), 0, 1).astype(np.float32)
                a = a * T.vignette(a.shape[1], a.shape[0], .2)[..., None] + T.grain(a.shape[1], a.shape[0], seed, .8)[..., None] * .02
                B, F = int(b * U), int(foot * U)
                img = T.paper(a.shape[1] + 2 * B, a.shape[0] + B + F, "white", 20 + i)
                img[B:B + a.shape[0], B:B + a.shape[1]] = a
                if it.get("caption"):
                    f = "hand" if vox else "sans-b"
                    fs, _ = Y.fit(it["caption"], f, w - 40, 44, 32, 15)
                    L = Y.Layout()
                    L.para(it["caption"], 20, 0, w - 40, f, fs, "#26262a", 1, "center")
                    for q in L.words:
                        q.y = (B + a.shape[0]) / U + foot / 2 + fs * .25
                    img = Y.print_layout(L, img, U, self.seed, rough=.4)
                edges = ""
            else:
                img = fit_width(a, int(w * U))
                img = xerox(img, U, hash(seed) % 997) if it.get("xerox", vox and self.wall in ("felt", "cloth")) else img
                edges = "tblr" if k == "clipping" else ""
        elif k in ("note", "strip"):
            f = ("hand" if k == "note" else "type") if vox else "sans-b"
            L = Y.Layout()
            if k == "note":
                size, ln = Y.fit(it["text"], f, w - 44, 200, 46, 22, 1.05)
                h = max(150, len(ln) * size * 1.05 + 56)
                L.para(it["text"], 22, (h - len(ln) * size * 1.05) / 2, w - 44, f, size, "#1d1d22", 1.05, "center")
                base = T.paper(int(w * U), int(h * U), "white", 9) * np.array(rgb({"yellow": "#f6dd6a", "white": "#f3f0e6", "pink": "#eeb3ac", "blue": "#b7cfe0"}.get(it.get("color", "yellow"), "#f6dd6a")), np.float32) / 255 * 1.03
            else:
                ls = str(it["text"]).split("\n")
                w = max(Y.width(q.upper() if n == 0 else q, f if n == 0 else "serif-i", 30 if n == 0 else 26) for n, q in enumerate(ls)) + 44
                h, y = 30 + 38 * len(ls), 17
                for n, q in enumerate(ls):
                    y = 17 + 38 * n
                    L.para(q.upper() if n == 0 else q, 22, y, w - 40, f if n == 0 else "serif-i" if vox else "sans-sb", 30 if n == 0 else 26, "#101010")
                base = T.paper(int(w * U), int(h * U), "white", 8)
            img, edges, lay = Y.print_layout(L, np.clip(base, 0, 1).astype(np.float32), U, self.seed, rough=.6), "", L
        else:
            h, m, L = w * it.get("ratio", 1.30 if k == "page" else 1.02), 34, Y.Layout()
            y, f = 44, "type" if k == "page" else "serif"
            if it.get("org"):
                y = L.para(it["org"].upper(), m, y, w - 2 * m, "type" if k == "page" else "sans-b", 13, "#1a1a1a", 1.3, "center" if k == "page" else "left", .05) + 8
            ttl = it.get("title") or it.get("headline")
            if ttl:
                fn = "cond" if k == "page" else "serif-b"
                size, _ = Y.fit(ttl, fn, w - 2 * m, 130, 38 if k == "page" else 46, 20, 1.08)
                y = L.para(ttl, m, y, w - 2 * m, fn, size, "#000000", 1.08, "center" if k == "page" else "left") + 8
            if it.get("meta"):
                y = L.para(it["meta"], m, y, w - 2 * m, f, 13, "#333333", 1.3, "center" if k == "page" else "left") + 6
            L.rule(m, y, w - 2 * m, 1.4)
            y += 14
            if it.get("body"):
                size, ln = Y.fit(it["body"], f, w - 2 * m, h - y - 30, 21, 12, 1.42)
                y = L.para(it["body"], m, y, w - 2 * m, f, size, "#000000", 1.42) + 12
            base = T.paper(int(w * U), int(h * U), "white" if k == "page" else "newsprint", i + 3, show_through=False)
            img = Y.print_layout(L, base, U, self.seed, rough=.8)
            if h - y > 60:  # the rest of the page is out of focus on purpose: it never pretends to be a quote
                g = greek(w - 2 * m, h - y - 30, 13, seed, U, mn, 1.42, f)
                yy = int(y * U)
                xx = int(m * U)
                g = g[:img.shape[0] - yy, :img.shape[1] - xx]
                img[yy:yy + g.shape[0], xx:xx + g.shape[1]] *= 1 - .74 * g[..., None]
            if k == "page" and vox:
                img = xerox(img, U, int(hsh(seed) * 997), .8)
            edges, lay = "tblr" if k == "clipping" else "", L
        hh = img.shape[0] / U
        o = finish_sheet(img, U, seed, self.th, fold=False, tear=edges, margin=30, specks=.2)
        tag = self.tag(it["name"], it.get("role"), U) if it.get("name") else None
        return dict(im=self.lift(o, U, 10), U=U, w=img.shape[1] / U, h=hh, lay=lay, tag=tag, kind=k)

    def tag(self, name, role=None, U=2.0, size=25):
        """A name typed on a strip of paper: NAME in capitals, what they are in italics."""
        f, g = ("type", "serif-i") if self.th["name"] == "vox" else ("sans-blk", "sans-sb")
        nm = name.upper()
        w = max(Y.width(nm, f, size, .02), Y.width(role, g, size * .92) if role else 0) + size * 1.3
        h = size * (2.75 if role else 1.65)
        L = Y.Layout()
        L.para(nm, size * .65, size * .48, w, f, size, "#0c0c0c", track=.02)
        if role:
            L.para(role, size * .65, size * 1.62, w, g, size * .92, "#1c1c1c")
        img = Y.print_layout(L, T.paper(int(w * U), int(h * U), "white", 5), U, self.seed, rough=.5)
        return self.lift(finish_sheet(img, U, (self.seed, name), self.th, fold=False, margin=14, specks=.1), U, 5), w, h, U

    # ---- where the camera goes
    def _whole(self, st, until):
        """The whole wall in the middle of the frame, name tags included, as seen by a camera that leans and turns."""
        g = []
        for o in self.items:
            a, x, y = math.radians(o["rot"]), o["w"] / 2, o["h"] / 2
            for u, v in ((-x, -y), (x, -y), (-x, y + (o["tag"][2] * .7 if o["tag"] else 0)), (x, y + (o["tag"][2] * .7 if o["tag"] else 0))):
                g.append((o["x"] + u * math.cos(a) - v * math.sin(a), o["y"] + u * math.sin(a) + v * math.cos(a)))
        hh = .83 if self.s.get("source") else .88  # the source line keeps its strip at the foot
        for _ in range(6):
            q, _k = Drone(W, H, [Stop(0, st.x, st.y, st.z, st.tilt, st.turn)], 0, 0, self.seed % 7).project(0, g)
            lo, hi = q.min(0), q.max(0)
            st.z = clamp(st.z * min(W * .88 / (hi[0] - lo[0]), H * hh / (hi[1] - lo[1])), .4, 1.3)
            dx, dy, a = (lo[0] + hi[0] - W) / 2 / st.z, (lo[1] + hi[1] - H * (hh + .11)) / 2 / st.z, math.radians(-st.turn)
            st.x, st.y = st.x + dx * math.cos(a) - dy * math.sin(a), st.y + dx * math.sin(a) + dy * math.cos(a)
        st.z /= 1 + self.drift * until  # the camera creeps in while it waits; the edges must still be there at the end

    def _route(self, cx, cy, z0):
        s = self.s
        sd = 1 if hsh(self.seed, "t") < .5 else -1
        st, n, last = [Stop(0, cx - sd * 70 / z0, cy, z0 * 1.02, float(s.get("tilt", 16)), float(s.get("turn", -5 * sd)))], len(self.path_), 0
        if not n:
            st.append(Stop(self.dur, cx + sd * 50 / z0, cy, z0 * 1.13, max(float(s.get("tilt", 16)) - 8, 0), float(s.get("turn", -5 * sd)) + 5 * sd, self.dur - .2))
        for i, p in enumerate(self.path_):
            t = float(p["at"]) if "at" in p else self.cue(p["cue"], None) if p.get("cue") else None
            if p.get("cue") and t is None:
                raise StoryError(f"{s['id']}: the words {p['cue']!r} are not in this scene's 'say', so the camera does not know when to go")
            t = t + .2 if t is not None and "at" not in p else t if t is not None else last + (self.dur - 1.0 - last) / (n - i)
            if t - last < .7 or t > self.dur - .25:
                raise StoryError(f"{s['id']}: stop {i + 1} of the path comes at {t:.1f}s; leave 0.7s between stops and end before {self.dur:.1f}s")
            if "item" in p:
                o = self.items[p["item"]]
                z = float(p.get("zoom", clamp(min(W * .62 / o["w"], H * .72 / (o["h"] + (70 if o["tag"] else 0))), 1, 2.6)))
                dy = 24 if o["tag"] else 0
                st.append(Stop(t, o["x"], o["y"] + dy, z, float(p.get("tilt", 8 + 8 * hsh(self.seed, i, "a"))), float(p.get("turn", -o["rot"] * .7 + 2.5 * sd)), p.get("dur")))
            else:
                st.append(Stop(t, p.get("x", cx), p.get("y", cy), float(p.get("zoom", z0 * 1.04)), float(p.get("tilt", 14)), float(p.get("turn", 4 * sd)), p.get("dur")))
            st[-1].item = p.get("item")
            sd, last = -sd, t
        st[0].item = None
        ends = [q.t for q in st[1:]] + [self.dur]
        self._whole(st[0], ends[0])
        if not n:  # no stops: a slow step closer, and the wall still fits at the end
            self._whole(st[1], self.dur)
            st[0].z *= .93
        for p, q, end in zip(self.path_, st[1:], ends[1:]):
            if not {"item", "x", "y", "zoom"} & set(p):
                self._whole(q, end)
        self.cam = Drone(W, H, st, self.drift, .35 * sd, self.seed % 7)
        for t0, t1, a, b, f in self.cam.seg:
            if n:
                self.sfx(t0 + .05, "whoosh", max(t1 - t0, .5), .26)

    def _links(self):
        self.strings = []
        for i, l in enumerate(self.s.get("links", [])):
            try:
                a, b = self.items[l["from"]], self.items[l["to"]]
            except (IndexError, TypeError, KeyError):
                raise StoryError(f"{self.s['id']}: a link joins two items by number, counted from 0") from None
            at = float(l["at"]) if "at" in l else self.cue(l.get("cue"), max(.9 + .5 * i, a["at"] + .5, b["at"] + .5))
            up, dn = (a, b) if a["y"] < b["y"] else (b, a)
            deep = dn["y"] - up["y"] > max(up["h"] * .5, abs(dn["x"] - up["x"]) * .8)  # one hangs under the other: leave from its foot, never across the face in it
            p, q = np.array(self.hook(a, deep and a is up)), np.array(self.hook(b, deep and b is up))
            if deep:
                up["foot"] = True
            k = np.linspace(0, 1, 40)[:, None]
            sag = min(np.hypot(*(q - p)) * .07, 60)
            pts = p * (1 - k) + q * k + np.array([0, 4 * sag]) * k * (1 - k)
            path = skia.Path()
            path.addPoly([skia.Point(float(x), float(y)) for x, y in pts], False)
            self.strings.append((path, at, {l["from"], l["to"]}))
            self.sfx(at, "pen", .5, .45)
            self.sfx(at + .5, "tick", .05, .9)

    def hook(self, o, foot=False):
        a = math.radians(o["rot"])
        d, e = (o["h"] / 2 - 11, o["w"] * .42) if foot else (11 - o["h"] / 2, 0)  # the foot pin stands beside the name tag
        return o["x"] - math.sin(a) * d + math.cos(a) * e, o["y"] + math.cos(a) * d + math.sin(a) * e

    def _item_marks(self):
        for i, o in enumerate(self.items):
            o["marks"] = []
            m = o["spec"].get("mark")
            if not m:
                continue
            if "on" in m and o["lay"]:
                try:
                    bs = o["lay"].find(m["on"])
                except KeyError as e:
                    raise StoryError(f"{self.s['id']}: {e.args[0]}. Marks must repeat the words exactly as printed") from None
            elif "box" in m:
                x0, y0, x1, y1 = m["box"]
                bs = [(x0 * o["w"], y0 * o["h"], x1 * o["w"], y1 * o["h"])]
            else:
                raise StoryError(f"{self.s['id']}: a mark on a board item needs 'on' (typed words) or 'box' (on a picture)")
            seen = [q.t for q in self.cam.st if getattr(q, "item", None) == i]
            at = float(m["at"]) if "at" in m else self.cue(m.get("cue", m.get("on")), None)
            at = at if at is not None else (seen[0] + .15 if seen else 1.2)
            at = max(at, seen[0] - .1 if seen else 0)
            kind = m.get("kind", "highlight")
            for j, b in enumerate(bs):
                k = M.make(kind, b, (self.seed, i, j), m.get("color", self.th["hl"] if kind == "highlight" else self.th["pen"]), o["U"], **({} if kind == "highlight" else {"wid": m.get("wid", 2.6)}))
                o["marks"].append((k, at))
                self.sfx(at, k.sound, k.dur, .8)
                at += k.dur + .08

    # ---- drawing
    def focus(self, t):
        """(item under the lens, how strongly the rest steps back)."""
        for t0, t1, a, b, f in self.cam.seg:
            if t0 <= t < t1:
                k = ease("inout", (t - t0) / (t1 - t0))
                return (getattr(b, "item", None), k) if k > .5 else (getattr(a, "item", None), 1 - k)
        last = [s for s in self.cam.st if s.t <= t]
        return getattr(last[-1], "item", None), 1.0

    def draw(self, c, t):
        c.clear(skia.ColorBLACK)
        q = step(t)
        x0, y0, x1, y1 = self.area
        i, k = self.focus(t)
        k = k if i is not None else 0
        c.save()
        c.concat(self.cam.skia(t))
        c.drawImageRect(self.bg, skia.Rect.MakeLTRB(x0, y0, x1, y1), LINEAR)
        for j, o in enumerate(self.items):
            if j != i:
                self._item(c, o, q, t)
        self._yarn(c, t, None)
        if k:
            c.drawRect(skia.Rect.MakeLTRB(x0, y0, x1, y1), paint("#000000", .52 * clamp(k * 2 - 1)))
        if i is not None:
            self._item(c, self.items[i], q, t)
            self._yarn(c, t, i)
            self._corners(c, self.items[i], clamp(k * 2 - 1), t)
        c.restore()
        if self._tb:
            self.draw_title(c, t)

    def _item(self, c, o, q, t):
        if q < o["at"] - 1e-6:
            return
        k = prog(q, o["at"], .42, "out") if o["at"] >= 0 else 1
        c.save()
        c.translate(o["x"] + (1 - k) * 50, o["y"] - (1 - k) * 80)
        c.rotate(o["rot"] + (1 - k) * 6)
        c.scale(lerp(1.22, 1, k), lerp(1.22, 1, k))
        put(c, o["im"], 0, 0, 1 / o["U"], 0, clamp(k * 4 + .3))
        c.translate(-o["w"] / 2, -o["h"] / 2)
        for m, at in o["marks"]:
            m.draw(c, clamp((t - at) / m.dur))
        if o["tag"]:
            im, w, h, U = o["tag"]
            kk = prog(q, o["at"] + .25, .3) if o["at"] >= 0 else 1
            put(c, im, o["w"] * .5 + (hsh(w) - .5) * 40, o["h"] + h * .22, 1 / U, -2.2 + 3 * hsh(w, 2), kk)
        self._fix(c, o)
        c.restore()

    def _fix(self, c, o):
        f = o["spec"].get("fix", "none" if o["kind"] == "strip" else "pin" if self.wall == "cork" or self.s.get("links") else "tape" if hsh(self.seed, o["x"]) < .5 and o["kind"] in ("photo", "clipping") else "none")
        x, y = o["w"] / 2, 11
        if f == "pin" or o.get("foot"):
            self._pin(c, x, y)
        if o.get("foot"):
            self._pin(c, o["w"] * .92, o["h"] - 11)
        if f == "pin":
            return
        elif f == "tape":
            c.save()
            c.translate(x, 3)
            c.rotate((hsh(o["x"], 4) - .5) * 9)
            c.drawRect(skia.Rect.MakeXYWH(-46, -14, 92, 28), paint("#e9dfb6", .62))
            for e in (-46, 42):
                c.drawRect(skia.Rect.MakeXYWH(e, -14, 4, 28), paint("#fffbe6", .35))
            c.restore()
        elif f == "clip":
            p = skia.Path()
            p.moveTo(x - 90, 26).lineTo(x - 90, -12).arcTo(skia.Rect.MakeXYWH(x - 90, -24, 22, 22), 180, 180, False).lineTo(x - 68, 44).arcTo(skia.Rect.MakeXYWH(x - 84, 36, 16, 16), 0, 180, False).lineTo(x - 84, -4)
            c.drawPath(p, paint("#000000", .3, Style=skia.Paint.kStroke_Style, StrokeWidth=5))
            c.drawPath(p, paint("#b9bcc0", 1, Style=skia.Paint.kStroke_Style, StrokeWidth=3.4))

    @staticmethod
    def _pin(c, x, y):
        s = paint("#000000", .45)
        s.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 3))
        c.drawCircle(x + 6, y + 9, 8, s)
        c.drawCircle(x, y, 9.5, paint("#8f1510"))
        c.drawCircle(x - .8, y - 1.2, 8, paint("#d4322a"))
        c.drawCircle(x - 3, y - 3.5, 2.4, paint("#ffffff", .75))

    def _yarn(self, c, t, i):
        for p, at, ends in self.strings:
            k = prog(t, at, .55, "inout")
            if k <= 0 or (i is not None and i not in ends):
                continue
            sh = paint("#000000", .38, Style=skia.Paint.kStroke_Style, StrokeWidth=5)
            sh.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 3))
            th = paint("#b3211a", 1, Style=skia.Paint.kStroke_Style, StrokeWidth=4.6, StrokeCap=skia.Paint.kRound_Cap)
            tw = paint("#ef7a6c", .8, Style=skia.Paint.kStroke_Style, StrokeWidth=1.7)
            tr = skia.TrimPathEffect.Make(0, max(k, 1e-3)) if k < 1 else None
            c.save()
            c.translate(6, 12)
            if tr:
                sh.setPathEffect(tr)
            c.drawPath(p, sh)
            c.restore()
            if tr:
                th.setPathEffect(tr)
            c.drawPath(p, th)
            if k >= 1:
                tw.setPathEffect(skia.DashPathEffect.Make([4, 5], 0))
                c.drawPath(p, tw)

    def _corners(self, c, o, k, t):
        """Thin viewfinder corners close round what we are meant to look at."""
        if k <= 0 or self.s.get("frame") is False:
            return
        c.save()
        c.translate(o["x"], o["y"] + (o["tag"][2] * .3 if o["tag"] else 0))
        c.rotate(o["rot"])
        g = lerp(70, 24, ease("out", k))
        w, h, L = o["w"] / 2 + g, o["h"] / 2 + g + (o["tag"][2] * .3 if o["tag"] else 0), 34
        p = paint("#f4f0e4", .9 * k, Style=skia.Paint.kStroke_Style, StrokeWidth=2.2)
        for sx in (-1, 1):
            for sy in (-1, 1):
                a = skia.Path()
                a.moveTo(sx * (w - L), sy * h).lineTo(sx * w, sy * h).lineTo(sx * w, sy * (h - L))
                c.drawPath(a, p)
        c.restore()


class Detail(Scene):
    """Look at this thing. One picture or page, and the camera goes to each detail as it is named.
    spec: image | pdf + page, crop, points [{x, y, r, label, role, ring, zoom, cue}], color, border, table, tilt, turn."""
    corner, vig = .7, .58

    def build(self):
        s = self.s
        pts = s["points"]
        if not 1 <= len(pts) <= 5:
            raise StoryError(f"{s['id']}: give 1 to 5 points to look at")
        if s.get("pdf"):
            a, _, _, _ = pdf_page(self.show["dir"] / s["pdf"], int(s.get("page", 1)), 1200)
        else:
            a = self.pic(s)[..., :3]
        ar = a.shape[1] / a.shape[0]
        self.w = min(1560, 900 * ar)
        self.h = self.w / ar
        zs = [float(p.get("zoom", 2.3)) for p in pts]
        U = clamp(min(max(zs), a.shape[1] / self.w * 1.5), 1, 2.8)
        if max(zs) > a.shape[1] / self.w * 2.6:
            raise StoryError(f"{s['id']}: the picture is {a.shape[1]} px wide, too small for zoom {max(zs)}; use a larger file or zoom {a.shape[1] / self.w * 2.6:.1f} at most")
        a = cv2.resize(a, (int(self.w * U), int(self.h * U)), interpolation=cv2.INTER_AREA if a.shape[1] > self.w * U else cv2.INTER_CUBIC)
        a = np.clip(a, 0, 1).astype(np.float32)
        if not s.get("color", bool(s.get("pdf"))):
            a = np.clip(T.tone(lum(a), .01, .985, .95)[..., None] * np.array([.94, .925, .885]) + np.array([.045, .043, .042]), 0, 1).astype(np.float32)
        a = a + T.grain(a.shape[1], a.shape[0], self.seed, .8)[..., None] * .018
        b = int(s.get("border", 22) * U)
        img = T.paper(a.shape[1] + 2 * b, a.shape[0] + 2 * b, "white", 12)
        img[b:b + a.shape[0], b:b + a.shape[1]] = a
        self.im, self.U = self.lift(finish_sheet(np.clip(img, 0, 1), U, self.seed, self.th, fold=False, margin=46, specks=.1), U, 18), U
        sd = 1 if hsh(self.seed, "t") < .5 else -1
        st, self.spots, last, n = [Stop(0, 0, 0, 1.0, float(s.get("tilt", 14)), float(s.get("turn", -3.5 * sd)))], [], 0, len(pts)
        for i, (p, z) in enumerate(zip(pts, zs)):
            x, y = (p["x"] - .5) * self.w, (p["y"] - .5) * self.h
            t = float(p["at"]) if "at" in p else self.cue(p.get("cue", p.get("label")), None)
            t = t if t is not None else last + (self.dur - 1.1 - last) / (n - i)
            if t - last < .8 or t > self.dur - .5:
                raise StoryError(f"{s['id']}: point {i + 1} comes at {t:.1f}s; leave 0.8s between points and half a second at the end")
            r = float(p.get("r", .07)) * self.w
            side = {"left": -1, "right": 1}.get(p.get("side"), -1 if p["x"] > .62 else 1)
            tag = None
            if p.get("label"):  # printed at full size, laid down small: the camera will be close when it is read
                im, tw, th, u = Board.tag(self, p["label"], p.get("role"), 2.2, 34)
                tag = im, tw / z, th / z, u * z
            off = side * (r + 70 / z + (tag[1] / 2 if tag else 0))
            st.append(Stop(t, x + (off * .45 if tag else 0), y - 20 / z, z, float(p.get("tilt", 6)), float(p.get("turn", 2.5 * sd)), p.get("dur")))
            ring = M.circle(x - r, y - r * .86, x + r, y + r * .86, seed=(self.seed, i), col=p.get("color", self.th["pen"]), wid=5.5 / z, unit=min(2 * z, 5)) if p.get("ring", True) else None
            self.spots.append(dict(x=x, y=y, r=r, t=t, ring=ring, tag=tag, tx=x + off, ty=y - r * .9 - 46 / z, side=side, z=z))
            if ring:
                self.sfx(t + .05, "pen", ring.dur, .8)
            sd, last = -sd, t
        if s.get("back"):
            st.append(Stop(self.dur - .4, 0, 0, 1.0, 8, 0))
        self.cam = Drone(W, H, st, self.drift, .35 * sd, self.seed % 7)
        for t0, t1, *_ in self.cam.seg:
            self.sfx(t0 + .05, "whoosh", max(t1 - t0, .5), .28)
        g = self.cam.span(self.dur, 80)
        self.tab, self.area = to_skia(T.table(int(g[2] - g[0]), int(g[3] - g[1]), s.get("table", "desk" if self.th["name"] == "vox" else "night"), 3)), g

    def draw(self, c, t):
        c.clear(skia.ColorBLACK)
        q = step(t)
        c.save()
        c.concat(self.cam.skia(t))
        R = skia.Rect.MakeLTRB(*self.area)
        c.drawImageRect(self.tab, R, LINEAR)
        put(c, self.im, 0, 0, 1 / self.U)
        on = [p for p in self.spots if t >= p["t"] - .35]
        if on and self.s.get("spot", True):  # everything else steps back
            p = on[-1]
            k = prog(t, p["t"] - .35, .6, "inout")
            a = skia.Path()
            a.addRect(R)
            a.addOval(skia.Rect.MakeXYWH(p["x"] - p["r"] * 1.42, p["y"] - p["r"] * 1.28, p["r"] * 2.84, p["r"] * 2.56))
            a.setFillType(skia.PathFillType.kEvenOdd)
            d = paint("#000000", .36 * k)
            d.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, p["r"] * .22))
            c.drawPath(a, d)
        for i, p in enumerate(self.spots):
            nxt = self.spots[i + 1]["t"] - .4 if i + 1 < len(self.spots) else 1e9
            if self.s.get("back"):
                nxt = 1e9
            al = 1 - prog(t, nxt, .3, "linear")
            if t < p["t"] or al <= 0:
                continue
            if p["ring"]:
                p["ring"].draw(c, clamp((t - p["t"] - .05) / p["ring"].dur), al)
            if p["tag"]:
                im, w, h, U = p["tag"]
                k = prog(q, p["t"] + .3, .3, "out")
                x1, y1 = p["tx"] - p["side"] * w / 2, p["ty"]
                x0, y0 = p["x"] + p["side"] * p["r"] * .78, p["y"] - p["r"] * .62
                if k > 0:
                    for wd, col, o in ((5.5, "#000000", .4), (3.2, "#f6f2e6", 1)):
                        c.drawLine(x0, y0, lerp(x0, x1, k), lerp(y0, y1, k), paint(col, o * al, StrokeWidth=wd / p["z"]))
                    c.drawCircle(x0, y0, 7 / p["z"], paint("#f6f2e6", al))
                    kk = prog(q, p["t"] + .5, .25, "back")
                    put(c, im, p["tx"], p["ty"], lerp(.9, 1, kk) / U, -1.5, clamp(kk * 2) * al)
        c.restore()
        if self._tb:
            self.draw_title(c, t)
