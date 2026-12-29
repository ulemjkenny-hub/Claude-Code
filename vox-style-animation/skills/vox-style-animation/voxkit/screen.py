"""A web page filmed off a real display: pointer, lens curve, shallow focus, fringing, bloom, subpixels, shimmer, noise."""
from __future__ import annotations
import cv2
import numpy as np
import skia
from . import marks as M
from . import textures as T
from . import type as Y
from .core import Camera, LINEAR, blur, clamp, ease, fit_width, lerp, load_image, paint, prog, render_rgba, to_skia
from .stage import FPS, H, W, Scene, StoryError


class Screen(Scene):
    """spec: site, title, byline, body [paragraphs], marks (highlight sits low), photo; or image (a real screenshot) + marks with box."""
    corner, vig, U = .0, .55, 1.9

    def build(self):
        s, U, w = self.s, self.U, 1500
        self.px = (W - w) / 2
        if s.get("image"):
            a = fit_width(self.pic(s)[..., :3], int(w * U))
            self.boxdim = (w, a.shape[0] / U)
            a = a[:int(2400 * U)]
            self.h, L = a.shape[0] / U, Y.Layout()
        else:
            L, x, cw, y = Y.Layout(), 250, 1000, 150.0
            hs, _ = Y.fit(s["title"], "sans-blk", cw, 330, 74, 40, 1.12)
            if s.get("section"):
                y = L.para(s["section"].upper(), x, y, cw, "sans-b", 20, "#b3261e", track=.08) + 14
            y = L.para(s["title"], x, y, cw, "sans-blk", hs, "#121212", 1.12) + 16
            if s.get("byline"):
                y = L.para(s["byline"], x, y, cw, "sans", 23, "#5c5c5c") + 26
            ph = None
            if s.get("photo"):
                from .core import cover
                ph = (int(x * U), int(y * U), cover(self.pic(s, "photo", "photo_crop")[..., :3], int(cw * U), int(cw * .5 * U)))
                y += cw * .5 + 40
            for p in s["body"]:
                y = L.para(p, x, y, cw, "serif", 34, "#1c1c1c", 1.5) + 24
            self.h = y + 500
            img = np.ones((int(self.h * U), int(w * U), 3), np.float32) * .985
            img[:int(86 * U)] = .985
            img[int(86 * U):int(87.5 * U)] = .84
            if ph:
                img[ph[1]:ph[1] + ph[2].shape[0], ph[0]:ph[0] + ph[2].shape[1]] = ph[2]
            L2 = Y.Layout()
            L2.para(s.get("site", ""), 250, 32, 900, "sans-blk", 32, "#121212")
            im = render_rgba(img.shape[1], img.shape[0], lambda c: (L.draw(c, U), L2.draw(c, U)))
            a = img * (1 - im[..., 3:]) + im[..., :3] * im[..., 3:]
        self.lay, self.img = L, to_skia(a.astype(np.float32))
        for m in s.get("marks", []):
            if m["kind"] == "highlight":
                m.setdefault("low", True)
        self.plan_marks(L.find, U, start=1.7)
        self.sfx(0, "hum", self.dur, 1.0)
        # pointer and scroll go to the first mark
        by = self.mark_boxes(s["marks"][0], L.find) if s.get("marks") else [(500, 420, 900, 460)]
        x0, y0, x1, y1 = by[0]
        end = by[-1]
        ta = self.marks[0][1] if self.marks else 2.0
        tb = ta + sum(k.dur + .1 for k, _ in self.marks[:len(by)]) if s.get("marks") else ta + .5
        cy = (y0 + y1) / 2
        self.scroll = [(0, 0), (max(ta - 1.5, .2), 0), (max(ta - .55, .7), max(0, cy - 520))]
        self.path = [(0, 1250, 760), (max(ta - .7, .5), 1180, 700), (ta - .02, x0 - 6, cy + 6 - self.scroll[-1][1]), (tb, end[2] + 8, (end[1] + end[3]) / 2 + 8 - self.scroll[-1][1]), (tb + 1.1, end[2] + 90, cy + 90 - self.scroll[-1][1])]
        self.sfx(ta - .06, "click", .1, 1.0)
        fy = cy - self.scroll[-1][1]
        cx = self.px + (750 if not s.get("image") else clamp((x0 + x1) / 2, 520, w - 520))
        self.cam = Camera(W, H, [(0, W / 2, H / 2, 1.02, 0), (max(ta - 1.0, .3), W / 2, H / 2, 1.04, 0), (ta + .1, cx, lerp(H / 2, fy, .8), 1.58, -1.4)], .012, seed=self.seed % 7)
        self._maps()

    def _maps(self):
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        u, v = (xx - W / 2) / (W / 2), (yy - H / 2) / (H / 2)
        r2 = u * u + v * v * .6
        self.maps = []
        for k in (.052, .0545, .057):  # slight lens curve; each colour bends a little differently: fringing
            f = 1 + k * (r2 - 1.62)  # never samples outside the picture
            self.maps.append(cv2.convertMaps(u * f * W / 2 + W / 2, v * f * H / 2 + H / 2, cv2.CV_16SC2))
        d = np.abs(v * .85 + u * .35)
        self.dof = np.clip((d - .30) / .62, 0, 1)[..., None].astype(np.float32)
        p = xx.astype(int) % 6 // 2
        sub = np.stack([(p == i) for i in range(3)], 2).astype(np.float32)
        row = .90 + .10 * np.cos(yy * 2 * np.pi / 6)
        self.sub = (.80 + .46 * sub * row[..., None]).astype(np.float32)

    def _at(self, keys, t, e="inout"):
        if t <= keys[0][0]:
            return keys[0][1:]
        for a, b in zip(keys, keys[1:]):
            if t <= b[0]:
                k = ease(e, (t - a[0]) / max(b[0] - a[0], 1e-6))
                return tuple(lerp(p, q, k) for p, q in zip(a[1:], b[1:]))
        return keys[-1][1:]

    def draw(self, c, t):
        c.clear(skia.ColorSetRGB(214, 216, 220))
        self.cam.apply(c, t)
        sc = self._at(self.scroll, t)[0]
        c.save()
        c.translate(self.px, -sc)
        c.drawImageRect(self.img, skia.Rect.MakeWH(self.img.width() / self.U, self.h), LINEAR)
        self.draw_marks(c, t)
        c.restore()
        x, y = self._at(self.path, t)
        self.pointer(c, self.px + x, y)

    def pointer(self, c, x, y):
        p = skia.Path()
        for i, (a, b) in enumerate(((0, 0), (0, 34), (8.2, 26.6), (13.6, 39), (19.6, 36.4), (14.2, 24.4), (25, 24.4))):
            (p.moveTo if i == 0 else p.lineTo)(x + a, y + b)
        p.close()
        sh = paint("#000000", .30)
        sh.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 3))
        q = skia.Path(p)
        q.offset(2, 4)
        c.drawPath(q, sh)
        c.drawPath(p, paint("#0c0c0c"))
        c.drawPath(p, paint("#ffffff", Style=skia.Paint.kStroke_Style, StrokeWidth=2.2, StrokeJoin=skia.Paint.kRound_Join))

    def finish(self, a, t):
        a = np.dstack([cv2.remap(a[..., i], *self.maps[i], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE) for i in range(3)])
        q = cv2.resize(a, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
        soft = cv2.resize(cv2.GaussianBlur(q, (0, 0), 1.7), (W, H), interpolation=cv2.INTER_LINEAR)
        a = a * (1 - self.dof) + soft * self.dof
        glow = cv2.resize(cv2.GaussianBlur(np.clip(q - .62, 0, 1), (0, 0), 9), (W, H), interpolation=cv2.INTER_LINEAR)
        a = a * .86 * self.sub + glow * .34  # subpixels under the bloom
        y = np.arange(H, dtype=np.float32)
        band = .5 + .5 * np.sin((y / H * 2.2 - t * .55) * 2 * np.pi)
        lines = .5 + .5 * np.sin((y / 5.0 - t * 9) * 2 * np.pi)
        a = a * (1 - .045 * band ** 3 - .022 * lines)[:, None, None]
        a = a * np.array([.965, .99, 1.03], np.float32)
        n = np.random.default_rng(self.seed + int(t * FPS)).normal(0, 1, (H // 2, W // 2)).astype(np.float32)
        return a + cv2.resize(n, (W, H), interpolation=cv2.INTER_NEAREST)[..., None] * .013
