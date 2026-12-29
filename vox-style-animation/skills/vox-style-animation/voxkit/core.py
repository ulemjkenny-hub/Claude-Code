"""Core: sizes, easing, keyframes, camera, image helpers, cache. Everything is a pure function of time."""
from __future__ import annotations
import hashlib, math, os
from pathlib import Path
import cv2
import numpy as np
import skia

ROOT = Path(__file__).resolve().parent.parent
CACHE = Path(os.environ.get("VOXKIT_CACHE", Path.home() / ".cache" / "voxkit"))
STEP_FPS = 12  # hand-made elements move on twos; only the camera is smooth
LINEAR = skia.SamplingOptions(skia.FilterMode.kLinear, skia.MipmapMode.kLinear)
RGBA = skia.kRGBA_8888_ColorType


# ---------------------------------------------------------------- time
def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def lerp(a, b, k):
    return a + (b - a) * k


def ease(name, k):
    k = clamp(k)
    if name == "linear":
        return k
    if name == "in":
        return k ** 3
    if name == "out":
        return 1 - (1 - k) ** 3
    if name == "out5":
        return 1 - (1 - k) ** 5
    if name == "in5":
        return k ** 5
    if name == "inout":
        return 4 * k ** 3 if k < .5 else 1 - (-2 * k + 2) ** 3 / 2
    if name == "back":  # small overshoot, for paper that lands
        c = 1.1
        return 1 + (c + 1) * (k - 1) ** 3 + c * (k - 1) ** 2
    raise ValueError(f"unknown ease {name}")


def prog(t, start, dur, e="out"):
    return ease(e, (t - start) / dur) if dur > 0 else float(t >= start)


def step(t, fps=STEP_FPS):
    """Hold time on a 12 fps grid: the stop-motion feel of paper moved by hand."""
    return math.floor(t * fps + 1e-6) / fps


def hsh(*a):
    """Stable pseudo-random number in [0, 1) from any ints or strings."""
    return int(hashlib.md5(repr(a).encode()).hexdigest()[:8], 16) / 2 ** 32


# ---------------------------------------------------------------- colour
def rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def col(h, a=1.0):
    r, g, b = rgb(h)
    return skia.Color4f(r / 255, g / 255, b / 255, clamp(a))


def paint(h, a=1.0, **kw):
    p = skia.Paint(AntiAlias=True, Color4f=col(h, a))
    for k, v in kw.items():
        getattr(p, "set" + k)(v)
    return p


# ---------------------------------------------------------------- images
def to_skia(a, mips=True):
    """float 0..1 or uint8 array, HxW, HxWx3 or HxWx4 (straight alpha) -> skia image."""
    a = np.asarray(a)
    if a.dtype != np.uint8:
        a = (np.clip(a, 0, 1) * 255 + .5).astype(np.uint8)
    if a.ndim == 2:
        a = np.dstack([a] * 3)
    if a.shape[2] == 3:
        a = np.dstack([a, np.full(a.shape[:2], 255, np.uint8)])
        im = skia.Image.fromarray(np.ascontiguousarray(a), RGBA, skia.kOpaque_AlphaType)
    else:
        f = a.astype(np.float32)
        f[..., :3] *= f[..., 3:] / 255
        im = skia.Image.fromarray(np.ascontiguousarray((f + .5).astype(np.uint8)), RGBA, skia.kPremul_AlphaType)
    return im.withDefaultMipmaps() if mips else im


def surface(w, h):
    buf = np.zeros((int(h), int(w), 4), np.uint8)
    return buf, skia.Surface.MakeRasterDirect(skia.ImageInfo.Make(int(w), int(h), RGBA, skia.kPremul_AlphaType), buf, int(w) * 4)


def render_rgba(w, h, fn):
    """Draw with fn(canvas) and return straight-alpha float RGBA."""
    buf, s = surface(w, h)
    fn(s.getCanvas())
    s.flushAndSubmit()
    f = buf.astype(np.float32) / 255
    a = np.maximum(f[..., 3:], 1e-6)
    f[..., :3] = np.clip(f[..., :3] / a, 0, 1)
    return f


def load_image(path):
    """Read a picture as float RGB or RGBA."""
    a = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if a is None:
        raise FileNotFoundError(f"cannot read image: {path}")
    if a.dtype == np.uint16:
        a = (a / 257).astype(np.uint8)
    if a.ndim == 2:
        a = cv2.cvtColor(a, cv2.COLOR_GRAY2BGR)
    a = cv2.cvtColor(a, cv2.COLOR_BGRA2RGBA if a.shape[2] == 4 else cv2.COLOR_BGR2RGB)
    return a.astype(np.float32) / 255


