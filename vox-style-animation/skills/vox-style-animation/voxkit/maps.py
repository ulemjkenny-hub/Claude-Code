"""Terrain maps: Natural Earth borders, real elevation, printed texture, drifting clouds."""
from __future__ import annotations
import io
import math
import os
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
import cv2
import numpy as np
import skia
from . import marks as M
from . import textures as T
from . import type as Y
from .core import CACHE, Camera, LINEAR, blur, cached, clamp, ease, lerp, paint, prog, put, render_rgba, rgb, smooth, step, to_skia
from .stage import H, SAFE, W, Scene, StoryError

NE = "https://naturalearth.s3.amazonaws.com/{r}_{c}/ne_{r}_{n}.zip"
DEM = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
R = 6371.0088


def _get(url, path):
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(url, timeout=120) as r:
            b = r.read()
        t = path.with_suffix(f".{os.getpid()}.part")
        t.write_bytes(b)
        os.replace(t, path)
    return path


def shapes(name, cat="cultural", res="50m"):
    import shapefile
    z = zipfile.ZipFile(_get(NE.format(r=res, c=cat, n=name), CACHE / "ne" / f"{res}_{name}.zip"))
    f = lambda e: io.BytesIO(z.read(next(n for n in z.namelist() if n.endswith(e))))
    return shapefile.Reader(shp=f(".shp"), dbf=f(".dbf"), shx=f(".shx"), encoding="utf-8").shapeRecords()


class Proj:
    """Lambert azimuthal equal-area around the subject: areas stay honest at every span."""

    def __init__(self, lon, lat, km_per_px):
        self.l0, self.p0, self.k = math.radians(lon), math.radians(lat), km_per_px

    def fwd(self, lon, lat):
        l, p = np.radians(lon) - self.l0, np.radians(lat)
        c = math.sin(self.p0) * np.sin(p) + math.cos(self.p0) * np.cos(p) * np.cos(l)
        k = np.sqrt(2 / np.maximum(1 + c, 1e-4)) * R / self.k
        return k * np.cos(p) * np.sin(l), -k * (math.cos(self.p0) * np.sin(p) - math.sin(self.p0) * np.cos(p) * np.cos(l)), c

    def inv(self, x, y):
        x, y = x * self.k / R, -y * self.k / R
        rho = np.maximum(np.hypot(x, y), 1e-9)
        c = 2 * np.arcsin(np.clip(rho / 2, 0, 1))
        lat = np.arcsin(np.clip(np.cos(c) * math.sin(self.p0) + y * np.sin(c) * math.cos(self.p0) / rho, -1, 1))
        lon = self.l0 + np.arctan2(x * np.sin(c), rho * math.cos(self.p0) * np.cos(c) - y * math.sin(self.p0) * np.sin(c))
        return (np.degrees(lon) + 540) % 360 - 180, np.degrees(lat)


def dem(lon, lat, z):
    """Elevation in metres sampled at lon/lat grids from terrain tiles at zoom z."""
    n = 2 ** z
    la = np.radians(np.clip(lat, -84.9, 84.9))
    X, Yy = (lon + 180) / 360 * n, (1 - np.log(np.tan(la) + 1 / np.cos(la)) / math.pi) / 2 * n
    tx, ty = np.floor(X).astype(int) % n, np.clip(np.floor(Yy).astype(int), 0, n - 1)
    ts = sorted(set(zip(tx[::8, ::8].ravel().tolist(), ty[::8, ::8].ravel().tolist())) | set(zip(tx[-1].tolist(), ty[-1].tolist())) | set(zip(tx[:, -1].tolist(), ty[:, -1].tolist())))
    if len(ts) > 260:
        return dem(lon, lat, z - 1)

    def one(q):
        p = _get(DEM.format(z=z, x=q[0], y=q[1]), CACHE / "dem" / str(z) / f"{q[0]}_{q[1]}.png")
        a = cv2.imread(str(p))[..., ::-1].astype(np.float32)
        return q, a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768
    with ThreadPoolExecutor(12) as ex:
        tiles = dict(ex.map(one, ts))
    out = np.zeros(lon.shape, np.float32)
    fx, fy = np.clip(((X % 1) * 256), 0, 255), np.clip(((Yy % 1) * 256), 0, 255)
    for (a, b), t in tiles.items():
        m = (tx == a) & (ty == b)
        if m.any():
            t = cv2.copyMakeBorder(t, 0, 1, 0, 1, cv2.BORDER_REPLICATE)
            x, y = fx[m], fy[m]
            i, j = x.astype(int), y.astype(int)
            u, v = x - i, y - j
            out[m] = (t[j, i] * (1 - u) + t[j, i + 1] * u) * (1 - v) + (t[j + 1, i] * (1 - u) + t[j + 1, i + 1] * u) * v
    return out


