"""The map as a place you fly over: stops, tilt, orbit, colour that spreads, things that travel, old maps laid over the new one.
Used for every map that has one of the fields in FLY; the plain push-in map lives in maps.py."""
from __future__ import annotations
import math
import cv2
import numpy as np
import skia
from . import icons as I
from . import marks as M
from . import textures as T
from . import type as Y
from .camera import Drone, Stop
from .core import LINEAR, blur, cached, clamp, ease, hsh, lerp, paint, prog, render_rgba, rgb, smooth, step, to_skia
from .maps import FILL, Map, Proj, dem, shapes
from .stage import FPS, H, W, StoryError

FLY = {"path", "look", "routes", "overlays", "tilt", "turn", "title"}
LOOKS = {  # sea, land by height in metres, borders, rivers, names, sea names, haze
    "terrain": dict(sea="#1d252d", land=[(0, "#4d5451"), (1500, "#565b55"), (4500, "#6d6d64")], line="#e6e3d9", water="#232d36", name="#f7f3e8", seaname="#9fb4c4", haze="#12171c", lit=(.40, 1.2)),
    "atlas": dict(sea="#2c72b5", land=[(0, "#9fb565"), (250, "#bcc678"), (700, "#e0d79a"), (1500, "#e6c98a"), (2800, "#cf9f6c"), (4500, "#f3ece0")], line="#3b2f28", water="#2c72b5", name="#1d1713", seaname="#e4f0f8", haze="#bcd0dc", lit=(.46, 1.06)),
    "paper": dict(sea="#17191d", land=[(0, "#d9d4c8"), (1500, "#d0cabb"), (4500, "#efeae0")], line="#3d3a36", water="#8d9294", name="#191613", seaname="#a9b1b6", haze="#101215", lit=(.44, 1.10)),
    "night": dict(sea="#0b1722", land=[(0, "#26332c"), (600, "#333d31"), (1800, "#4b4c3f"), (4500, "#8b8b80")], line="#d5ecf5", water="#1d4256", name="#f4f6ee", seaname="#6fa3ba", haze="#05080b", lit=(.26, 1.48)),
}
BOLD = {"red": "#c9281c", "green": "#3f8a4d", "purple": "#7a55a0", "gold": "#e0a224", "blue": "#2e6fb5", "teal": "#2b8d86", "verm": "#e8573a", "white": "#efeadf", "black": "#1a1a1c"}


def pick(s, show):
    return (Flight if FLY & set(s) else Map)(s, show)


def smooth_line(p, n=14):
    """Catmull-Rom through the points: a route drawn by a steady hand."""
    p = np.asarray(p, float)
    if len(p) < 3:
        return np.linspace(p[0], p[-1], n * 4)
    q = np.concatenate([[2 * p[0] - p[1]], p, [2 * p[-1] - p[-2]]])
    t = np.linspace(0, 1, n, endpoint=False)[:, None]
    out = [.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t ** 2 + (3 * b - a - 3 * c + d) * t ** 3) for a, b, c, d in zip(q, q[1:], q[2:], q[3:])]
    return np.concatenate(out + [p[-1:]])


def great(a, b, n=40):
    """The shortest way over the globe, as lon/lat points."""
    f = lambda q: np.array([math.cos(math.radians(q[1])) * math.cos(math.radians(q[0])), math.cos(math.radians(q[1])) * math.sin(math.radians(q[0])), math.sin(math.radians(q[1]))])
    u, v = f(a), f(b)
    w = math.acos(clamp(float(u @ v), -1, 1)) or 1e-6
    k = np.linspace(0, 1, n)[:, None]
    p = (np.sin((1 - k) * w) * u + np.sin(k * w) * v) / math.sin(w)
    return np.stack([np.degrees(np.arctan2(p[:, 1], p[:, 0])), np.degrees(np.arcsin(np.clip(p[:, 2], -1, 1)))], 1)


