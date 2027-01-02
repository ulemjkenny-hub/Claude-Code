"""Photo scenes: collage, archive film, parallax. Also subject cut-outs."""
from __future__ import annotations
import hashlib
import math
import os
import subprocess
from pathlib import Path
import cv2
import numpy as np
import skia
from . import textures as T
from . import type as Y
from .core import CACHE, Camera, LINEAR, blur, cached, clamp, cover, ease, fit_width, hsh, lerp, load_image, lum, paint, prog, put, render_rgba, rgb, smooth, step, to_skia
from .stage import FPS, H, SAFE, W, Scene, StoryError

MODEL = CACHE / "models" / "isnet-general-use.onnx"
MODEL_URL = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/isnet-general-use.onnx"


def subject_mask(img):
    """Foreground mask from a local segmentation model (IS-Net). No upload, no cost."""
    import onnxruntime as ort
    if not MODEL.exists():
        import urllib.request
        MODEL.parent.mkdir(parents=True, exist_ok=True)
        tmp = MODEL.with_suffix(f".{os.getpid()}.part")
        urllib.request.urlretrieve(MODEL_URL, tmp)
        os.replace(tmp, MODEL)
    x = cv2.resize(img[..., :3], (1024, 1024), interpolation=cv2.INTER_AREA)
    x = (x / max(x.max(), 1e-6) - .5).transpose(2, 0, 1)[None].astype(np.float32)
    s = ort.InferenceSession(str(MODEL), providers=["CPUExecutionProvider"])
    m = s.run(None, {s.get_inputs()[0].name: x})[0][0, 0]
    m = (m - m.min()) / (m.max() - m.min() + 1e-6)
    return cv2.resize(m, (img.shape[1], img.shape[0]), interpolation=cv2.INTER_CUBIC)


def cutout(path, maxw=2400, cut=None, crop=None):
    """RGBA of the subject. A picture that already has transparency is used as it is.
    cut = polygon [[x, y], ...] in 0..1: straight scissor cuts instead of the automatic mask (best for buildings)."""
    path = Path(path)

    def make():
        a = load_image(path)
        if crop:
            h, w = a.shape[:2]
            a = a[int(crop[1] * h):int(crop[3] * h), int(crop[0] * w):int(crop[2] * w)]
        if a.shape[1] > maxw:
            a = fit_width(a, maxw)
        if a.shape[2] == 4 and (a[..., 3] < .5).mean() > .02:
            return a
        if cut:
            m = np.zeros(a.shape[:2], np.uint8)
            q = (np.array(cut, np.float64) * (a.shape[1], a.shape[0]) * 16).astype(np.int32)
            cv2.fillPoly(m, [q], 255, cv2.LINE_AA, 4)
            return np.dstack([a[..., :3], m.astype(np.float32) / 255])
        m = smooth(blur(np.clip(subject_mask(a), 0, 1).astype(np.float32), .8), .35, .70)
        n, lab, st, _ = cv2.connectedComponentsWithStats((m > .5).astype(np.uint8))
        if n > 2:  # drop crumbs
            big = st[1:, cv2.CC_STAT_AREA].max()
            keep = np.isin(lab, [i for i in range(1, n) if st[i, cv2.CC_STAT_AREA] > big * .04])
            m = m * np.maximum(cv2.dilate(keep.astype(np.float32), np.ones((5, 5))), 0)
            hole = (m < .5).astype(np.uint8)  # pinholes in the mask are errors, not gaps in the subject
            n, lab, st, _ = cv2.connectedComponentsWithStats(hole)
            tiny = np.isin(lab, [i for i in range(1, n) if st[i, cv2.CC_STAT_AREA] < big * .006])
            m = np.maximum(m, blur(cv2.dilate(tiny.astype(np.float32), np.ones((3, 3))), .8))
        part = float((m > .5).mean())
        if not .015 < part < .88:
            raise StoryError(f"{path.name}: no clear subject to cut out (mask covers {part:.0%}). Crop closer with 'crop', cut by hand with 'cut': [[x, y], ...], or use another picture")
        return np.dstack([a[..., :3], np.clip(m, 0, 1)])
    return cached(("cut5", str(path.resolve()), path.stat().st_mtime, maxw, cut, crop), make)


def crop_alpha(a, pad=4):
    ys, xs = np.where(a[..., 3] > .05)
    if not len(xs):
        raise StoryError("the cut-out is empty: no clear subject in this picture. Use another picture or a PNG with transparency")
    return a[max(ys.min() - pad, 0):ys.max() + pad, max(xs.min() - pad, 0):xs.max() + pad]