FILL = {"red": "#a8463b", "green": "#5f7f5a", "purple": "#6f5b86", "gold": "#b98a3c", "blue": "#3f6c93", "teal": "#3d7c78", "verm": "#e8573a"}


class Map(Scene):
    """spec: center [lon, lat], span_km (frame width at the start), to {lon, lat, zoom}, highlight [{iso, color, label, at}],
    labels [{text, lon, lat, kind: country|sea|city}], arrows [{from, to, at, color}], pins [{lon, lat, label}], clouds."""
    corner, vig, U = .75, .72, 2.0

    def build(self):
        s, U = self.s, self.U
        ez = self.th["name"] == "ez"
        span = float(s["span_km"])
        if not 300 <= span <= 15000:
            raise StoryError(f"{s['id']}: span_km must be between 300 and 15000")
        to = s.get("to", {})
        zmax = float(to.get("zoom", 1.25))
        self.pj = Proj(*s["center"], span / W)
        ex, ey = 260, 200
        if to:  # the plate must reach wherever the camera goes
            x, y, _ = self.pj.fwd(np.array(to["lon"]), np.array(to["lat"]))
            ex, ey = max(ex, abs(float(x)) - W / 2 + W / 2 / zmax + 140), max(ey, abs(float(y)) - H / 2 + H / 2 / zmax + 120)
        self.pw, self.ph = int(W + 2 * ex), int(H + 2 * ey)
        self.o = (self.pw / 2, self.ph / 2)
        res = "10m" if span / zmax < 2600 else "50m"
        recs = shapes("admin_0_countries", res=res)
        self.iso = {}
        for r in recs:
            a = r.record.as_dict()
            self.iso[a["ADM0_A3"]] = r
            self.iso.setdefault(a["ISO_A3_EH"], r)
        hl = s.get("highlight", [])
        for h in hl:
            if h["iso"] not in self.iso:
                raise StoryError(f"{s['id']}: no country with code {h['iso']!r}; use ISO alpha-3, such as MNG")
        base, relief = self.terrain(recs, res, span, zmax, ez)
        self.base = to_skia(base)
        self.hl = []
        for i, h in enumerate(hl):
            p = self.path(self.iso[h["iso"]].shape)
            colr = FILL.get(h.get("color", "verm" if ez else ["red", "green", "purple", "gold"][i % 4]), h.get("color"))
            at = float(h["at"]) if "at" in h else self.cue(h.get("cue", h.get("label")), .7 + .5 * i)
            b = p.getBounds()
            q = skia.Rect.MakeLTRB(max(b.left(), 0), max(b.top(), 0), min(b.right(), self.pw), min(b.bottom(), self.ph))
            x0, y0, w, hh = int(q.left()), int(q.top()), int(q.width()) + 2, int(q.height()) + 2
            u = 1.5
            m = render_rgba(int(w * u), int(hh * u), lambda c: (c.scale(u, u), c.translate(-x0, -y0), c.drawPath(p, paint("#ffffff"))))[..., 3]
            rl = cv2.resize(relief[int(y0 * self.rk):int((y0 + hh) * self.rk) + 1, int(x0 * self.rk):int((x0 + w) * self.rk) + 1], (m.shape[1], m.shape[0]), interpolation=cv2.INTER_LINEAR)
            c_ = np.array(rgb(colr), np.float32) / 255
            pt = T.paper(m.shape[1], m.shape[0], "newsprint", 2, show_through=False)
            inner = np.clip(blur(m, 9 * u), 0, 1)
            tex = c_ * (np.clip(.62 + rl * .62, 0, 1.5))[..., None] * (pt / pt.mean()) * (1.10 - .26 * inner)[..., None]
            self.hl.append(dict(im=to_skia(np.dstack([np.clip(tex, 0, 1), m * .94])), r=skia.Rect.MakeXYWH(x0, y0, m.shape[1] / u, m.shape[0] / u), path=p, at=at))
            self.sfx(at, "marker", .5, .55)
        self.spots = []  # where pins and their names sit, so a country name never lands on them
        for p in s.get("pins", []):
            (x, y), w_ = self.xy(p["lon"], p["lat"]), Y.width(p.get("label", ""), "sans-b", 34) / zmax + 40 / zmax
            self.spots.append((x - (w_ if p.get("side") == "left" else 20), y - 26 / zmax, x + (20 if p.get("side") == "left" else w_), y + 26 / zmax))
        self.text(hl, s, ez)
        self.arrows, self.pins = [], []
        for i, a in enumerate(s.get("arrows", [])):
            (x0, y0), (x1, y1) = self.xy(*a["from"]), self.xy(*a["to"])
            at = float(a.get("at", self.cue(a.get("cue"), 1.6 + .6 * i)))
            d = math.hypot(x1 - x0, y1 - y0)
            m = M.arrow(x0, y0, x1, y1, seed=(self.seed, i), col=a.get("color", "white" if not ez else "#ece8de"), unit=2.0 * min(zmax, 2), bend=a.get("bend", -.22),
                        head=min(44, d * .16 + 12) / max(1, zmax * .7), wid=9 / max(1, zmax * .75))
            m.dur = clamp(d / 600, .5, 1.1)
            self.marks.append((m, at))
            self.sfx(at, "whoosh", m.dur + .3, .4)
        for i, p in enumerate(s.get("pins", [])):
            at = float(p.get("at", self.cue(p.get("cue", p.get("label")), 1.2 + .4 * i)))
            self.pins.append((*self.xy(p["lon"], p["lat"]), p.get("label", ""), at, p.get("side", "right")))
            self.sfx(at, "tick", .05, 1.0)
        cx, cy = self.o
        keys = [(0, cx, cy, 1.0, 0)]
        if to:
            x, y = self.xy(to["lon"], to["lat"])
            t0 = float(to.get("at", .35))
            keys += [(t0, cx, cy, 1.0, 0), (min(t0 + float(to.get("dur", 2.4)), self.dur - .3), x, y, zmax, 0)]
            self.sfx(t0 + .2, "whoosh", 1.6, .35)
        self.cam = Camera(W, H, keys, self.drift, seed=self.seed % 7)
        self.cl = None
        if s.get("clouds", True):
            cw, ch = int(self.pw * .8), int(self.ph * .8)
            a = T.clouds(cw, ch, self.seed % 6, 520, .56, .95)
            sh = .86 + .14 * T.noise(cw, ch, 60, 3, 3)
            self.cl = (to_skia(np.dstack([np.repeat(sh[..., None], 3, 2), a * .62])), to_skia(np.dstack([np.zeros((ch, cw, 3), np.float32), blur(a, 5) * .42])))

    def xy(self, lon, lat):
        x, y, c = self.pj.fwd(np.array(float(lon)), np.array(float(lat)))
        return float(x) + self.o[0], float(y) + self.o[1]

    def path(self, shp):
        p, pts = skia.Path(), np.array(shp.points)
        parts = list(shp.parts) + [len(pts)]
        for a, b in zip(parts, parts[1:]):
            x, y, c = self.pj.fwd(pts[a:b, 0], pts[a:b, 1])
            if (c < -.35).any():  # the far side of the globe
                continue
            x, y = x + self.o[0], y + self.o[1]
            if x.max() < -50 or x.min() > self.pw + 50 or y.max() < -50 or y.min() > self.ph + 50:
                continue
            p.addPoly([skia.Point(float(u), float(v)) for u, v in zip(x, y)], True)
        p.setFillType(skia.PathFillType.kEvenOdd)
        return p

    def terrain(self, recs, res, span, zmax, ez):
        U, pw, ph = self.U, self.pw, self.ph
        q = 1.0 if zmax < 1.7 else 1.4
        self.rk = q
        gw, gh = int(pw * q), int(ph * q)

        def make():
            yy, xx = np.mgrid[0:gh, 0:gw].astype(np.float64)
            lon, lat = self.pj.inv(xx / q - self.o[0], yy / q - self.o[1])
            z = int(clamp(round(math.log2(40075 / 256 / (span / W / q)) - .2), 1, 9))
            e = dem(lon, lat, z)
            e = blur(np.maximum(e, 0), .8)
            km = span / W / q
            gx, gy = cv2.Sobel(e, cv2.CV_32F, 1, 0, ksize=3) / 8, cv2.Sobel(e, cv2.CV_32F, 0, 1, ksize=3) / 8
            ex = 26 * (km / 2.2) ** .35 / (km * 1000)
            nx, ny = -gx * ex, -gy * ex
            nz = 1 / np.sqrt(nx * nx + ny * ny + 1)
            sh = (nx * -.55 + ny * -.55 + .63) * nz
            return np.clip(sh / .63 * .5, 0, 1)
        rel = cached(("relief2", self.s["center"], span, pw, ph, q), make)
        W_, H_ = int(pw * U), int(ph * U)
        land = skia.Path()
        paths = [self.path(r.shape) for r in recs]

        def d(c):
            c.scale(U, U)
            for p in paths:
                c.drawPath(p, paint("#ffffff"))
        m = render_rgba(W_, H_, d)[..., 3]
        r = cv2.resize(rel, (W_, H_), interpolation=cv2.INTER_CUBIC)
        sea, ld = ((np.array(rgb(a), np.float32) / 255) for a in (("#1d252d", "#4d5451") if not ez else ("#0f1114", "#2b2e33")))
        n = T.noise(W_, H_, 700, 4, 3)
        img = np.empty((H_, W_, 3), np.float32)
        halo = np.clip(blur(cv2.resize(m, (W_ // 4, H_ // 4)), 7), 0, 1)
        halo = cv2.resize(halo, (W_, H_))
        pp = T.paper(W_, H_, "newsprint", 6, show_through=False).mean(2)
        pp = pp / pp.mean()
        lit = np.clip(.40 + r * 1.2, 0, 1.9) * (.90 + .2 * n)
        for i in range(3):
            img[..., i] = (sea[i] * (.92 + .22 * n + .30 * halo) * (1 - m) + ld[i] * lit * m) * pp ** 1.4

        def b(c):
            c.scale(U, U)
            for p in paths:
                c.drawPath(p, paint("#ffffff", .55, Style=skia.Paint.kStroke_Style, StrokeWidth=1.5 / max(1, zmax * .7), StrokeJoin=skia.Paint.kRound_Join))
        bd = render_rgba(W_, H_, b)[..., 3]
        bd *= .75 + .4 * T.noise(W_, H_, 5, 8, 1)
        img = img * (1 - bd[..., None]) + np.array([.90, .89, .85], np.float32) * bd[..., None]
        return np.clip(img, 0, 1), np.clip(rel, 0, 1)

    def text(self, hl, s, ez):
        self.lab = []
        zmax = float(s.get("to", {}).get("zoom", 1.0))
        for h, r in zip(hl, self.hl):
            if h.get("label"):
                b = r["path"].getBounds()
                if "label_at" in h:
                    x, y = self.xy(*h["label_at"])
                    w = float(h.get("label_w", b.width() * .6))
                else:
                    x, y, w = self.inside(self.iso[h["iso"]].shape, h["label"].upper())
                t = h["label"].upper()
                sz = min(150, 100 * w * .80 / Y.width(t, self.th["mapcap"], 100, .10))
                sz = max(sz, 24 / zmax)
                self.lab.append((t, x, y + sz * .36, self.th["mapcap"], sz, .10, "#f7f3e8", r["at"] + .25, 1))
        for i, l in enumerate(s.get("labels", [])):
            x, y = self.xy(l["lon"], l["lat"])
            k = l.get("kind", "country")
            f = self.th["mapit"]
            sz = float(l.get("size", {"country": 46, "sea": 42, "city": 32}[k])) / max(1, zmax * .8)
            self.lab.append((l["text"], x, y, f, sz, .14 if k == "sea" else .02, "#9fb4c4" if k == "sea" else "#e9e4d6", float(l.get("at", .2)), .85))

    def inside(self, shp, txt):
        """Widest free strip inside the biggest part of the country: where the name fits."""
        from shapely.geometry import LineString, Polygon
        pts = np.array(shp.points)
        parts, best = list(shp.parts) + [len(pts)], None
        for a, b in zip(parts, parts[1:]):
            x, y, c = self.pj.fwd(pts[a:b, 0], pts[a:b, 1])
            if len(x) < 4 or (c < -.35).any():
                continue
            g = Polygon(np.stack([x + self.o[0], y + self.o[1]], 1)).buffer(0)
            if best is None or g.area > best.area:
                best = g
        if best.geom_type != "Polygon":
            best = max(best.geoms, key=lambda q: q.area)
        x0, y0, x1, y1 = best.bounds
        top, res = 0, (best.centroid.x, best.centroid.y, (x1 - x0) * .7)
        for k in np.linspace(.2, .8, 31):
            y = lerp(y0, y1, k)
            i = best.intersection(LineString([(x0 - 1, y), (x1 + 1, y)]))
            for seg in getattr(i, "geoms", [i]):
                if seg.length < 2:
                    continue
                a, b = seg.coords[0][0], seg.coords[-1][0]
                hw = (b - a) * .42
                hh = min(75, 100 * (b - a) * .80 / Y.width(txt, self.th["mapcap"], 100, .10) / 2) * .9
                m = (a + b) / 2
                L = seg.length * (1 - .35 * abs(k - .5) * 2)
                if any(q[0] < m + hw and q[2] > m - hw and q[1] < y + hh and q[3] > y - hh for q in self.spots):
                    L *= .25
                if L > top:
                    top, res = L, ((a + b) / 2, y, abs(b - a))
        return res

    def draw(self, c, t):
        c.clear(skia.ColorBLACK)
        self.cam.apply(c, t)
        # the camera thinks in plate px: put the plate at 0,0
        c.drawImageRect(self.base, skia.Rect.MakeWH(self.pw, self.ph), LINEAR)
        q = step(t)
        for h in self.hl:
            k = prog(t, h["at"], .7, "out")
            if k <= 0:
                continue
            c.drawImageRect(h["im"], h["r"], LINEAR, skia.Paint(Alphaf=k))
            z = self.cam.at(t)[2]
            p = paint("#fbf7ec", .95, Style=skia.Paint.kStroke_Style, StrokeWidth=3.4 / z, StrokeJoin=skia.Paint.kRound_Join)
            j = prog(t, h["at"], .95, "inout")
            if j < 1:
                p.setPathEffect(skia.TrimPathEffect.Make(0, max(j, 1e-3)))
            c.drawPath(h["path"], p)
        if self.cl:
            im, shd = self.cl
            for a, dx, dy, z in ((shd, 26, 34, 1.0), (im, 0, 0, 1.0)):
                c.save()
                x, y, zz, _ = self.cam.at(t)
                c.translate((x - self.o[0]) * -.22 + t * 13 - 60 + dx, (y - self.o[1]) * -.22 + t * 3 + dy)
                thin = clamp(1.25 - (zz - 1) * .75, .25, 1)  # clouds part as the camera comes down
                c.drawImageRect(a, skia.Rect.MakeXYWH(-self.pw * .1, -self.ph * .1, self.pw * 1.2, self.ph * 1.2), LINEAR, skia.Paint(Alphaf=thin))
                c.restore()
        for txt, x, y, f, sz, tr, colr, at, al in self.lab:
            k = prog(q, at, .4, "out")
            if k > 0:  # a name that the camera leaves behind fades before the frame edge cuts it
                vx, vy, vz, _ = self.cam.at(t)
                hw = Y.width(txt, f, sz, tr) / 2 * vz
                sx, sy = (x - vx) * vz + W / 2, (y - vy) * vz + H / 2
                k *= clamp((min(sx - hw, W - sx - hw, sy - sz * vz, H - sy) - 8) / 60)
            if k > 0:
                sh = paint("#000000", .5 * k * al)
                sh.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, sz * .07))
                Y.draw_text(c, txt, x, y + sz * .04, f, sz, sh, tr, "center")
                Y.draw_text(c, txt, x, y, f, sz, paint(colr, k * al), tr, "center")
        for m, t0 in self.marks:
            m.draw(c, ease("inout", clamp((t - t0) / m.dur)))
        z = self.cam.at(t)[2]
        for x, y, lb, at, side in self.pins:
            k = prog(q, at, .3, "back")
            if k > 0:
                r = 9 / z * k
                c.drawCircle(x, y, r * 1.9, paint("#000000", .35))
                c.drawCircle(x, y, r * 1.45, paint("#f7f3e8"))
                c.drawCircle(x, y, r, paint(M.color(self.th["pen"])))
                if lb:
                    sz = 34 / z
                    dx = (22 / z) * (1 if side == "right" else -1)
                    sh = paint("#000000", .7)
                    sh.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, sz * .12))
                    for p in (sh, paint("#fbf7ec")):
                        Y.draw_text(c, lb, x + dx, y + sz * .34, "sans-b", sz, p, align="left" if side == "right" else "right")