class Flight(Map):
    """spec, on top of the map's own: look, tilt, turn (the opening view), path [{lon, lat, zoom, tilt, turn, cue, at, dur} or {route: n}],
    highlight + style fill|hatch|outline, grow [lon, lat], lift, until, keep; routes [{points, icon, color, arc, dash, cue, dur, label}];
    overlays [{image, points [[x, y, lon, lat], ...], cue, until, alpha}]."""
    corner, vig, U = .6, .62, 1.5

    def build(self):
        s = self.s
        if s.get("to"):
            raise StoryError(f"{s['id']}: use either 'to' or 'path'; 'path' does what 'to' does and more")
        span, ez = float(s["span_km"]), self.th["name"] == "ez"
        if not 60 <= span <= 15000:
            raise StoryError(f"{s['id']}: span_km must be between 60 and 15000")
        name = s.get("look", self.show.get("art", {}).get("map", "terrain"))
        if name not in LOOKS:
            raise StoryError(f"{s['id']}: look {name!r} is not one of {list(LOOKS)}")
        self.L = dict(LOOKS[name], **(dict(sea="#0f1114", land=[(0, "#2b2e33"), (4500, "#3a3d42")], haze="#08090a", line="#9a958a") if ez and name == "terrain" else {}))
        self.light = sum(rgb(self.L["land"][0][1])) > 380
        self.pj, self.o = Proj(*s["center"], span / W), (0., 0.)
        self._routes()
        self._fly()
        x0, y0, x1, y1 = self.cam.span(self.dur)
        far = 1.72 * 6371 / (span / W)  # stay on this side of the globe
        self.rect = (max(x0, -far), max(y0, -far), min(x1, far), min(y1, far))
        self.zmax = max(k.z for k in self.cam.st)
        res = "10m" if span / self.zmax < 2600 else "50m"
        recs = shapes("admin_0_countries", res=res)
        self.iso = {}
        for r in recs:
            a = r.record.as_dict()
            self.iso[a["ADM0_A3"]] = r
            self.iso.setdefault(a["ISO_A3_EH"], r)
        self.pw, self.ph = 1e9, 1e9
        self._land(recs, res, span)
        self._colour(ez)
        self._names(ez)
        self._old()
        for i, p in enumerate(s.get("pins", [])):
            at = float(p.get("at", self.cue(p.get("cue", p.get("label")), 1.2 + .4 * i)))
            self.pins.append(dict(p, xy=self.xy(p["lon"], p["lat"]), at=at, end=self.until(p)))
            self.sfx(at, "tick", .05, 1.0)
            self.sfx(at + .03, "thud", .2, .22)
        self.cl = None
        if s.get("clouds", not self.light and span > 900):
            a = T.clouds(1700, 1100, self.seed % 6, 460, .58, .97)
            sh = .86 + .14 * T.noise(1700, 1100, 60, 3, 3)
            yy, xx = np.mgrid[0:1100, 0:1700].astype(np.float32)
            a = a * smooth(np.minimum(np.minimum(xx, 1699 - xx) / 1700, np.minimum(yy, 1099 - yy) / 1100), .01, .20)
            self.cl = (to_skia(np.dstack([np.repeat(sh[..., None], 3, 2), a * .66])), to_skia(np.dstack([np.zeros((1100, 1700, 3), np.float32), blur(a, 5) * .40])))

    # ---- where the camera goes
    def until(self, d):
        u = d.get("until")
        return 1e9 if u is None else float(u) if isinstance(u, (int, float)) else self.cue(u, 1e9)

    def _fly(self):
        s, sd = self.s, 1 if hsh(self.seed, "turn") < .5 else -1
        ps = s.get("path", [])
        if len(ps) > 6:
            raise StoryError(f"{s['id']}: {len(ps)} stops in one flight; six is the limit. Split the scene")
        stops, n, last = [Stop(0, 0, 0, 1.0, float(s.get("tilt", 0)), float(s.get("turn", 0)))], len(ps), 0
        for i, p in enumerate(ps):
            z = float(p.get("zoom", stops[-1].z if "route" in p else 2.2))
            if not .5 <= z <= 60:
                raise StoryError(f"{s['id']}: zoom {z} is outside 0.5 to 60")
            tilt = float(p.get("tilt", stops[-1].tilt if "route" in p else 46 if z >= 2.2 else 34 if z >= 1.35 else 0))
            if tilt > 62:
                raise StoryError(f"{s['id']}: tilt {tilt} looks at the horizon; 62 is the limit")
            turn = float(p.get("turn", stops[-1].turn + (sd * (9 + 5 * hsh(self.seed, i)) if tilt > 10 else -stops[-1].turn)))
            sd = -sd
            if "route" in p:  # ride along with whatever travels on that route
                if not 0 <= p["route"] < len(self.routes):
                    raise StoryError(f"{s['id']}: path asks for route {p['route']}, but there are {len(self.routes)}")
                r = self.routes[p["route"]]
                q0, a = r["at_f"](0), stops[-1]
                if math.hypot(q0[0] - a.x, q0[1] - a.y) > 3 or abs(z / a.z - 1) > .02:
                    stops.append(Stop(max(r["at"], a.t + .6), *q0, z, tilt, turn - 4))
                    r["at"] = stops[-1].t
                stops.append(Stop(r["at"] + r["dur"], *r["at_f"](1), z, tilt, turn, r["dur"], r["at_f"]))
            else:
                t = float(p["at"]) if "at" in p else self.cue(p["cue"], None) if p.get("cue") else None
                if p.get("cue") and t is None:
                    raise StoryError(f"{s['id']}: the words {p['cue']!r} are not in this scene's 'say', so the camera does not know when to go")
                t = .25 + t if t is not None and "at" not in p else t
                t = t if t is not None else last + (self.dur - 1.1 - last) * (1 / (n - i)) * (1 if n > 1 else .62)
                if t - stops[-1].t < .75:
                    raise StoryError(f"{s['id']}: stop {i + 1} comes {t - stops[-1].t:.1f}s after the one before; the eye needs 0.75s. Move its cue or drop a stop")
                x, y = self.xy(p["lon"], p["lat"])
                stops.append(Stop(t, x, y, z, tilt, turn, p.get("dur")))
            last = stops[-1].t
        if last > self.dur - .25:
            raise StoryError(f"{s['id']}: the camera arrives at {last:.1f}s but the scene ends at {self.dur:.1f}s")
        self.cam = Drone(W, H, stops, self.drift, .5 * (sd if stops[-1].tilt else 1), self.seed % 7)
        for t0, t1, a, b, f in self.cam.seg:
            if not b.rail:
                self.sfx(t0 + .05, "whoosh", max(t1 - t0, .6), clamp(.22 + .10 * abs(math.log(b.z / a.z)), .22, .5))

    def _routes(self):
        self.routes, self.pins = [], []
        for i, r in enumerate(self.s.get("routes", [])):
            pts = r["points"]
            if len(pts) < 2:
                raise StoryError(f"{self.s['id']}: a route needs at least two points")
            ll = great(*pts) if len(pts) == 2 else np.array(pts, float)
            p = np.array([self.xy(*q) for q in ll])
            p = p if len(pts) == 2 else smooth_line(p)
            cum = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
            f = lambda k, p=p, cum=cum: (float(np.interp(k * cum[-1], cum, p[:, 0])), float(np.interp(k * cum[-1], cum, p[:, 1])))
            at = float(r.get("at", self.cue(r.get("cue"), 1.0 + .5 * i)))
            d = float(r.get("dur", clamp(self.dur - at - .9, 1.2, 4.0)))
            icon = r.get("icon", "none")
            arc = float(r.get("arc", .20 if icon in ("plane", "jet", "rocket") else 0))
            col = BOLD.get(r.get("color", "red" if self.th["name"] == "vox" else "verm"), r.get("color"))
            im = None
            if icon not in ("none", "dot"):
                im = to_skia(I.stamp(icon, 64, "#1c1c1e", (self.seed, i), 2.0, 5))
            self.routes.append(dict(pts=p, L=cum[-1], at_f=f, at=at, dur=d, icon=icon, im=im, arc=arc, col=col, dash=r.get("dash", bool(arc)), label=r.get("label"), end=self.until(r)))
            self.sfx(at, "whoosh" if arc else "pen", d, .34 if arc else .55)

    def _at(self, h, k0):
        return float(h["at"]) if "at" in h else self.cue(h.get("cue", h.get("label")), k0)

    # ---- the ground, baked once per height the camera flies at
    def _land(self, recs, res, span):
        self.paths = [self.path(r.shape) for r in recs]
        self.wet = []
        if self.L["water"]:
            self.wet = [self.path(r.shape) for r in shapes("lakes", "physical", res)]
            self.riv = [] if span / self.zmax > 4200 else [self.line(r.shape) for r in shapes("rivers_lake_centerlines", "physical", res) if r.record.as_dict().get("scalerank", 9) <= (5 if span / self.zmax > 1200 else 8)]
        self.town = [] if span / self.zmax > 4200 and self.L["seaname"] != "#6fa3ba" else [self.path(r.shape) for r in shapes("urban_areas", "cultural", "50m" if span / self.zmax > 2600 else "10m")]
        x0, y0, x1, y1 = self.rect
        q = min(1.6, math.sqrt(15e6 / ((x1 - x0) * (y1 - y0))))
        self.tiles = [(*self.tile(self.rect, q, span, 1.0), self.rect, 0)]
        for st in self.cam.st:
            z = 1.9 * q
            while st.z > z * 1.12:
                hw, hu, hd = 1180 / z, (760 + 9 * st.tilt) / z, 660 / z
                a = math.radians(abs(st.turn))
                hw, hu, hd = hw + hu * math.sin(a), hu + hw * math.sin(a) * .5, hd + hw * math.sin(a) * .5
                r = (st.x - hw, st.y - hu, st.x + hw, st.y + hd)
                if not any(abs(r[0] - t[2][0]) < hw * .25 and abs(r[1] - t[2][1]) < hu * .25 and abs(t[3] - z) < .1 for t in self.tiles):
                    self.tiles.append((*self.tile(r, min(z * 2.1, math.sqrt(9e6 / ((r[2] - r[0]) * (r[3] - r[1])))), span, z, True), r, z))
                z *= 2.3
        self.tiles.sort(key=lambda t: t[3])

    def line(self, shp):
        p, pts = skia.Path(), np.array(shp.points)
        parts = list(shp.parts) + [len(pts)] if len(pts) else []
        for a, b in zip(parts, parts[1:]):
            x, y, c = self.pj.fwd(pts[a:b, 0], pts[a:b, 1])
            if (c > -.3).all() and len(x) > 1:
                p.addPoly([skia.Point(float(u), float(v)) for u, v in zip(x, y)], False)
        return p

    def near(self, paths, r, q):
        """The same outlines cut to one tile. Past about 30000 px the rasteriser overflows and land turns into sea."""
        out, m = [], 60
        for p in paths:
            b = p.getBounds()
            if max(b.width(), b.height()) * q < 16000:
                out.append(p)
                continue
            c = skia.Path()
            for v in self.rings[id(p)]:
                for ax, lim, sg in ((0, r[0] - m, 1), (0, r[2] + m, -1), (1, r[1] - m, 1), (1, r[3] + m, -1)):
                    if not len(v):
                        break
                    w, d = np.roll(v, -1, 0), (v[:, ax] - lim) * sg
                    e = np.roll(d, -1)
                    k = np.where((d >= 0) != (e >= 0), d / np.where(d == e, 1, d - e), 0)
                    two = np.stack([v, v + (w - v) * k[:, None]], 1).reshape(-1, 2)
                    v = two[np.stack([d >= 0, (d >= 0) != (e >= 0)], 1).ravel()]
                if len(v) > 2:
                    c.addPoly([skia.Point(float(x), float(y)) for x, y in v], True)
            c.setFillType(skia.PathFillType.kEvenOdd)
            out.append(c)
        return out

    def path(self, shp):
        p, pts = skia.Path(), np.array(shp.points)
        parts = list(shp.parts) + [len(pts)]
        self.rings = getattr(self, "rings", {})
        keep = self.rings[id(p)] = []
        x0, y0, x1, y1 = self.rect
        for a, b in zip(parts, parts[1:]):
            x, y, c = self.pj.fwd(pts[a:b, 0], pts[a:b, 1])
            if (c < -.35).any() or x.max() < x0 - 50 or x.min() > x1 + 50 or y.max() < y0 - 50 or y.min() > y1 + 50:
                continue
            p.addPoly([skia.Point(float(u), float(v)) for u, v in zip(x, y)], True)
            keep.append(np.stack([x, y], 1))
        p.setFillType(skia.PathFillType.kEvenOdd)
        return p

    def tile(self, r, q, span, z, feather=False):
        """-> (ground, bare relief for tinting). q = px baked per plate px, z = the zoom it will be seen at."""
        x0, y0, x1, y1 = r
        w, h, L = int((x1 - x0) * q), int((y1 - y0) * q), self.L

        def land():
            g = .5 if q * span > 0 and w * h > 5e6 else 1.0
            gw, gh = int(w * g), int(h * g)
            yy, xx = np.mgrid[0:gh, 0:gw].astype(np.float64)
            lon, lat = self.pj.inv(xx / gw * (x1 - x0) + x0, yy / gh * (y1 - y0) + y0)
            km = span / W / (gw / (x1 - x0))
            e = blur(np.maximum(dem(lon, lat, int(clamp(round(math.log2(40075 / 256 / km) - .2), 1, 11))), 0), .8)
            gx, gy = cv2.Sobel(e, cv2.CV_32F, 1, 0, ksize=3) / 8, cv2.Sobel(e, cv2.CV_32F, 0, 1, ksize=3) / 8
            ex = 26 * (km / 2.2) ** .35 / (km * 1000)
            nx, ny = -gx * ex, -gy * ex
            sh = (nx * -.55 + ny * -.55 + .63) / np.sqrt(nx * nx + ny * ny + 1)
            return np.stack([np.clip(sh / .63 * .5, 0, 1), np.sqrt(np.clip(e / 9000, 0, 1))], 2)
        R = cv2.resize(cached(("land1", self.s["center"], span, [round(v, 2) for v in r], w, h), land), (w, h), interpolation=cv2.INTER_CUBIC)
        rel, ele = np.clip(R[..., 0], 0, 1), np.clip(R[..., 1], 0, 1) ** 2 * 9000

        def at(c):
            c.scale(w / (x1 - x0), h / (y1 - y0))
            c.translate(-x0, -y0)
        white = paint("#ffffff")
        lands, wets, towns = (self.near(x, r, q) for x in (self.paths, self.wet, self.town))
        lm = render_rgba(w, h, lambda c: (at(c), [c.drawPath(p, white) for p in lands]))[..., 3]
        hs, cs = zip(*L["land"])
        cs = np.array([rgb(c) for c in cs], np.float32) / 255
        col = np.stack([np.interp(ele, hs, cs[:, i]) for i in range(3)], 2).astype(np.float32)
        n = T.noise(w, h, 420 * q, 4, 3)
        pp = T.paper(w, h, "newsprint", 6, show_through=False).mean(2)
        pp = (pp / pp.mean()) ** 1.4
        lit = (np.clip(L["lit"][0] + rel * L["lit"][1], 0, 1.9) * (.92 + .16 * n) * pp).astype(np.float32)
        sea = np.array(rgb(L["sea"]), np.float32) / 255
        halo = cv2.resize(np.clip(blur(cv2.resize(lm, (w // 4 + 1, h // 4 + 1)), 7 * q / z ** .5), 0, 1), (w, h))
        img = (sea * ((.90 + .18 * n + .30 * halo) * pp)[..., None]) * (1 - lm[..., None]) + col * (lit * lm)[..., None]

        def ink(c):
            at(c)
            wc = paint(L["water"], .95)
            for p in wets:
                c.drawPath(p, wc)
            rv = paint(L["water"], .75, Style=skia.Paint.kStroke_Style, StrokeWidth=1.7 / z ** .85, StrokeJoin=skia.Paint.kRound_Join, StrokeCap=skia.Paint.kRound_Cap)
            for p in getattr(self, "riv", []):
                c.drawPath(p, rv)
        if self.town:
            tc, glow = ("#ffd27a", True) if L["seaname"] == "#6fa3ba" else ("#8d5f4a" if self.light else "#b9b09c", False)
            m = render_rgba(w, h, lambda c: (at(c), [c.drawPath(p, white) for p in towns]))[..., 3]
            m = m * (.45 + .75 * T.noise(w, h, 7 * q / z ** .5, 21, 2))
            if glow:  # lights: points, and the haze over them
                g = np.clip(blur(m, 1.2 * q) * 1.1, 0, 1)
                far = cv2.resize(blur(cv2.resize(m, (w // 4 + 1, h // 4 + 1)), 3.5 * q), (w, h))
                img = 1 - (1 - np.clip(img, 0, 1)) * (1 - np.clip(g * .95 + far * .7, 0, 1)[..., None] * np.array(rgb(tc), np.float32) / 255)
            else:
                img = img * (1 - .62 * np.clip(m, 0, 1)[..., None]) + np.array(rgb(tc), np.float32) / 255 * (lit * .62 * np.clip(m, 0, 1))[..., None]
        a = render_rgba(w, h, ink)
        k = a[..., 3] * np.clip(lm * 1.2, 0, 1)
        img = img * (1 - k[..., None]) + a[..., :3] * (pp * (.92 + .16 * n) * k)[..., None]
        bd = render_rgba(w, h, lambda c: (at(c), [c.drawPath(p, paint("#ffffff", .8, Style=skia.Paint.kStroke_Style, StrokeWidth=1.7 / z ** .9, StrokeJoin=skia.Paint.kRound_Join)) for p in lands]))[..., 3]
        bd *= (.70 + .45 * T.noise(w, h, 5, 8, 1)) * (.62 if not self.light else .78)
        img = img * (1 - bd[..., None]) + np.array(rgb(L["line"]), np.float32) / 255 * bd[..., None]
        bare = np.repeat(np.clip(lit / 1.6, 0, 1)[..., None], 3, 2)
        if feather:
            yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
            f = smooth(np.minimum(np.minimum(xx, w - 1 - xx) / w, np.minimum(yy, h - 1 - yy) / h), .0, .14)
            img, bare = np.dstack([np.clip(img, 0, 1), f]), np.dstack([bare, f])
        return to_skia(np.clip(img, 0, 1)), to_skia(bare)

    # ---- countries in colour
    def _colour(self, ez):
        self.hl = []
        for i, h in enumerate(self.s.get("highlight", [])):
            if h["iso"] not in self.iso:
                raise StoryError(f"{self.s['id']}: no country with code {h['iso']!r}; use ISO alpha-3, such as MNG")
            if h.get("style", "fill") not in ("fill", "hatch", "outline"):
                raise StoryError(f"{self.s['id']}: highlight style must be fill, hatch or outline")
            p = self.path(self.iso[h["iso"]].shape)
            c = BOLD.get(h.get("color", "verm" if ez else ["red", "gold", "blue", "green"][i % 4]), h.get("color"))
            at, b = self._at(h, .7 + .5 * i), p.computeTightBounds()
            g = None
            if h.get("grow"):
                gx, gy = self.xy(*h["grow"])
                th = np.linspace(0, 2 * np.pi, 260, endpoint=False)
                r = T.rng("grow", self.seed, i)
                wob = 1 + sum(r.normal(0, .17 / (k + 1) ** .6) * np.sin((k + 1) * th + r.uniform(0, 6.28)) for k in range(22))
                far = max(math.hypot(x - gx, y - gy) for x in (b.left(), b.right()) for y in (b.top(), b.bottom()))
                g = (gx, gy, np.cos(th), np.sin(th), np.maximum(wob, .35), far * 1.9)
            d = float(h.get("dur", 2.4 if g else .7))
            self.hl.append(dict(path=p, col=c, at=at, dur=d, grow=g, style=h.get("style", "fill"), lift=float(h.get("lift", 0)), end=self.until(h), keep=h.get("keep", False), b=b, spec=h))
            self.sfx(at, "marker", min(d, 1.4), .55)
            if h.get("lift"):
                self.sfx(at + .25, "thud", .25, .4)

    def _names(self, ez):
        self.spots, self.lab = [], []
        for p in self.s.get("pins", []):  # a country's name keeps clear of them
            x, y = self.xy(p["lon"], p["lat"])
            self.spots.append((x - 20 / self.zmax, y - 90 / self.zmax, x + 20 / self.zmax, y + 20 / self.zmax))
        L = self.L
        for r in self.hl:
            h = r["spec"]
            if h.get("label"):
                t = h["label"].upper()
                x, y, w = (*self.xy(*h["label_at"]), float(h.get("label_w", r["b"].width() * .6))) if "label_at" in h else self.fits(self.iso[h["iso"]].shape, t)
                sz = min(150, 100 * w * .80 / Y.width(t, self.th["mapcap"], 100, .10))
                solid = r["style"] == "fill" and BOLD["white"] != r["col"]
                self.lab.append(dict(t=t, x=x, y=y + sz * .40, f=self.th["mapcap"], sz=sz, tr=.10, c="#fbf6ea" if solid or not self.light else L["name"], at=r["at"] + .25, a=1, hl=r, end=r["end"], halo=not solid))
        for l in self.s.get("labels", []):
            k = l.get("kind", "country")
            if k not in ("country", "sea", "city"):
                raise StoryError(f"{self.s['id']}: label kind must be country, sea or city")
            x, y = self.xy(l["lon"], l["lat"])
            self.lab.append(dict(t=l["text"], x=x, y=y, f=self.th["mapit"], sz=float(l.get("size", {"country": 46, "sea": 44, "city": 32}[k])), tr=.14 if k == "sea" else .02, c=L["seaname"] if k == "sea" else L["name"],
                                 at=float(l.get("at", self.cue(l.get("cue"), .2))), a=.9, hl=None, end=self.until(l), halo=True))

    def fits(self, shp, txt):
        """Middle and width of the largest line of letters that stays on the country, nearest its heart."""
        from shapely.geometry import Polygon, box
        from shapely.prepared import prep
        pts, parts, best = np.array(shp.points), list(shp.parts) + [len(shp.points)], None
        for a, b in zip(parts, parts[1:]):
            x, y, k = self.pj.fwd(pts[a:b, 0], pts[a:b, 1])
            if len(x) > 3 and (k > -.35).all():
                g = Polygon(np.stack([x, y], 1)).buffer(0)
                best = g if best is None or g.area > best.area else best
        best = max(getattr(best, "geoms", [best]), key=lambda g: g.area)
        x0, y0, x1, y1 = best.bounds
        in_, c, k = prep(best), best.centroid, .80 * 100 / Y.width(txt, self.th["mapcap"], 100, .10)
        got = (0, c.x, c.y, (x1 - x0) * .5)
        for w in np.linspace(.95, .2, 26) * (x1 - x0):
            tw, th = w * .84, min(150, w * k) * .86
            for y in np.linspace(y0 + th, y1 - th, 15):
                for x in np.linspace(x0 + tw / 2, x1 - tw / 2, 15):
                    if not in_.contains(box(x - tw / 2, y - th / 2, x + tw / 2, y + th / 2)) or any(q[0] < x + tw / 2 and q[2] > x - tw / 2 and q[1] < y + th / 2 and q[3] > y - th / 2 for q in self.spots):
                        continue
                    v = w * (1 - .55 * math.hypot((x - c.x) / (x1 - x0), (y - c.y) / (y1 - y0)))
                    if v > got[0]:
                        got = (v, x, y, w)
        return got[1:]

    def _old(self):
        self.old = []
        for i, o in enumerate(self.s.get("overlays", [])):
            pts = np.array(o["points"], float)
            if len(pts) < 4:
                raise StoryError(f"{self.s['id']}: an old map needs at least four places you can find on both maps: [x, y, lon, lat] with x, y in 0..1")
            if pts[:, :2].max() > 1 or pts[:, :2].min() < 0:
                raise StoryError(f"{self.s['id']}: overlay points are [x, y, lon, lat] with x, y as fractions of the picture, 0..1, not pixels")
            a = self.pic(o)[..., :3]
            h, w = a.shape[:2]
            k = min(1, 3200 / max(w, h))
            a = cv2.resize(a, (int(w * k), int(h * k)), interpolation=cv2.INTER_AREA) if k < 1 else a
            h, w = a.shape[:2]
            src = pts[:, :2] * (w, h)
            dst = np.array([self.xy(*q) for q in pts[:, 2:]])
            m = None
            if len(pts) >= 6:
                m, _ = cv2.findHomography(src, dst, 0)
            elif len(pts) == 4:
                m = cv2.getPerspectiveTransform(src.astype(np.float32), dst.astype(np.float32))
            if m is None:
                A = np.linalg.lstsq(np.c_[src, np.ones(len(src))], dst, rcond=None)[0].T
                m = np.vstack([A, [0, 0, 1]])
            q = np.c_[src, np.ones(len(src))] @ m.T
            off = np.hypot(*(q[:, :2] / q[:, 2:] - dst).T).max() * float(self.s["span_km"]) / W
            size = np.hypot(*(dst.max(0) - dst.min(0))) * float(self.s["span_km"]) / W
            if off > size * .12:
                raise StoryError(f"{self.s['id']}: the old map misses by {off:.0f} km at one of its points; check the points, or use fewer of the distorted ones")
            e, lip = T.torn_mask(w, h, (self.seed, i), 4, "tblr", 6)
            at = self._at(o, .8 + i)
            x = w / 2
            self.old.append(dict(im=to_skia(np.dstack([a * (1 - lip[..., None]) + .95 * lip[..., None], e])), m=m, at=at, dur=float(o.get("dur", .8)), end=self.until(o), a=float(o.get("alpha", .97)), w=w, h=h))
            self.sfx(at, "paper", .6, .8)
            self.sfx(at + .5, "thud", .2, .25)

    # ---- drawing
    def _put(self, c, im, r, t, p):
        """Lay a tile on the ground, only the part in view: a whole one reaches behind a leaning camera, and the
        rasteriser then drops it on some frames."""
        g = self.cam.ground(t, [[0, 0], [W, 0], [0, H], [W, H]])
        m = 40 + .04 * np.ptp(g, 0).max()
        x0, y0, x1, y1 = max(r[0], g[:, 0].min() - m), max(r[1], g[:, 1].min() - m), min(r[2], g[:, 0].max() + m), min(r[3], g[:, 1].max() + m)
        if x1 <= x0 or y1 <= y0:
            return
        a, b = im.width() / (r[2] - r[0]), im.height() / (r[3] - r[1])
        # whole source pixels, so that the picture does not crawl as the window moves
        u0, v0, u1, v1 = math.floor((x0 - r[0]) * a), math.floor((y0 - r[1]) * b), min(math.ceil((x1 - r[0]) * a), im.width()), min(math.ceil((y1 - r[1]) * b), im.height())
        c.drawImageRect(im, skia.Rect.MakeLTRB(u0, v0, u1, v1), skia.Rect.MakeLTRB(r[0] + u0 / a, r[1] + v0 / b, r[0] + u1 / a, r[1] + v1 / b), LINEAR, p)

    def draw(self, c, t):
        q, z = step(t), self.cam.at(t)[2]
        hz = self.L["haze"]
        c.clear(skia.Color(*rgb(self.L["sea"])))
        c.save()
        c.concat(self.cam.skia(t))
        for im, _, r, zz in self.tiles:
            k = 1 if zz == 0 else smooth(z, zz * .5, zz * .85)
            if k > 0:
                self._put(c, im, r, t, skia.Paint(Alphaf=float(k)))
        for o in self.old:
            k, out = prog(q, o["at"], o["dur"], "out"), clamp((o["end"] - t) / .4)
            if k > 0 and out > 0:
                c.save()
                c.concat(skia.Matrix.MakeAll(*o["m"].ravel().tolist()))
                c.clipRect(skia.Rect.MakeXYWH(0, 0, o["w"] * (k if k < 1 else 2), o["h"]))  # unrolled from the left
                c.drawImage(o["im"], 0, 0, LINEAR, skia.Paint(Alphaf=o["a"] * out))
                c.restore()
        for h in self.hl:
            if not h["lift"]:
                self._country(c, h, t, q, z, 0)
        c.restore()
        for h in self.hl:  # raised slabs: walls first, then the lid
            if h["lift"]:
                k = prog(q, h["at"], .6, "back") * clamp((h["end"] - t) / .4) * (1 if h["keep"] else 1 - self._near(h, z))
                h["top"] = 0
                if k <= .02:
                    self._under(c, h, t, q, z)
                else:
                    top = 24 * h["lift"] * k / self.cam._raw(t)[2] ** .8
                    c.save()
                    c.concat(self.cam.skia(t))
                    c.translate(top * .7, top * .9)
                    sp = paint("#000000", .55)
                    sp.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, max(top * .45, .1)))
                    c.drawPath(h["path"], sp)
                    c.restore()
                    dark = np.array(rgb(h["col"])) * .42
                    for j in range(12):
                        c.save()
                        c.concat(self.cam.skia(t, top * j / 12))
                        c.drawPath(h["path"], paint("#%02x%02x%02x" % tuple(int(v * (1 + j * .035)) for v in dark)))
                        c.restore()
                    c.save()
                    c.concat(self.cam.skia(t, top))
                    self._country(c, h, t, q, z, 1)
                    c.restore()
                    h["top"] = top
        self._labels(c, t, q)
        tl = self.cam.at(t)[3]
        if tl > 4:  # air between us and the far edge
            k = math.sin(math.radians(tl)) ** 1.5
            g = skia.GradientShader.MakeLinear([skia.Point(0, 0), skia.Point(0, H * .42)], [skia.Color4f(*(v / 255 for v in rgb(hz)), .95 * k).toColor(), skia.Color4f(*(v / 255 for v in rgb(hz)), 0).toColor()])
            c.drawRect(skia.Rect.MakeWH(W, H * .42), skia.Paint(Shader=g))
        if self.cl:
            self._clouds(c, t)
        for r in self.routes:
            self._route(c, r, t, q)
        for p in self.pins:
            self._pin(c, p, t, q)
        if self._tb:
            self.draw_title(c, t)

    def _under(self, c, h, t, q, z):
        c.save()
        c.concat(self.cam.skia(t))
        self._country(c, h, t, q, z, 1)
        c.restore()

    def _near(self, h, z):
        """0..1: colour gives way as the camera dives into the country."""
        return float(smooth(math.sqrt(max(h["b"].width(), 1) * max(h["b"].height(), 1)) * z / 1300, 1.3, 2.3))

    def _seen(self, h, t):
        """The outline without what lies behind a tilted camera: a line that passes the lens would smear over the frame."""
        m = self.cam.matrix(t)
        if abs(m[2, 0]) + abs(m[2, 1]) < 1e-9:
            return h["path"]
        if "rings" not in h:
            h["rings"], r = [], []
            for verb, pts in h["path"]:
                if verb == skia.Path.kMove_Verb:
                    r = [pts[0]]
                    h["rings"].append(r)
                elif verb == skia.Path.kLine_Verb:
                    r.append(pts[-1])
                elif verb == skia.Path.kClose_Verb and r:
                    r.append(r[0])
            h["rings"] = [np.array([(p.x(), p.y()) for p in r]) for r in h["rings"] if len(r) > 1]
        g = np.array(self.cam.at(t)[:2])
        here = float(m[2] @ (*g, 1))
        out = skia.Path()
        for r in h["rings"]:
            w = r @ m[2, :2] + m[2, 2]
            s = (r @ m[:2, :2].T + m[:2, 2]) / np.where(np.abs(w) < 1e-9, 1e-9, w)[:, None]
            ok = (w > .2 * here) & (np.abs(s[:, 0] - W / 2) < W * 1.6) & (np.abs(s[:, 1] - H / 2) < H * 1.6)
            if ok.all():
                out.addPoly([skia.Point(float(x), float(y)) for x, y in r], False)
                continue
            for a in np.split(np.arange(len(r)), np.flatnonzero(np.diff(ok.astype(int))) + 1):
                if ok[a[0]] and len(a) > 1:
                    out.addPoly([skia.Point(float(x), float(y)) for x, y in r[a]], False)
        return out

    def _country(self, c, h, t, q, z, lifted):
        k = prog(t, h["at"], .7, "out") * clamp((h["end"] - t) / .4)
        if k <= 0:
            return
        fill = k * (1 if h["keep"] else 1 - self._near(h, z))
        g, col = None, np.array(rgb(h["col"])) / 255
        c.save()
        if h["grow"] and t < h["at"] + h["dur"]:
            gx, gy, cs, sn, wob, far = h["grow"]
            r = far * ease("inout", (q - h["at"]) / h["dur"]) * wob
            g = skia.Path()
            g.addPoly([skia.Point(float(gx + a * v), float(gy + b * v)) for a, b, v in zip(cs, sn, r)], True)
            c.clipPath(g, True)
        if fill > 0 and h["style"] != "outline":
            c.save()
            c.clipPath(h["path"], True)
            if h["style"] == "fill":
                g_ = 1.5 if self.light else 1.72
                f = skia.ColorFilters.Matrix([col[0] * g_, 0, 0, 0, 0, 0, col[1] * g_, 0, 0, 0, 0, 0, col[2] * g_, 0, 0, 0, 0, 0, 1, 0])
                for _, bare, r, zz in self.tiles:
                    kk = 1 if zz == 0 else float(smooth(z, zz * .5, zz * .85))
                    if kk > 0:
                        self._put(c, bare, r, t, skia.Paint(Alphaf=fill * kk * .95, ColorFilter=f))
            else:
                c.drawPath(h["path"], paint(h["col"], .22 * fill))
                b, gap = h["b"], 17 / z ** .8
                p = paint(h["col"], .95 * fill, Style=skia.Paint.kStroke_Style, StrokeWidth=gap * .36)
                v = b.left() - b.height()
                while v < b.right():
                    c.drawLine(v, b.bottom(), v + b.height(), b.top(), p)
                    v += gap
            c.restore()
        p = paint("#fbf7ec" if h["style"] == "fill" else h["col"], .95 * k, Style=skia.Paint.kStroke_Style, StrokeWidth=(3.4 if h["style"] == "fill" else 6) / z, StrokeJoin=skia.Paint.kRound_Join)
        j = prog(t, h["at"], .95, "inout")
        if j < 1 and not h["grow"] and not lifted:
            p.setPathEffect(skia.TrimPathEffect.Make(0, max(j, 1e-3)))
        c.drawPath(self._seen(h, t), p)
        c.restore()
        if g is not None:  # the front itself
            c.save()
            c.clipPath(h["path"], True)
            c.drawPath(g, paint("#fbf7ec", .9, Style=skia.Paint.kStroke_Style, StrokeWidth=5 / z))
            c.restore()

    def _labels(self, c, t, q):
        for l in self.lab:
            k = prog(q, l["at"], .4, "out") * l["a"] * clamp((l["end"] - t) / .4)
            if k <= 0:
                continue
            h = l["hl"].get("top", 0) if l["hl"] else 0
            w = Y.width(l["t"], l["f"], l["sz"], l["tr"])
            (a, b, m), sc = self.cam.project(t, [(l["x"] - w / 2, l["y"]), (l["x"] + w / 2, l["y"]), (l["x"], l["y"] - l["sz"] * .36)], h)
            edge = min(min(a[0], b[0]), W - max(a[0], b[0]), min(a[1], b[1]) - l["sz"] * sc[2], H - max(a[1], b[1]))
            k *= clamp((edge - 6) / 60) * float(smooth(l["sz"] * sc[2], 15, 23)) * float(1 - smooth(l["sz"] * sc[2], 260, 420))
            if k <= 0:
                continue
            c.save()
            c.concat(self.cam.skia(t, h))
            if l["halo"]:
                hc = paint("#000000" if not self.light or l["c"] == self.L["seaname"] else "#f6f1e4", (.55 if not self.light else .7) * k, Style=skia.Paint.kStrokeAndFill_Style, StrokeWidth=l["sz"] * .10)
                hc.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, l["sz"] * .07))
                Y.draw_text(c, l["t"], l["x"], l["y"], l["f"], l["sz"], hc, l["tr"], "center")
            Y.draw_text(c, l["t"], l["x"], l["y"], l["f"], l["sz"], paint(l["c"], k), l["tr"], "center")
            c.restore()

    def _clouds(self, c, t):
        """Shadow on the ground, cloud above it: they slide apart as the camera comes down and are gone once it is through."""
        x, y, z, tl, _ = self.cam.at(t)
        h = 300.0
        room = self.cam.F / z - h * math.cos(math.radians(tl))
        k = clamp((room - 420) / 700) * (1 - float(smooth(tl, 10, 32)))
        if k <= 0:
            return
        x0, y0, x1, y1 = self.rect
        g = skia.Rect.MakeLTRB(x0 - 260, y0 - 260, x1 + 260, y1 + 260).makeOffset(t * 13, t * 3)
        for up in (0, 1):
            c.save()
            c.concat(self.cam.skia(t, h * up))
            c.drawImageRect(self.cl[1 - up], g if up else g.makeOffset(40, 60), LINEAR, skia.Paint(Alphaf=k))
            c.restore()

    def _route(self, c, r, t, q):
        k = (t - r["at"]) / r["dur"]
        out = clamp((r["end"] - t) / .4)
        if k <= 0 or out <= 0:
            return
        k = lerp(clamp(k), clamp(k) ** 2 * (3 - 2 * clamp(k)), .8)
        n = 140
        u = np.linspace(0, 1, n)
        g = np.array([r["at_f"](v) for v in u])
        hh = 4 * r["arc"] * r["L"] * u * (1 - u)
        P, S = self.cam.project(t, g, hh)
        m = max(2, int(math.ceil(k * (n - 1))) + 1)
        tip, ts = self.cam.project(t, [r["at_f"](k)], 4 * r["arc"] * r["L"] * k * (1 - k))
        line = np.concatenate([P[:m - 1], tip])
        if r["arc"]:
            G, _ = self.cam.project(t, np.concatenate([g[:m - 1], [r["at_f"](k)]]))
            self._poly(c, G, paint("#000000", .30 * out, Style=skia.Paint.kStroke_Style, StrokeWidth=6, StrokeCap=skia.Paint.kRound_Cap))
        seg = np.hypot(*np.diff(line, axis=0).T)
        if r["dash"]:
            total = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(P, axis=0).T))])
            gap = 30
            cum = np.concatenate([[0], np.cumsum(seg)])
            parts = []
            for a in np.arange(0, cum[-1], gap):
                e = np.linspace(a, min(a + gap * .56, cum[-1]), 5)
                parts.append(np.stack([np.interp(e, cum, line[:, 0]), np.interp(e, cum, line[:, 1])], 1))
        else:
            parts = [line]
        for col, wd, al in (("#000000", 13, .45), (r["col"], 8, 1)):
            p = paint(col, al * out, Style=skia.Paint.kStroke_Style, StrokeWidth=wd, StrokeCap=skia.Paint.kRound_Cap, StrokeJoin=skia.Paint.kRound_Join)
            for s in parts:
                self._poly(c, s, p)
        x0, y0 = P[0]
        c.drawCircle(float(x0), float(y0), 9, paint("#f7f3e8", out))
        c.drawCircle(float(x0), float(y0), 5.5, paint(r["col"], out))
        x, y = map(float, tip[0])
        d = line[-1] - line[max(0, len(line) - 6)]
        if r["im"] is None:
            b = 1 + .18 * math.sin(q * 9) if k < 1 else 1
            c.drawCircle(x, y, 15 * b, paint("#f7f3e8", out))
            c.drawCircle(x, y, 10 * b, paint(r["col"], out))
        else:
            ang = math.degrees(math.atan2(d[1], d[0])) if np.hypot(*d) > .5 else 0
            c.save()
            c.translate(x, y - (0 if r["arc"] else 20))
            if r["icon"] in I.NOSE:
                c.rotate(ang + I.NOSE[r["icon"]])
            else:
                if (d[0] > 0) == (r["icon"] in I.LEFT):
                    c.scale(-1, 1)
                c.rotate(3.2 * math.sin(q * 7))
            sz = .62
            for o, al in ((7, .38), (0, 1)):
                pt = skia.Paint(Alphaf=al * out)
                if o:
                    pt.setColorFilter(skia.ColorFilters.Blend(skia.ColorBLACK, skia.BlendMode.kSrcIn))
                    pt.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 4))
                w, h = r["im"].width() * sz, r["im"].height() * sz
                c.drawImageRect(r["im"], skia.Rect.MakeXYWH(-w / 2, -h / 2 + o, w, h), LINEAR, pt)
            c.restore()
        if r["label"] and k > .15:
            i = int(len(line) * .5)
            self._tag(c, r["label"], *line[i], prog(t, r["at"] + r["dur"] * .2, .4) * out, -44)

    def _poly(self, c, pts, p):
        if len(pts) > 1:
            a = skia.Path()
            a.addPoly([skia.Point(float(x), float(y)) for x, y in pts], False)
            c.drawPath(a, p)

    def _tag(self, c, text, x, y, k, dy, sz=32, side="center"):
        """A name on a strip of paper standing over its place."""
        if k <= 0:
            return
        f = self.th["label"]
        w, h = Y.width(text, f, sz) + 26, sz * 1.46
        x0 = x - w / 2 if side == "center" else x + 4 if side == "right" else x - w - 4
        R = skia.Rect.MakeXYWH(x0, y + dy - h / 2, w * k, h)
        s = paint("#000000", .45)
        s.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 5))
        c.drawRect(R.makeOffset(2, 5), s)
        c.drawRect(R, paint("#f4f0e6" if self.th["name"] == "vox" else self.th["chip"]))
        c.save()
        c.clipRect(R)
        Y.draw_text(c, text, x0 + 13, y + dy + sz * .35, f, sz, paint("#141414"))
        c.restore()

    def _pin(self, c, p, t, q):
        k, out = prog(q, p["at"], .34, "back"), clamp((p["end"] - t) / .4)
        if k <= 0 or out <= 0:
            return
        (xy,), (s,) = self.cam.project(t, [p["xy"]])
        x, y = map(float, xy)
        if not (-50 < x < W + 50 and -20 < y < H + 50):
            return
        c.save()  # a ring lying on the ground, a post standing on it
        c.concat(self.cam.skia(t))
        for a, rad, al in ((1, 10, 1), (1 + (q * 1.1 % 1) * 2.6, 10, .7 * (1 - q * 1.1 % 1))):
            c.drawCircle(*p["xy"], rad * a * k / s, paint(BOLD.get(p.get("color", "red" if self.th["name"] == "vox" else "verm"), p.get("color")), al * out, Style=skia.Paint.kStroke_Style, StrokeWidth=4.5 / s))
        c.restore()
        up = lerp(0, 92, clamp(self.cam.at(t)[3] / 34)) * k
        if up > 24:
            c.drawLine(x, y, x, y - up, paint("#000000", .55 * out, StrokeWidth=7))
            c.drawLine(x, y, x, y - up, paint("#f4f0e6", out, StrokeWidth=3.6))
        c.drawCircle(x, y, 7 * k, paint("#f7f3e8", out))
        c.drawCircle(x, y, 4.4 * k, paint(BOLD["red"] if self.th["name"] == "vox" else BOLD["verm"], out))
        if p.get("label"):
            far = clamp(.72 + .28 * s / self.cam.at(t)[2], .6, 1.1)
            kk = prog(t, p["at"] + .12, .3) * out
            self._tag(c, p["label"], x, y, kk, -up - 20 if up > 24 else 0, 34 * far, "center" if up > 24 else p.get("side", "right"))