def magazine(rgbimg, unit, seed, tint=None, dot=5.0, color=False):
    """Halftoned print on coated stock. tint=(dark, light) prints it as a duotone."""
    h, w = rgbimg.shape[:2]
    g = T.tone(lum(rgbimg), gamma=.92)
    if color:
        out = np.zeros((h, w, 3), np.float32) + .97
        for ch, ang in ((0, 15), (1, 75), (2, 0)):
            out[..., ch] *= 1 - .93 * T.halftone(np.clip(rgbimg[..., ch] * 1.02, 0, 1), dot * unit, ang)
        out = out * .72 + rgbimg * .28
    else:
        k = T.halftone(g, dot * unit, 45) * .78 + (1 - g) * .22
        lo, hi = (np.array(rgb(c), np.float32) / 255 for c in (tint or ("#141416", "#efece5")))
        out = hi * (1 - k[..., None]) + lo * k[..., None]
    n = T.noise(w, h, 60 * unit, (seed, 1), 3)
    wear = smooth(T.noise(w, h, 3 * unit, (seed, 2), 1), .93, .99) * smooth(n, .5, .8) * .6
    out = out * (.96 + .08 * n)[..., None]
    return np.clip(out * (1 - wear[..., None]) + .92 * wear[..., None], 0, 1).astype(np.float32)