def cover(img, w, h, focus=(.5, .5)):
    """Crop and scale to fill w x h, keeping the focus point (0..1) in frame."""
    ih, iw = img.shape[:2]
    s = max(w / iw, h / ih)
    r = cv2.resize(img, (max(w, round(iw * s)), max(h, round(ih * s))), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
    x = int(clamp(focus[0] * r.shape[1] - w / 2, 0, r.shape[1] - w))
    y = int(clamp(focus[1] * r.shape[0] - h / 2, 0, r.shape[0] - h))
    return np.clip(r[y:y + h, x:x + w], 0, 1)


def fit_width(img, w):
    h = max(1, round(img.shape[0] * w / img.shape[1]))
    return np.clip(cv2.resize(img, (int(w), h), interpolation=cv2.INTER_AREA if w < img.shape[1] else cv2.INTER_CUBIC), 0, 1)


def blur(a, s):
    return cv2.GaussianBlur(a, (0, 0), s) if s > .05 else a


def lum(a):
    return a[..., 0] * .299 + a[..., 1] * .587 + a[..., 2] * .114


def smooth(x, a, b):
    k = np.clip((x - a) / (b - a), 0, 1)
    return k * k * (3 - 2 * k)


def cached(key, fn):
    """Disk cache for baked plates, so parallel render workers do not bake twice."""
    d = CACHE / "bake"
    d.mkdir(parents=True, exist_ok=True)
    p = d / (hashlib.sha1(repr(key).encode()).hexdigest() + ".npy")
    if p.exists():
        try:
            return np.load(p).astype(np.float32) / 255
        except Exception:
            p.unlink(missing_ok=True)
    a = np.asarray(fn())
    u = (np.clip(a, 0, 1) * 255 + .5).astype(np.uint8)
    tmp = p.with_suffix(f".{os.getpid()}.tmp.npy")
    np.save(tmp, u)
    os.replace(tmp, p)
    return u.astype(np.float32) / 255


def put(c, im, cx, cy, scale=1.0, rot=0.0, alpha=1.0, blend=None, shadow=0.0, flt=None):
    """Draw an image centred at cx, cy. shadow = lift in px (soft contact shadow, down-right)."""
    if alpha <= 0:
        return
    c.save()
    c.translate(cx, cy)
    c.rotate(rot)
    c.scale(scale, scale)
    p = skia.Paint(AntiAlias=True, Alphaf=clamp(alpha))
    if blend is not None:
        p.setBlendMode(blend)
    if flt is not None:
        p.setImageFilter(flt)
    if shadow > 0:
        s = 1 / max(scale, 1e-3)
        q = skia.Paint(AntiAlias=True, Alphaf=clamp(alpha))
        q.setImageFilter(skia.ImageFilters.DropShadowOnly(shadow * .35 * s, shadow * .75 * s, shadow * .9 * s, shadow * .9 * s, skia.ColorSetARGB(120, 0, 0, 0)))
        c.drawImage(im, -im.width() / 2, -im.height() / 2, LINEAR, q)
        q.setImageFilter(skia.ImageFilters.DropShadowOnly(1 * s, 2 * s, 2 * s, 2 * s, skia.ColorSetARGB(110, 0, 0, 0)))
        c.drawImage(im, -im.width() / 2, -im.height() / 2, LINEAR, q)
    c.drawImage(im, -im.width() / 2, -im.height() / 2, LINEAR, p)
    c.restore()


# ---------------------------------------------------------------- camera
class Camera:
    """Keys are (time, cx, cy, zoom, rot) in plate pixels. Between keys it eases; it never fully stops (drift)."""

    def __init__(self, W, H, keys, drift=.012, e="inout", seed=0):
        self.W, self.H, self.keys, self.drift, self.e = W, H, sorted(keys, key=lambda k: k[0]), drift, e
        self.seed = seed

    def _raw(self, t):
        ks = self.keys
        if t <= ks[0][0]:
            v = ks[0][1:]
        elif t >= ks[-1][0]:
            v = ks[-1][1:]
        else:
            for a, b in zip(ks, ks[1:]):
                if a[0] <= t <= b[0]:
                    k = ease(self.e, (t - a[0]) / max(b[0] - a[0], 1e-6))
                    z = math.exp(lerp(math.log(a[3]), math.log(b[3]), k))
                    v = (lerp(a[1], b[1], k), lerp(a[2], b[2], k), z, lerp(a[4], b[4], k))
                    break
        return v

    def at(self, t):
        x, y, z, r = self._raw(t)
        z *= 1 + self.drift * t  # slow push that never stops
        r += .12 * math.sin(t * .7 + self.seed)
        x += 2.2 * math.sin(t * .9 + self.seed) / z
        y += 1.8 * math.sin(t * 1.13 + self.seed * 2) / z
        return x, y, z, r

    def speed(self, t, dt=1 / 30):
        """Screen speed in px per frame at the frame edge, used for the quick blur on every zoom."""
        a, b = self._raw(t - dt / 2), self._raw(t + dt / 2)
        pan = math.hypot(b[0] - a[0], b[1] - a[1]) * b[2]
        return pan + abs(b[2] / a[2] - 1) * self.W / 2

    def apply(self, c, t, depth=1.0):
        x, y, z, r = self.at(t)
        c.translate(self.W / 2, self.H / 2)
        c.rotate(r * depth)
        z = z ** depth
        c.scale(z, z)
        c.translate(-self.W / 2 - (x - self.W / 2) * depth, -self.H / 2 - (y - self.H / 2) * depth)

    def to_screen(self, t, px, py):
        x, y, z, r = self.at(t)
        a = math.radians(r)
        dx, dy = (px - x) * z, (py - y) * z
        return self.W / 2 + dx * math.cos(a) - dy * math.sin(a), self.H / 2 + dx * math.sin(a) + dy * math.cos(a)
