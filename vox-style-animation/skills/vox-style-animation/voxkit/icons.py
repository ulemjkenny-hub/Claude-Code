"""Small printed pictures for counting and for things that move on a map. Any emoji works; the common ones have names."""
from __future__ import annotations
from functools import lru_cache
import cv2
import numpy as np
from . import type as Y
from .core import paint, render_rgba, rgb, smooth, to_skia
from .textures import noise

NAMES = {
    "person": "🧍", "people": "👥", "family": "👪", "worker": "👷", "helmet": "🪖", "child": "🧒", "baby": "👶", "plane": "✈", "jet": "🛩", "ship": "🚢", "ferry": "⛴", "boat": "⛵", "truck": "🚚", "car": "🚗",
    "bus": "🚌", "train": "🚆", "rocket": "🚀", "satellite": "🛰", "helicopter": "🚁", "house": "🏠", "building": "🏢", "bank": "🏦", "factory": "🏭", "hospital": "🏥", "school": "🏫", "city": "🏙", "tent": "⛺",
    "barrel": "🛢", "coin": "🪙", "bag": "💰", "money": "💵", "gem": "💎", "gold": "🥇", "box": "📦", "bread": "🍞", "wheat": "🌾", "rice": "🍚", "meat": "🥩", "milk": "🥛", "pill": "💊",
    "horse": "🐎", "sheep": "🐑", "goat": "🐐", "cow": "🐄", "camel": "🐫", "fish": "🐟", "tree": "🌲", "mountain": "⛰", "fire": "🔥", "drop": "💧", "bolt": "⚡", "sun": "☀", "snow": "❄", "bomb": "💣",
    "phone": "📱", "laptop": "💻", "disk": "💾", "book": "📖", "document": "📄", "ballot": "🗳", "flag": "🚩", "star": "⭐", "heart": "❤", "pin": "📍", "clock": "🕐", "pick": "⛏", "wrench": "🔧", "scales": "⚖",
}
NOSE = {"plane": 45, "jet": 20, "rocket": 45}  # which way the picture points, degrees above the horizon
LEFT = {"ferry", "truck", "car", "bus", "horse", "sheep", "goat", "cow", "camel", "fish", "helicopter"}  # drawn facing left


@lru_cache(64)
def masks(name, px):
    """-> (outline filled solid, the lines inside it), both px tall, trimmed."""
    ch = NAMES.get(name, name)
    try:
        w = Y.width(ch, "icon", 400)
    except Y.FitError:
        from .stage import StoryError
        raise StoryError(f"no icon called {name!r}; use an emoji or one of: {', '.join(NAMES)}") from None
    n = 560
    a = render_rgba(n, n, lambda c: Y.draw_text(c, ch, n / 2, n * .76, "icon", 400, paint("#ffffff"), 0, "center"))[..., 3]
    out = cv2.copyMakeBorder((a < .5).astype(np.uint8), 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=1)
    cv2.floodFill(out, None, (0, 0), 2)
    solid = np.maximum(a, cv2.GaussianBlur((out[1:-1, 1:-1] != 2).astype(np.float32), (0, 0), .7))
    ys, xs = np.where(solid > .1)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    k = px / (y1 - y0)
    f = lambda m: np.clip(cv2.resize(m[y0:y1, x0:x1], (max(2, round((x1 - x0) * k)), px), interpolation=cv2.INTER_AREA), 0, 1)
    s, l = f(solid), f(a)
    return s, l * 0 if l.sum() > s.sum() * .86 else l  # a picture that is all ink has no lines to darken


def stamp(name, px, col, seed=0, unit=1.5, rim=0):
    """The icon as it comes off a rubber stamp. rim > 0 leaves a paper edge round it, like a cut-out."""
    s, l = masks(name, int(px * unit))
    p = int((rim + 4) * unit)
    s, l = (cv2.copyMakeBorder(m, p, p, p, p, cv2.BORDER_CONSTANT) for m in (s, l))
    h, w = s.shape
    c = np.array(rgb(col), np.float32) / 255
    wear = smooth(noise(w, h, 3.0 * unit, (seed, 1), 2), .74, .95) * smooth(noise(w, h, 30 * unit, (seed, 2), 2), .35, .75) * .7
    body = c * (.95 + .10 * noise(w, h, 18 * unit, (seed, 3), 2))[..., None]
    ln = .62 if px >= 100 else .40  # small icons keep light lines, or they fill up
    img = body * (1 - ln * l[..., None]) if c.mean() > .25 else body + (1 - l[..., None]) * .30 * s[..., None]
    if not rim:
        return np.dstack([np.clip(img, 0, 1), s * (1 - wear)])
    k = int(rim * unit) * 2 + 1
    e = smooth(cv2.GaussianBlur(cv2.dilate(s, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))), (0, 0), 1.2 * unit), .4, .6)
    a = s[..., None]
    return np.dstack([np.clip(img * a + np.array([.97, .965, .95]) * (1 - a), 0, 1), np.maximum(e, s)])