def scissor(rgba, unit, seed, border=7, wob=2.2):
    """White paper rim left by scissors around a cut-out."""
    p = int((border + 6) * unit)
    a = cv2.copyMakeBorder(rgba, p, p, p, p, cv2.BORDER_CONSTANT)
    h, w = a.shape[:2]
    k = int(border * unit) * 2 + 1
    rim = cv2.dilate(a[..., 3], cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    rim = smooth(blur(rim, 2.4 * unit) + (T.noise(w, h, 22 * unit, seed, 2) - .5) * .12 * wob, .42, .58)
    m = a[..., 3:]
    white = np.array([.955, .95, .93], np.float32) * (.96 + .06 * T.noise(w, h, 5 * unit, (seed, 3), 2))[..., None]
    return np.dstack([a[..., :3] * m + white * (1 - m), np.maximum(rim, a[..., 3])])


class Collage(Scene):
    """style 'skyline': a cut-out subject in front of torn sky pieces, the title half behind it.
    style 'shapes': one photo cut into shapes, overlapped a little wrong, with dashed guides.
    spec: image, title, style, back (second cut-out, dim), sky (picture), tint, ground."""
    corner, vig, U = 1.0, .5, 1.5

    def build(self):
        s = self.s
        self.style = s.get("style", "skyline")
        ez = self.th["name"] == "ez"
        g = s.get("ground", "night" if ez else "black" if self.style == "shapes" else "newsprint")
        self.pw, self.ph = W + 260, H + 180
        bg = T.paper(int(self.pw * self.U), int(self.ph * self.U), g, self.seed % 7)
        self.dark = g in ("black", "night", "slate")
        self.scr = to_skia(np.dstack([np.full((H + 120, W + 160, 3), .96 if self.dark else .98, np.float32), T.scratches(W + 160, H + 120, self.seed, 46) * (.34 if self.dark else .62)]))
        self.pieces = []
        {"skyline": self.skyline, "shapes": self.shapes}[self.style](bg)
        if self.arrive:
            for p in self.pieces[:-1] if s.get("title") else self.pieces:
                p["t0"] = -1
            self.events = [e for e in self.events if e[1] == "stamp"]
        self.bg = to_skia(bg)
        self.cam = Camera(W, H, [(0, W / 2, H / 2, 1.0, 0), (self.dur, W / 2, H / 2 - 6, 1.07, 0)], self.drift, "linear", self.seed % 7)

    def add(self, im, x, y, rot, t0, unit, frm=(0, 60), depth=1.0, wob=1.0, scale0=1.0, alpha=1.0):
        self.pieces.append(dict(im=im, x=x, y=y, rot=rot, t0=t0, u=unit, frm=frm, depth=depth, wob=wob, s0=scale0, a=alpha))

    def skyline(self, bg):
        s, U, r = self.s, self.U, T.rng("sky", self.seed)
        hh, ww = bg.shape[:2]
        # a dim newspaper scan in one corner
        gw, gh = int(700 * U), int(620 * U)
        gk = greek_block(700, 620, self.seed, U, self.show["lang"] == "mn")
        M = cv2.getRotationMatrix2D((gw / 2, gh / 2), 7, 1)
        gk = cv2.warpAffine(gk, M, (gw, gh))[:min(gh, hh), :min(gw, ww)]
        c = np.array([.9, .9, .88]) if self.dark else np.array([.12, .12, .12])
        sl = bg[-gk.shape[0]:, -gk.shape[1]:]
        sl[:] = sl * (1 - .30 * gk[..., None]) + c * .30 * gk[..., None]
        if s.get("back"):
            b = crop_alpha(cutout(self.show["dir"] / s["back"], cut=s.get("back_cut"), crop=s.get("back_crop")))
            b = fit_width(b, int(980 * U)) if b.shape[1] > b.shape[0] * .8 else cv2.resize(b, (int(b.shape[1] * 760 * U / b.shape[0]), int(760 * U)), interpolation=cv2.INTER_AREA)
            m = magazine(b[..., :3], U, self.seed + 9, ("#6d6b66", "#d5d2c8") if not self.dark else ("#101012", "#5b5b60"))
            self.add(to_skia(np.dstack([m, b[..., 3] * .75])), 420, H - b.shape[0] / U / 2 + 70, 0, .0, U, (0, 40), .5, .4)
        # the sky, cut into trapezoids
        tint = s.get("tint", ("#2b5f9e", "#dfe9ee") if self.th["name"] == "vox" else ("#26262b", "#cfc9bb"))
        if s.get("sky"):
            sky = cover(self.pic(s, "sky", "sky_crop")[..., :3], int(W * U), int(900 * U))
        else:
            cl = T.clouds(int(W * U), int(900 * U), self.seed % 5, int(520 * U), .40, .78)
            sky = np.repeat((.30 + .68 * cl)[..., None], 3, 2)
        sky = magazine(sky, U, self.seed + 3, tint, 6.0)
        n = int(s.get("pieces", 6))
        for i in range(n):
            f = (i + .5) / n
            pw, ph = r.uniform(300, 430), r.uniform(430, 660)
            x, y = 190 + (W - 380) * f + r.uniform(-24, 24), 430 + r.uniform(-90, 80)
            q = np.array([[r.uniform(0, .16), r.uniform(0, .10)], [r.uniform(.86, 1), r.uniform(0, .14)], [r.uniform(.80, 1), r.uniform(.88, 1)], [r.uniform(0, .2), r.uniform(.86, 1)]])
            pw_, ph_ = int(pw * U), int(ph * U)
            x0, y0 = int(clamp((x - pw / 2) * U, 0, sky.shape[1] - pw_ - 1)), int(clamp((y - ph / 2) * U, 0, sky.shape[0] - ph_ - 1))
            a = np.zeros((ph_, pw_), np.uint8)
            cv2.fillPoly(a, [(q * (pw_ - 1, ph_ - 1)).astype(np.int32)], 255, cv2.LINE_AA)
            pc = scissor(np.dstack([sky[y0:y0 + ph_, x0:x0 + pw_], a / 255.]).astype(np.float32), U, (self.seed, i), 5)
            self.add(self.lift(pc, U, 8), x, y, r.uniform(-4, 4), .10 + .09 * i, U, (r.uniform(-40, 40), -520), .75, 1.0)
        # title, partly behind the subject
        subj = crop_alpha(cutout(self.show["dir"] / s["image"], cut=s.get("cut"), crop=s.get("crop")))
        sw, sh = s.get("subject_w", 1500), s.get("subject_h", 720)
        k = min(sw * U / subj.shape[1], sh * U / subj.shape[0])
        subj = cv2.resize(subj, (int(subj.shape[1] * k), int(subj.shape[0] * k)), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
        m = magazine(subj[..., :3], U, self.seed + 1, color=s.get("color", False))
        full = scissor(np.dstack([m, np.clip(subj[..., 3], 0, 1)]), U, self.seed, 6)
        hgt = full.shape[0] / U
        # letters stand behind the roofline: about two thirds show above it
        self.title(s.get("title"), .62 + .06 * n, y=s.get("title_y"), col=s.get("title_color", "#f6f3ea"), roof=H + 26 - hgt + s.get("sink", 20))
        self.add(self.lift(full, U, 13), s.get("subject_x", W / 2), H + 26 - hgt / 2 + s.get("sink", 20), 0, .30, U, (0, 620), 1.12, .5)
        self.sfx(.05, "paper", .6, .8, -.3)
        self.sfx(.34, "paper", .55, 1.0, .1)
        self.sfx(.66, "thud", .3, .55)

    def title(self, text, t0, y, col, roof=None):
        if not text:
            return
        text, U = text.upper(), 2.0
        fnt = self.th["title"]
        size, ls = Y.fit(text, fnt, W - 300, 420, self.s.get("title_size", 330), 90, 1.02, .01)
        lw = max(Y.width(" ".join(l), fnt, size, .01) for l in ls) + 80
        lh = len(ls) * size * 1.04 + 60
        if y is None:
            y = max(70, roof - len(ls) * size * 1.02 * .56)
        L = Y.Layout()
        L.para(text, 40, 30, lw - 80, fnt, size, col, 1.02, "center", .01)
        im = render_rgba(int(lw * U), int(lh * U), lambda c: L.draw(c, U))
        a = Y.printed(im[..., 3], np.zeros((*im.shape[:2], 3), np.float32), np.ones((*im.shape[:2], 3), np.float32), self.seed, U, rough=.8, black=1, grain=0, wear=.5, fib=.2)[..., 0] / .9
        rgbc = np.broadcast_to(np.array(rgb(col), np.float32) / 255, (*im.shape[:2], 3))
        self.add(self.lift(np.dstack([rgbc, np.clip(a, 0, 1)]).astype(np.float32), U, 5), W / 2, y + lh / 2 - 30, 0, t0, U, (0, 0), .9, .35, 1.14)
        self.sfx(t0, "stamp", .3, .6)

    def shapes(self, bg):
        s, U, r = self.s, self.U, T.rng("shp", self.seed)
        ph = cover(self.pic(s)[..., :3], int(1500 * U), int(900 * U), s.get("focus", (.5, .5)))
        ph = magazine(ph, U, self.seed, None if s.get("color") else s.get("tint", ("#131315", "#ece8de")), 5.2, s.get("color", False))
        ox, oy = (W - 1500) / 2, 90
        cols, rows = [0, .30 + r.uniform(-.03, .03), .69 + r.uniform(-.03, .03), 1], [0, .36 + r.uniform(-.03, .03), .70, 1]
        kinds = ["arch", "rect", "round", "rect", "circle", "rect", "round", "rect", "arch"]
        order = r.permutation(9)
        for j, idx in enumerate(order):
            i, k = divmod(int(idx), 3)
            x0, x1, y0, y1 = cols[k] * 1500, cols[k + 1] * 1500, rows[i] * 900, rows[i + 1] * 900
            g = 26
            x0, y0, x1, y1 = max(x0 - g, 0), max(y0 - g, 0), min(x1 + g, 1500), min(y1 + g, 900)
            w, h = int((x1 - x0) * U), int((y1 - y0) * U)
            kind = kinds[int(idx)]

            def d(c, w=w, h=h, kind=kind):
                p, R = paint("#ffffff"), skia.Rect.MakeWH(w, h)
                if kind == "arch":
                    q = skia.Path()
                    q.addRRect(_rr(R, w / 2 * .98, w / 2 * .98, 0, 0))
                    c.drawPath(q, p)
                elif kind == "round":
                    c.drawRoundRect(R, 46 * U, 46 * U, p)
                elif kind == "circle":
                    c.drawRoundRect(R, w * .32, h * .32, p)
                else:
                    c.drawRect(R, p)
            a = render_rgba(w, h, d)[..., 3]
            sx, sy = int(clamp((x0 + r.uniform(-16, 16)) * U, 0, ph.shape[1] - w)), int(clamp((y0 + r.uniform(-14, 14)) * U, 0, ph.shape[0] - h))
            pc = np.dstack([ph[sy:sy + h, sx:sx + w], a * .93])  # real paper is never perfectly solid
            m = int(26 * U)
            pc = cv2.copyMakeBorder(pc.astype(np.float32), m, m, m, m, cv2.BORDER_CONSTANT)
            t0 = .08 + j * .085
            self.add(self.lift(pc, U, 7), ox + (x0 + x1) / 2 + r.uniform(-7, 7), oy + (y0 + y1) / 2 + r.uniform(-6, 6), r.uniform(-1.6, 1.6), t0, U, (r.uniform(-120, 120), r.uniform(-90, 90)), 1.0, .8, 1.12)
            if j % 2 == 0:
                self.sfx(t0, "paper", .34, .6, (x0 + x1 - 1500) / 1500 * .5)
        self.guides = [(ox + cols[1] * 1500, 0, 1), (ox + cols[2] * 1500, 0, 1), (0, oy + rows[1] * 900, 0), (0, oy + rows[2] * 900, 0)]
        self.title(s.get("title"), 1.0, s.get("title_y", 640), s.get("title_color", "#f6f3ea"))

    def draw(self, c, t):
        c.clear(skia.ColorBLACK)
        q = step(t)
        n = int(round(q * 12))
        c.save()
        self.cam.apply(c, t, .4)
        c.drawImageRect(self.bg, skia.Rect.MakeXYWH(-130, -90, self.pw, self.ph), LINEAR)
        c.restore()
        for i, p in enumerate(self.pieces):
            if q < p["t0"] - 1e-6:
                continue
            k = prog(q, p["t0"], .5, "out")
            w = p["wob"]
            hold = n // 2  # pieces twitch every second drawing, as if nudged by hand
            jx, jy, jr = ((hsh(self.seed, i, hold, a) - .5) * 2 * w * b for a, b in ((0, 1.7), (1, 1.7), (2, .35)))
            c.save()
            self.cam.apply(c, t, p["depth"])
            put(c, p["im"], p["x"] + (1 - k) * p["frm"][0] + jx, p["y"] + (1 - k) * p["frm"][1] + jy, lerp(p["s0"], 1, k) / p["u"], p["rot"] + jr, p["a"])
            c.restore()
        if self.style == "shapes":
            k = prog(q, .9, .9, "inout")
            pt = paint("#f3efe4", .62, Style=skia.Paint.kStroke_Style, StrokeWidth=1.6)
            pt.setPathEffect(skia.DashPathEffect.Make([11, 9], (n % 20) * 1.0))
            c.save()
            self.cam.apply(c, t, 1)
            for x, y, v in self.guides:
                c.drawLine(*((x, H / 2 - H * .62 * k, x, H / 2 + H * .62 * k) if v else (W / 2 - W * .6 * k, y, W / 2 + W * .6 * k, y)), pt)
            c.restore()
        j = n // 3
        c.drawImage(self.scr, -80 + (hsh(j, 1) - .5) * 60, -60 + (hsh(j, 2) - .5) * 50, LINEAR, skia.Paint(BlendMode=skia.BlendMode.kScreen))


def _rr(R, tl, tr, br, bl):
    rr = skia.RRect()
    rr.setRectRadii(R, [skia.Point(tl, tl), skia.Point(tr, tr), skia.Point(br, br), skia.Point(bl, bl)])
    return rr


def greek_block(w, h, seed, unit, mn):
    from .pages import greek
    out, x, i = np.zeros((int(h * unit), int(w * unit)), np.float32), 20, 0
    while x + 190 < w:
        g = greek(190, h - 30, 15, (seed, i), unit, mn)
        a = int(x * unit)
        out[int(15 * unit):int(15 * unit) + g.shape[0], a:a + g.shape[1]] = g[:out.shape[0] - int(15 * unit)]
        x, i = x + 212, i + 1
    return out


class Archive(Scene):
    """Old film: gate weave, jitter, flicker, fresh dust on every frame, soft dark corners. Tone 'tv' is video tape off a tube set: scan lines, bleeding colour, a torn bottom edge.
    spec: image or video (+ start), caption label, tone 'bw'|'sepia'|'color'|'tv', ratio, push."""
    corner, vig, film = 1.0, .80, .0
    RATE = 18

    def build(self):
        s = self.s
        self.tv = s.get("tone") == "tv"
        if self.tv and self.th["name"] == "ez":
            raise StoryError(f"{s['id']}: tone 'tv' splits colours, which the EZ look does not allow; use 'bw' or 'color'")
        self.RATE = 30 if self.tv else Archive.RATE
        self.ratio = float(s.get("ratio", 1.37))
        self.fh = float(s.get("height", 990))
        self.fw = min(self.fh * self.ratio, W - 60)
        self.fh = self.fw / self.ratio
        U = 1.6
        self.frames, self.vid = [], None
        if s.get("video"):
            self.vid = self._decode(self.show["dir"] / s["video"], float(s.get("start", 0)), float(s.get("speed", 1)))
            if not s.get("cuts"):
                self._one_shot(float(s.get("start", 0)), float(s.get("speed", 1)))
            first = self._shot(0)
        else:
            first = self.pic(s)[..., :3]
            self.still = to_skia(self.grade(cover(first, int(self.fw * U), int(self.fh * U), s.get("focus", (.5, .5)))))
        b = cover(first, W // 4, H // 4)
        b = self.grade(cv2.GaussianBlur(b, (0, 0), 14)) * .34
        self.back = to_skia(cv2.resize(b, (W, H), interpolation=cv2.INTER_CUBIC))
        self.dust = [T.dust(1500, 1500, (self.seed % 5, i), 34) for i in range(7)]
        self.lines = T.scratches(int(self.fw), int(self.fh), self.seed % 5, 9, True)
        self.sfx(0, "hum" if self.tv else "projector", self.dur, .9)
        f0, f1 = s.get("focus", (.5, .5)), s.get("to", None)
        self.pushz = float(s.get("push", 1.07))
        self.to = f1

    def _shot(self, i):
        a = load_image(self.vid[min(i, len(self.vid) - 1)])
        x0, y0, x1, y1 = self.s.get("crop", (0, 0, 1, 1))
        h, w = a.shape[:2]
        return a[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)]

    def _one_shot(self, start, speed):
        """A clip that changes shot halfway shows something nobody chose: find the change and say where it is."""
        g = [cv2.resize(cv2.imread(str(f), cv2.IMREAD_REDUCED_GRAYSCALE_8), (64, 36), interpolation=cv2.INTER_AREA).astype(np.float32) for f in self.vid[:int(self.dur * self.RATE) + 1]]
        g = [a - a.mean() for a in g]  # a flickering lamp is not a new shot
        d = np.array([np.abs(a - b).mean() for a, b in zip(g, g[1:])] or [0])
        for i, v in enumerate(d):
            near = np.median(np.concatenate([d[max(0, i - 8):i], d[i + 1:i + 9]])) if len(d) > 2 else v
            if v > 24 and v > 3.5 * near and np.abs(g[max(i - 1, 0)] - g[min(i + 3, len(g) - 1)]).mean() > 20:
                at = (i + 1) / self.RATE
                raise StoryError(f"{self.s['id']}: the film changes to another shot {at:.1f}s into the scene ({start + at * speed:.2f}s in the file). Move 'start', shorten 'dur', slow it with 'speed', or write \"cuts\": true if you want both shots")

    def _decode(self, path, start, speed=1.0):
        if not .25 <= speed <= 4:
            raise StoryError(f"{self.s['id']}: speed {speed} is outside 0.25 to 4")
        d = CACHE / "film" / hashlib.md5(repr((str(path.resolve()), path.stat().st_mtime, start, self.dur, self.RATE) + ((speed,) if speed != 1 else ())).encode()).hexdigest()
        n = int(self.dur * self.RATE) + 2
        if len(list(d.glob("*.jpg"))) < n - 3:
            d.mkdir(parents=True, exist_ok=True)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(start), "-i", str(path), "-t", str(n / self.RATE * speed), "-vf", (f"setpts=PTS/{speed}," if speed != 1 else "") + f"fps={self.RATE},scale=1500:-2", "-q:v", "3", str(d / "%05d.jpg")], check=True)
        fs = sorted(d.glob("*.jpg"))
        if not fs:
            raise StoryError(f"no frames in {path} after {start}s")
        return fs

    def grade(self, a):
        k = self.s.get("tone", "bw")
        if k == "tv":
            m = a.mean(2, keepdims=True)
            return np.clip(((a - m) * 1.12 + m) * np.array([1.03, 1, 1.02]) * .92 + .045, 0, 1).astype(np.float32)
        if k == "color":
            m = a.mean((0, 1), keepdims=True)
            return np.clip((a - m) * .82 + m * np.array([1.05, 1, .90]) + .03, 0, 1).astype(np.float32)
        g = T.tone(lum(a), .01, .985, 1.12) * .84 + .05
        return (g[..., None] * np.array([1.0, .985, .945] if k == "bw" else [1.08, .96, .76], np.float32)).astype(np.float32)

    def draw(self, c, t):
        c.clear(skia.ColorBLACK)
        n = int(t * self.RATE + 1e-6)
        r = T.rng("gate", self.seed, n)
        c.drawImage(self.back, 0, 0)
        tt = n / self.RATE
        jx = 2.6 * math.sin(tt * 2.3) + r.normal(0, 1.1)  # weave plus jitter: it never lands on the same spot
        jy = 2.0 * math.sin(tt * 3.1 + 1) + r.normal(0, 1.4) + (9 if r.random() < .012 else 0)
        if self.tv:
            jx, jy = 0, 0
        R = skia.Rect.MakeXYWH((W - self.fw) / 2, (H - self.fh) / 2, self.fw, self.fh)
        im = self.still if self.vid is None else to_skia(self.grade(cover(self._shot(n), int(self.fw), int(self.fh), self.s.get("focus", (.5, .5)))))
        k = t / self.dur
        z = lerp(1.05, self.pushz + .05, k)
        dx, dy = 0, 0
        if self.to:
            dx, dy = (.5 - self.to[0]) * self.fw * (z - 1) * 2 * k, (.5 - self.to[1]) * self.fh * (z - 1) * 2 * k
        c.save()
        c.clipRRect(skia.RRect.MakeRectXY(R, 10, 10), True)
        c.translate(W / 2 + jx + dx, H / 2 + jy + dy)
        c.scale(z, z)
        c.rotate(0 if self.tv else r.normal(0, .035))
        c.drawImageRect(im, skia.Rect.MakeXYWH(-self.fw / 2, -self.fh / 2, self.fw, self.fh), LINEAR)
        c.restore()

    def finish(self, a, t):
        if self.tv:
            return self._tube(a, t)
        n = int(t * self.RATE + 1e-6)
        r = T.rng("dst", self.seed, n)
        a = a * (1 + r.normal(0, .022) + .018 * math.sin(n * .9))  # flicker
        x0, y0 = int((W - self.fw) / 2), int((H - self.fh) / 2)
        x1, y1 = x0 + int(self.fw), y0 + int(self.fh)
        d = self.dust[int(r.integers(0, len(self.dust)))]
        d = np.rot90(d, int(r.integers(0, 4)))  # the dust plate moves and turns on every frame
        if r.random() < .5:
            d = d[:, ::-1]
        d = cv2.resize(d, (max(x1 - x0, y1 - y0),) * 2)[:y1 - y0, :x1 - x0]
        sg = -1 if r.random() < .45 else 1
        m = np.clip(d * .75, 0, 1)
        if r.random() < .6:
            m = np.maximum(m, np.roll(self.lines[:y1 - y0, :x1 - x0], int(r.normal(0, 5)), 1) * .30)
        reg = a[y0:y1, x0:x1]
        reg[:] = reg * (1 - m[..., None]) + (.93 if sg > 0 else .04) * m[..., None]
        g = np.random.default_rng(self.seed + n).normal(0, 1, (H // 2, W // 2)).astype(np.float32)
        return a + cv2.resize(g, (W, H), interpolation=cv2.INTER_LINEAR)[..., None] * .034


    def _tube(self, a, t):
        """Tape on a tube: lines that will not hold still, colour that lags behind the picture, noise creeping up from the bottom."""
        x0, y0 = int((W - self.fw) / 2), int((H - self.fh) / 2)
        w, h = int(self.fw), int(self.fh)
        g, n = a[y0:y0 + h, x0:x0 + w], int(t * 30)
        r = T.rng("tube", self.seed, n)
        ln = 300  # the picture only ever had this many lines
        s = cv2.resize(g, (w // 2, ln), interpolation=cv2.INTER_AREA)
        y = np.arange(ln, dtype=np.float32)
        off = .7 * np.sin(y / 23 + t * 3) + r.normal(0, .28, ln) + 2.6 * np.exp(-((y / ln - (t * .23 % 1.5)) / .03) ** 2)
        tail = smooth(y / ln, .955, .99)
        off = off + tail * (18 + 9 * np.sin(y * .9 + t * 31))  # head-switching noise
        xx = np.arange(w // 2, dtype=np.float32)[None]
        s = cv2.remap(s, np.repeat(xx, ln, 0) + off[:, None].astype(np.float32), np.repeat(y[:, None], w // 2, 1), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        l = lum(s)[..., None]
        ch = cv2.GaussianBlur(np.roll(s - l, 5, 1), (0, 0), sigmaX=6, sigmaY=.8)  # colour is smeared and late
        ed = l - cv2.GaussianBlur(l[..., 0], (0, 0), 2)[..., None]
        s = l + ed * .55 + ch * 1.15 + (r.normal(0, 1, (ln, w // 2)).astype(np.float32) * .030)[..., None]
        s = s + (tail[:, None] * r.random((ln, w // 2)) ** 3 * .6)[..., None]
        s = cv2.resize(s.astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR)
        sc = .86 + .14 * np.sin(np.arange(h, dtype=np.float32) * 2 * np.pi * ln / h)
        s = s * sc[:, None, None] * (1 + .018 * math.sin(t * 50))
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        u, v = (xx / w - .5) * 2, (yy / h - .5) * 2
        e = smooth(1 - (np.abs(u) ** 9 + np.abs(v) ** 9), 0, .22) * (1 - .30 * (u * u + v * v) / 2)
        a[y0:y0 + h, x0:x0 + w] = np.clip(s * 1.10, 0, 1) * e[..., None]
        return a


class Parallax(Scene):
    """A photo in depth. spec: image (split into subject and background here), or layers [{image, depth, x, y, w}],
    title (sits between the layers), screen (dot-grid layer), move 'in'|'left'|'right'|'up'."""
    corner, vig = .8, .72

    def build(self):
        s, U = self.s, 1.5
        self.items = []
        self.tone_kind = s.get("tone", "color")
        pw, ph = int(W * 1.34 * U), int(H * 1.34 * U)
        if s.get("layers"):
            for i, l in enumerate(s["layers"]):
                a = load_image(self.show["dir"] / l["image"]) if not l.get("cut") else cutout(self.show["dir"] / l["image"], cut=l["cut"] if isinstance(l["cut"], list) else None, crop=l.get("crop"))
                if a.shape[2] == 3:
                    a = np.dstack([a, np.ones(a.shape[:2], np.float32)])
                a = fit_width(a, int(l.get("w", W * 1.3) * U))
                self.items.append((to_skia(self.look(a)), l.get("x", W / 2), l.get("y", H / 2), float(l["depth"]), U))
        else:
            a = cutout(self.show["dir"] / s["image"], cut=s.get("cut"), crop=s.get("crop"))
            a = cover(a, pw, ph, s.get("focus", (.5, .5)))
            m = a[..., 3]
            hole = (cv2.dilate(m, np.ones((int(17 * U),) * 2)) > .08).astype(np.uint8)
            k = 5
            small = cv2.resize(a[..., :3], (pw // k, ph // k), interpolation=cv2.INTER_AREA)
            hs = cv2.dilate(cv2.resize(hole, (pw // k, ph // k), interpolation=cv2.INTER_NEAREST), np.ones((3, 3)))
            fill = cv2.inpaint((small * 255).astype(np.uint8), hs, 5, cv2.INPAINT_TELEA).astype(np.float32) / 255
            fill = cv2.resize(cv2.GaussianBlur(fill, (0, 0), 2.0), (pw, ph), interpolation=cv2.INTER_CUBIC)
            fill += T.grain(pw, ph, 3, .8)[..., None] * .012
            hb = blur(hole.astype(np.float32), 5 * U)[..., None]
            back = a[..., :3] * (1 - hb) + fill * hb
            back = blur(back.astype(np.float32), 1.1 * U)  # a breath of depth of field
            self.items.append((to_skia(self.look(np.dstack([back, np.ones((ph, pw), np.float32)]))), W / 2, H / 2, .55, U))
            self.items.append((to_skia(self.look(np.dstack([a[..., :3], smooth(m, .25, .85)]))), W / 2, H / 2, 1.35, U))
        if s.get("title"):
            fnt = self.th["title"]
            size, ls = Y.fit(s["title"].upper(), fnt, W - 260, 460, s.get("title_size", 300), 90, 1.02)
            L = Y.Layout()
            hh = len(ls) * size * 1.05 + 60
            ty, tx = s.get("title_y", 330), s.get("title_x")
            if tx is None:  # slide the words along until the subject covers a corner of them, not a whole letter or two
                tx, wd = W / 2, max(Y.width(" ".join(q), fnt, size) for q in ls)
                if not s.get("layers"):
                    kx = ky = U
                    ox, oy = (pw / U - W) / 2, (ph / U - H) / 2
                    a0, a1 = int((ty - hh / 2 + 40 + oy) * ky), int((ty + hh / 2 - 40 + oy) * ky)
                    col = m[a0:a1].mean(0)
                    xs = np.arange(wd / 2 + 90, W - wd / 2 - 90 + 1, 12) if wd < W - 180 else np.array([W / 2])
                    cost = [abs(float(col[int((x - wd / 2 + ox) * kx):int((x + wd / 2 + ox) * kx)].mean()) - .09) + abs(x - W / 2) / W * .05 for x in xs]
                    tx = float(xs[int(np.argmin(cost))])
            L.para(s["title"].upper(), 0, 30, W, fnt, size, s.get("title_color", "#f4f0e6"), 1.02, "center")
            im = to_skia(render_rgba(int(W * U), int(hh * U), lambda c: L.draw(c, U)))
            self.items.insert(max(1, len(self.items) - 1), (im, tx, ty, .95, U))
        mv = s.get("move", "in")
        dx, dy = {"in": (0, 0), "left": (-120, 0), "right": (120, 0), "up": (0, -80)}[mv]
        self.cam = Camera(W, H, [(0, W / 2 - dx, H / 2 - dy, 1.02, 0), (self.dur, W / 2 + dx, H / 2 + dy, 1.13 if mv == "in" else 1.08, 0)], .004, "linear", self.seed % 7)
        self.scr = s.get("screen", self.th["name"] == "vox")
        if self.scr:  # the screen layer: it should look as if it plays on a real display
            yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
            p = 4.0
            self.grid = (.86 + .14 * (np.cos(xx * 2 * np.pi / p) * .5 + np.cos(yy * 2 * np.pi / p) * .5))[..., None].astype(np.float32)

    def look(self, a):
        if self.tone_kind == "bw":
            g = T.tone(lum(a[..., :3]), gamma=.95)
            a = np.dstack([g[..., None] * np.array([1, .985, .95], np.float32), a[..., 3]])
        return a

    def draw(self, c, t):
        c.clear(skia.ColorBLACK)
        for im, x, y, dep, u in self.items:
            c.save()
            cx, cy, z, r = self.cam.at(t)
            c.translate(W / 2, H / 2)
            zz = z ** dep
            c.scale(zz, zz)
            c.translate(-W / 2 - (cx - W / 2) * dep, -H / 2 - (cy - H / 2) * dep)
            put(c, im, x, y, 1 / u)
            c.restore()

    def finish(self, a, t):
        return a * self.grid * 1.05 if self.scr else a
