"""Scene base class: camera, marks, chips, transitions baked into each clip, motion blur, lens and film finishing."""
from __future__ import annotations
import math
import cv2
import numpy as np
import skia
from . import marks as M
from . import textures as T
from . import type as Y
from .core import Camera, LINEAR, clamp, ease, hsh, lerp, load_image, paint, prog, put, rgb, smooth, step, surface, to_skia, render_rgba
from .theme import THEMES
from .timing import cue, scene_seconds

W, H, FPS = 1920, 1080, 30
SAFE = 60


class StoryError(ValueError):
    """The storyboard asks for something that breaks a rule of the style. The message says what to change."""


class Scene:
    vig, corner, film = .42, 0.0, .010  # vignette strength, corner blur, film grain
    drift = .010

    def __init__(self, spec, show):
        self.s, self.show = spec, show
        self.th = dict(THEMES[show["theme"]])
        if spec["type"] in self.th["banned"]:
            raise StoryError(f"{spec['id']}: scene type '{spec['type']}' is not allowed in the {self.th['name']} look")
        self.seed = spec.get("seed", int(hsh(show.get("title", ""), spec["id"]) * 1e6))
        self.dur = scene_seconds(spec)
        self.lead = float(spec.get("lead", .35))
        self.tin, self.tout = spec.get("in", "cut"), spec.get("out", "cut")
        for x in (self.tin, self.tout):
            if x not in self.th["transitions"]:
                raise StoryError(f"{spec['id']}: transition '{x}' is not allowed in the {self.th['name']} look; use one of {self.th['transitions']}")
        self.dirn = {"left": -1, "right": 1}[spec.get("dir", "left")]
        self.arrive = self.tin in ("speed", "clouds")  # the shot is already under way when it appears: nothing slides in
        self.events, self.marks = [], []  # sounds: (t, name, dur, gain, pan); marks: (Mark, t0, frame name)
        self.cam = Camera(W, H, [(0, W / 2, H / 2, 1.0, 0.0)], self.drift, seed=self.seed % 7)
        self.build()
        self._chips()
        self._vig = None
        if self.tout in ("speed", "clouds"):
            self.sfx(self.dur - .42, "whoosh", .84, .8)

    # ---- to override
    def build(self):
        raise NotImplementedError

    def draw(self, c, t):
        raise NotImplementedError

    def finish(self, a, t):
        """a: float32 RGB 0..1. Extra looks of a scene type go here."""
        return a

    # ---- helpers
    def pic(self, d, key="image", crop="crop"):
        """Load a picture named in the storyboard. crop = [x0, y0, x1, y1] in 0..1 trims scan borders, numbers and stamps."""
        f = self.show["dir"] / d[key]
        if not f.exists():
            raise StoryError(f"{self.s['id']}: picture not found: {f}")
        a = load_image(f)
        if d.get(crop):
            x0, y0, x1, y1 = d[crop]
            h, w = a.shape[:2]
            a = a[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)]
        return a

    boxdim = None  # (w, h) of a scanned image in page px, for marks given as box = [x0, y0, x1, y1] in 0..1

    def mark_boxes(self, m, find):
        if "on" in m:
            try:
                return find(m["on"])
            except KeyError as e:
                raise StoryError(f"{self.s['id']}: {e.args[0]}. Marks must repeat the words exactly as printed") from None
        if "box" in m and self.boxdim:
            w, h = self.boxdim
            x0, y0, x1, y1 = m["box"]
            return [(x0 * w, y0 * h, x1 * w, y1 * h)]
        raise StoryError(f"{self.s['id']}: a mark needs 'on' (words on the page) or, on a scanned image, 'box'")

    def sfx(self, t, name, dur=.4, gain=1.0, pan=0.0):
        self.events.append((t, name, dur, gain, clamp(pan, -.7, .7)))

    def cue(self, phrase, default):
        t = cue(self.s.get("say"), phrase, self.lead, self.dur)
        return default if t is None else t

    def plan_marks(self, find, unit=2.0, start=1.0):
        """Turn spec['marks'] into timed marks. One highlighter per scene: two at once and nobody knows where to look."""
        ms = self.s.get("marks", [])
        if sum(m["kind"] == "highlight" for m in ms) > 1:
            raise StoryError(f"{self.s['id']}: two highlights in one scene. Split it into two scenes, or make one of them a pen mark")
        if len(ms) > 3:
            raise StoryError(f"{self.s['id']}: {len(ms)} marks in one scene; three is the limit")
        t, out = start, []
        for i, m in enumerate(ms):
            boxes = self.mark_boxes(m, find)
            at = float(m["at"]) if "at" in m else max(t, self.cue(m.get("cue", m.get("on")), t + (.4 if i else 0)) - .15)
            if at > self.dur - .5:
                raise StoryError(f"{self.s['id']}: mark on {m.get('on')!r} starts at {at:.1f}s but the scene ends at {self.dur:.1f}s")
            kw = {k: m[k] for k in ("wid", "low", "double", "bend", "head") if k in m}
            col = m.get("color", self.th["hl"] if m["kind"] == "highlight" else self.th["pen"])
            if m["kind"] == "arrow":
                x0, y0, x1, y1 = boxes[0]
                side = m.get("from", "right-below")
                gap = 14
                tip = {"right": (x1 + gap, (y0 + y1) / 2), "left": (x0 - gap, (y0 + y1) / 2)}["left" if "left" in side else "right"]
                L = m.get("len", 190)
                sx = -1 if "left" in side else 1
                sy = -1 if "above" in side else 1
                src = (tip[0] + sx * L, tip[1] + sy * L * .62)
                ks = [M.arrow(*src, *tip, seed=(self.seed, i), col=col, unit=unit, bend=m.get("bend", .18 * sx * sy), head=m.get("head", 30), wid=m.get("wid", 6))]
            else:
                if m["kind"] == "circle" and len(boxes) > 1:
                    boxes = [(min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))]
                ks = [M.make(m["kind"], b, (self.seed, i, j), col, unit, **kw) for j, b in enumerate(boxes)]
            for k in ks:
                out.append((k, at))
                self.sfx(at - .01, k.sound, k.dur, .9 if k.sound == "marker" else .8, .15)
                at += k.dur + .10
            t = at + .25
        self.marks = out
        return out

    def draw_marks(self, c, t):
        for k, t0 in self.marks:
            k.draw(c, ease("inout", clamp((t - t0) / k.dur)) * .35 + .65 * clamp((t - t0) / k.dur))

    def frame_box(self, boxes, zoom=None, maxz=2.4, fill=.52):
        """Camera target (cx, cy, zoom) that shows these boxes comfortably."""
        x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
        x1, y1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
        z = zoom or clamp(min(W * fill / max(x1 - x0, 1), H * .34 / max(y1 - y0, 1)), 1.0, maxz)
        return (x0 + x1) / 2, (y0 + y1) / 2, z

    # ---- chips: torn paper labels in screen space
    def _chips(self):
        self._chip = []
        x = SAFE + 6
        lab, src = self.s.get("label"), self.s.get("source")
        if lab:
            self._chip.append((self.chip_image(lab, 34, self.th["label"]), x, H - SAFE - (50 if src else 6), .35))
        if src:
            word = "Эх сурвалж: " if self.show.get("lang") == "mn" else self.th["source"]
            self._chip.append((self.chip_image(word + src, 21, "sans-sb"), x, H - SAFE + 6, .5))

    def chip_image(self, text, size, fnt, col=None):
        u = 2
        w = Y.width(text, fnt, size) + size * 1.15
        if w > W - 2 * SAFE:
            raise Y.FitError(f"label too long for the frame: {text!r}")
        h, g = size * 1.72, 16
        Wd, Hd = int((w + 2 * g) * u), int((h + 2 * g) * u)
        a, lip = T.torn_mask(Wd - 2 * g * u, Hd - 2 * g * u, (self.seed, text), 2.2 * u, "tblr" if self.th["name"] == "vox" else "tb", 3 * u)
        base = T.paper(Wd - 2 * g * u, Hd - 2 * g * u, "white" if self.th["name"] == "vox" else "ez", 3)
        L = Y.Layout()
        L.para(text, size * .575, (h - Y.metrics(fnt, size)[2]) / 2, w, fnt, size, "#141414")
        img = Y.print_layout(L, base, u, self.seed)
        full = np.zeros((Hd, Wd, 4), np.float32)
        full[g * u:-g * u, g * u:-g * u] = np.dstack([img, a])
        return self.lift(full, u, 5)

    def lift(self, rgba, unit, px):
        """Bake the shadow into a cut-out: soft for vox, printed dots for EZ."""
        a = rgba[..., 3]
        if self.th["shadow"] == "dots":
            h, w = a.shape
            d = 7 * unit
            yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
            dot = 1 - smooth(np.hypot(xx % d - d / 2, yy % d - d / 2), 1.7 * unit - .7, 1.7 * unit + .7)
            sh = np.roll(np.roll(a, int(px * 1.6 * unit), 0), int(px * 1.1 * unit), 1) * dot * .42
        else:
            sh = np.zeros_like(a)
            for off, bl, k in ((px * .25, px * .25, .34), (px * .8, px * 1.0, .30)):
                s = cv2.GaussianBlur(np.roll(np.roll(a, int(off * unit), 0), int(off * .5 * unit), 1), (0, 0), max(bl * unit, .5)) * k
                sh = 1 - (1 - sh) * (1 - s)
        oa = a + sh * (1 - a)
        out = np.zeros_like(rgba)
        out[..., :3] = rgba[..., :3] * (a / np.maximum(oa, 1e-5))[..., None]
        out[..., 3] = oa
        return to_skia(out)

    def draw_chips(self, c, t):
        for im, x, y, t0 in self._chip:
            k = prog(step(t), t0, .34, "out")
            if k > 0:
                w, h = im.width() / 2, im.height() / 2
                c.save()
                c.clipRect(skia.Rect.MakeXYWH(0, 0, x - 16 + w * k + 2, H))
                put(c, im, x - 16 + w / 2 - (1 - k) * 26, y - h / 2, .5, -.5)
                c.restore()

    # ---- transitions live inside the clip, so clips can be cut together anywhere
    def defocus(self, t):
        """Focus hunting: on every camera move the lens goes soft, snaps sharp, misses by a hair and settles. px of blur."""
        if self.th["name"] == "ez" or self.s.get("focus_hunt") is False:
            return 0.0
        out, ks = 0.0, self.cam.keys
        for a, b in zip(ks, ks[1:]):
            size = min(1.0, abs(math.log(b[3] / a[3])) / .45)
            if size < .12 or b[0] - a[0] > 2.5:
                continue
            u = (t - a[0]) / max(b[0] - a[0], .1)
            if 0 < u < 1:
                out = max(out, 7.5 * size * math.sin(math.pi * u ** 1.25) ** 1.2)
            v = (t - b[0]) / .34
            if 0 <= v < 1:
                out = max(out, 2.6 * size * math.sin(math.pi * v))
        return out

    def _edge(self, t):
        """Speed curve: accelerate into the cut, decelerate out of it, same direction on both sides."""
        T_, D = .36, 460
        x = 0.0
        if self.tout == "speed" and t > self.dur - T_:
            x += self.dirn * D * ((t - self.dur + T_) / T_) ** 4
        if self.tin == "speed" and t < T_:
            x -= self.dirn * D * (1 - t / T_) ** 4
        return x

    def _paint(self, t):
        buf, s = surface(W, H)
        c = s.getCanvas()
        x = self._edge(t)
        c.save()
        if x:
            z = 1 + 2.15 * abs(x) / W
            c.translate(W / 2 + x, H / 2)
            c.scale(z, z)
            c.translate(-W / 2, -H / 2)
        self.draw(c, t)
        c.restore()
        s.flushAndSubmit()
        return buf[..., :3]

    def frame(self, i):
        t = i / FPS
        sp = self.cam.speed(t) + abs(self._edge(t + .5 / FPS) - self._edge(t - .5 / FPS)) * 1.3
        n = 1 if sp < 6 else int(min(15, 3 + sp / 7))  # quick blur on every zoom: a real open shutter
        if n == 1:
            a = self._paint(t).astype(np.float32) / 255
        else:
            acc = np.zeros((H, W, 3), np.float32)
            for j in range(n):
                acc += self._paint(clamp(t + (j / (n - 1) - .5) * .85 / FPS, 0, self.dur - 1e-4))
            a = acc / (255 * n)
        a = self.finish(a, t)
        d = self.defocus(t)
        if d > .3:
            q = cv2.GaussianBlur(cv2.resize(a, (W // 2, H // 2), interpolation=cv2.INTER_AREA), (0, 0), d / 2)
            a = cv2.resize(q, (W, H), interpolation=cv2.INTER_LINEAR)
        return self._out(self._lens(a, i, t), t)

    def _out(self, a, t):
        a = (np.clip(a, 0, 1) * 255 + .5).astype(np.uint8)
        if not self._chip:
            return a
        y0 = H - 220  # captions stay sharp: they go on after the lens
        buf, s = surface(W, 220)
        c = s.getCanvas()
        c.translate(0, -y0)
        self.draw_chips(c, t)
        s.flushAndSubmit()
        k = 1.0
        for on, edge in ((self.tout, self.dur - t), (self.tin, t)):
            if on in ("fade", "clouds", "speed"):
                k = min(k, clamp(edge / .4))
        o = buf.astype(np.float32) * k
        a[y0:] = np.clip(a[y0:] * (1 - o[..., 3:] / 255) + o[..., :3] + .5, 0, 255).astype(np.uint8)
        return a

    def _lens(self, a, i, t):
        if self._vig is None:
            self._vig = T.vignette(W, H, self.vig)[..., None]
            yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
            d = np.hypot((xx - W / 2) / (W / 2), (yy - H / 2) / (H / 2)) / math.sqrt(2)
            self._cb = smooth(d, .52, .98)[..., None] * self.corner
        if self.corner:  # blur on the corners draws the eye to the middle
            q = cv2.resize(a, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
            q = cv2.resize(cv2.GaussianBlur(q, (0, 0), 3.2), (W, H), interpolation=cv2.INTER_LINEAR)
            a = a * (1 - self._cb) + (np.minimum(q, a + .06) if self.th["name"] == "ez" else q) * self._cb  # no glow round a card on black
        a = a * self._vig
        if self.film:
            g = _grain_bank()
            r = np.random.default_rng((self.seed * 7919 + i) % 2 ** 32)
            y, x = r.integers(0, 256), r.integers(0, 256)
            a = a + g[y:y + H, x:x + W, None] * self.film
        for on, edge in ((self.tout, self.dur - t), (self.tin, t)):
            if on == "fade" and edge < .4:
                a = a * ease("inout", edge / .4)
            if on == "clouds" and edge < .55:
                a = self._cloud(a, edge, t if on == self.tin and edge == t else t - self.dur)
        return a

    def _cloud(self, a, edge, signed):
        """Clouds roll over the frame, hide the cut completely, and roll away on the other side."""
        n = _cloud_field()
        k = ease("inout", 1 - edge / .55)
        off = int(720 + signed * 1100)
        f = n[60:60 + H, off:off + W]
        al = smooth(f, 1.05 - 1.55 * k, 1.42 - 1.55 * k)[..., None]
        shade = (.60 + .40 * f)[..., None] * np.array([.95, .97, 1.0], np.float32)
        return a * (1 - al) + shade * al


_BANK = {}


def _grain_bank():
    if "g" not in _BANK:
        _BANK["g"] = T.grain(W + 256, H + 256, 77, .55)
    return _BANK["g"]


def _cloud_field():
    if "c" not in _BANK:
        w, h = W + 1440, H + 120
        _BANK["c"] = T.clouds(w, h, 5, 620, 0.0, 1.0)
    return _BANK["c"]
