"""Procedural paper, ink, halftone, torn edges, dust, clouds. No downloaded textures needed; drop your own scans in
assets/textures/<name>.jpg and paper(kind=<name>) uses them instead."""
from __future__ import annotations
import cv2
import numpy as np
import skia
from .core import ROOT, blur, cached, clamp, cover, hsh, load_image, render_rgba, rgb, smooth, surface


def rng(*seed):
    return np.random.default_rng(int(hsh(*seed) * 2 ** 32))


def noise(w, h, cell, seed=0, octaves=3, gain=.5, stretch=(1, 1)):
    """Smooth value noise, 0..1, mean about .5. cell = size of the largest blobs in px."""
    r, out, amp, tot = rng("noise", seed, w, h, cell), np.zeros((h, w), np.float32), 1.0, 0.0
    for _ in range(octaves):
        cw, ch = max(2, int(w / (cell * stretch[0])) + 3), max(2, int(h / (cell * stretch[1])) + 3)
        g = r.random((ch, cw), np.float32)
        out += cv2.resize(g, (w, h), interpolation=cv2.INTER_CUBIC) * amp
        tot += amp
        amp *= gain
        cell = max(1.01, cell / 2)
    return np.clip(out / tot, 0, 1)


def grain(w, h, seed=0, s=.0):
    g = rng("grain", seed).normal(0, 1, (h, w)).astype(np.float32)
    if s:
        g = blur(g, s)
        g /= g.std() + 1e-6
    return g


def fibres(w, h, n, seed=0, length=26, width=.8):
    """Fine curved paper fibres as a 0..1 mask."""
    r = rng("fib", seed)

    def d(c):
        p = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeCap=skia.Paint.kRound_Cap)
        for _ in range(n):
            x, y, a, L = r.random() * w, r.random() * h, r.random() * 6.283, length * (.4 + r.random())
            b = a + r.normal(0, .7)
            path = skia.Path()
            path.moveTo(x, y)
            path.quadTo(x + np.cos(a) * L / 2, y + np.sin(a) * L / 2, x + np.cos(a) * L / 2 + np.cos(b) * L / 2, y + np.sin(a) * L / 2 + np.sin(b) * L / 2)
            p.setStrokeWidth(width * (.5 + r.random()))
            p.setColor(skia.ColorSetARGB(int(60 + 160 * r.random()), 255, 255, 255))
            c.drawPath(path, p)
    return render_rgba(w, h, d)[..., 3]


def creases(w, h, seed=0, n=3, strength=.05):
    """Soft fold lines: one side catches light, the other falls into shade."""
    r, out = rng("crease", seed), np.zeros((h, w), np.float32)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    for i in range(n):
        a = r.choice([0, np.pi / 2]) + r.normal(0, .02)
        px, py = w * (.2 + .6 * r.random()), h * (.2 + .6 * r.random())
        d = (xx - px) * np.sin(a) - (yy - py) * np.cos(a) + (noise(w, h, 90, (seed, i)) - .5) * 7
        out += strength * (np.exp(-(d / 2.2) ** 2) * .9 - np.exp(-((d - 5) / 5) ** 2) * .8 + np.sign(d) * .12 * np.exp(-np.abs(d) / (w * .12)))
    return out


PAPERS = {  # base colour, blotch, grain, fibre strength
    "newsprint": ("#dcd8ce", .050, .020, .06),
    "white": ("#eeece6", .022, .010, .035),
    "cream": ("#ece4d2", .040, .014, .05),
    "aged": ("#ddcba4", .085, .020, .07),
    "kraft": ("#b8946a", .070, .034, .16),
    "black": ("#17171a", .020, .014, .035),
    "slate": ("#2b3138", .035, .016, .04),
    "ez": ("#f1ebdd", .028, .012, .045),
    "night": ("#0f1114", .014, .010, .02),
}


def paper(w, h, kind="newsprint", seed=0, creased=None, show_through=None):
    """RGB float paper sheet."""
    w, h = int(w), int(h)
    f = next((p for e in ("jpg", "png", "webp") if (p := ROOT / "assets" / "textures" / f"{kind}.{e}").exists()), None)

    def make():
        if f:
            return cover(load_image(f)[..., :3], w, h)
        base, bl, gr, fb = PAPERS[kind]
        b = np.array(rgb(base), np.float32) / 255
        L = (noise(w, h, 420, (seed, 1), 4) - .5) * 2 * bl
        L += (noise(w, h, 14, (seed, 2), 3) - .5) * 2 * bl * .8
        L += grain(w, h, (seed, 3), .7) * gr
        n = int(w * h / 1500)
        L += (fibres(w, h, n, (seed, 4)) - fibres(w, h, n, (seed, 5))) * fb
        if creased or (creased is None and kind in ("aged",)):
            L += creases(w, h, seed, creased or 2)
        img = b[None, None] + L[..., None] * np.array([1, .98, .93], np.float32)
        if kind in ("newsprint", "aged"):  # stray specks of ink
            sp = smooth(noise(w, h, 5, (seed, 6), 1), .972, .995) * .30 * smooth(noise(w, h, 220, (seed, 7), 2), .45, .75)
            img *= 1 - sp[..., None]
        if show_through or (show_through is None and kind == "newsprint"):
            img *= 1 - (ghost_print(w, h, seed) * .085)[..., None]
        return img
    return cached(("paper5", w, h, kind, seed, creased, show_through, f.stat().st_mtime if f else 0), make)


def ghost_print(w, h, seed=0):
    """The other side of the page: mirrored columns of unreadable type showing faintly through."""
    r = rng("ghost", seed)

    def d(c):
        p = skia.Paint(AntiAlias=True, Color=skia.ColorWHITE)
        cw, x = w / max(3, round(w / 420)), 0
        while x < w:
            y = -r.random() * 60
            while y < h:
                if r.random() < .05:
                    hh = 70 + r.random() * 220
                    p.setAlphaf(.55)
                    c.drawRect(skia.Rect.MakeXYWH(x + 14, y + 14, cw - 28, hh), p)
                    y += hh + 34
                    continue
                big = r.random() < .05
                sz = 26 if big else 7.5
                xx = x + 14
                end = x + cw - (14 if r.random() < .85 else cw * r.random() * .7)
                p.setAlphaf(.9 if big else .75)
                while xx < end:
                    ww = min(sz * (1 + r.random() * 4), end - xx)
                    c.drawRect(skia.Rect.MakeXYWH(xx, y, ww, sz), p)
                    xx += ww + sz * .7
                y += sz * 2.1
            x += cw
    m = render_rgba(w, h, d)[..., 3][:, ::-1]
    return blur(m.astype(np.float32), 2.4) * (.55 + .9 * noise(w, h, 300, (seed, 9), 2))


def halftone(gray, dot=6, angle=45, soft=.9):
    """Screen a grayscale picture into printed dots: returns ink coverage 0..1 (1 = ink)."""
    h, w = gray.shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    a = np.deg2rad(angle)
    u, v = (xx * np.cos(a) + yy * np.sin(a)) * 2 * np.pi / dot, (-xx * np.sin(a) + yy * np.cos(a)) * 2 * np.pi / dot
    s = (np.cos(u) + np.cos(v)) / 4 + .5
    g = blur(gray.astype(np.float32), dot * .28)
    e = soft * .5 / max(dot / 6, .6) * .5
    return smooth(s - g, -e, e)


def tone(gray, black=.03, white=.97, gamma=1.0, contrast=1.0):
    """Auto levels then contrast: archive scans are usually flat."""
    lo, hi = np.quantile(gray, black), np.quantile(gray, white)
    g = np.clip((gray - lo) / max(hi - lo, 1e-3), 0, 1) ** gamma
    if contrast != 1:
        g = np.clip(.5 + (g - .5) * contrast, 0, 1)
    return g


def torn_mask(w, h, seed=0, rough=5.0, sides="tb", inset=8):
    """Alpha of a torn sheet and its white torn lip. sides: any of t b l r."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)

    def edge(n, k):
        lo = noise(n, 1, 90, (seed, k, 1), 3)[0] - .5
        hi = noise(n, 1, 7, (seed, k, 2), 2)[0] - .5
        return inset + lo * rough * 3 + hi * rough * 1.3
    inf = np.full((h, w), 1e3, np.float32)
    d = inf.copy()
    if "t" in sides:
        d = np.minimum(d, yy - edge(w, 1)[None])
    if "b" in sides:
        d = np.minimum(d, (h - 1 - yy) - edge(w, 2)[None])
    if "l" in sides:
        d = np.minimum(d, xx - edge(h, 3)[:, None])
    if "r" in sides:
        d = np.minimum(d, (w - 1 - xx) - edge(h, 4)[:, None])
    a = smooth(d, -.7, .7)
    lipw = 2.5 + 5 * noise(w, h, 40, (seed, 7), 2)
    lip = a * (1 - smooth(d, lipw * .6, lipw)) if d.min() < 900 else np.zeros_like(d)
    return a, lip


def clouds(w, h, seed=0, cell=520, lo=.42, hi=.72):
    """Billowy cloud alpha for skies, map weather and the cloud wipe."""
    def make():
        n = noise(w, h, cell, (seed, 1), 7, .56)
        wx, wy = noise(w, h, cell * .6, (seed, 2), 3) - .5, noise(w, h, cell * .6, (seed, 3), 3) - .5
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        n = cv2.remap(n, xx + wx * cell * .2, yy + wy * cell * .2, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        n = (n - n.min()) / (n.max() - n.min())
        return smooth(n, lo, hi)
    return cached(("clouds2", w, h, seed, cell, lo, hi), make)


def scratches(w, h, seed=0, n=26, vertical=False):
    """Hairline scratches and scuffs as a 0..1 mask."""
    r = rng("scr", seed)

    def d(c):
        p = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style)
        for _ in range(n):
            x, y, L = r.random() * w, r.random() * h, h * (.05 + .5 * r.random() ** 2)
            a = np.pi / 2 + r.normal(0, .02) if vertical else r.random() * 6.283
            path = skia.Path()
            path.moveTo(x, y)
            for k in range(1, 9):
                x += np.cos(a) * L / 8 + r.normal(0, 1.2)
                y += np.sin(a) * L / 8 + r.normal(0, 1.2)
                path.lineTo(x, y)
            p.setStrokeWidth(.5 + r.random() ** 3 * 2)
            p.setColor(skia.ColorSetARGB(int(40 + 150 * r.random()), 255, 255, 255))
            c.drawPath(path, p)
    m = render_rgba(w, h, d)[..., 3]
    return m * smooth(noise(w, h, 60, (seed, 8), 2), .35, .6)


def dust(w, h, seed=0, n=40):
    """Specks and hairs for one film frame."""
    r = rng("dust", seed)

    def d(c):
        p = skia.Paint(AntiAlias=True, Color=skia.ColorWHITE)
        for _ in range(n):
            x, y = r.random() * w, r.random() * h
            if r.random() < .12:
                p.setStyle(skia.Paint.kStroke_Style)
                p.setStrokeWidth(1 + r.random())
                path = skia.Path()
                path.moveTo(x, y)
                path.cubicTo(*(v + r.normal(0, 34) for v in (x, y, x, y, x, y)))
                c.drawPath(path, p)
            else:
                p.setStyle(skia.Paint.kFill_Style)
                s = .6 + r.random() ** 4 * 5
                c.drawOval(skia.Rect.MakeXYWH(x, y, s * (1 + r.random()), s), p)
    return render_rgba(w, h, d)[..., 3]


def vignette(w, h, strength=.55, inner=.45, power=2.2):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2) / np.sqrt(2)
    return 1 - strength * np.clip((d - inner) / (1 - inner), 0, 1) ** power


def table(w, h, kind="grid", seed=0):
    """What the paper lies on: 'grid' (cutting-mat grid on grey), 'cork', 'felt' (grey-green board), 'cloth' (black), 'desk' (dark), or any paper kind."""
    def make():
        if kind == "grid":
            img = paper(w, h, "white", seed + 11, show_through=False) * np.array([.80, .83, .80], np.float32)

            def d(c):
                p = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style)
                g = max(24, round(w / 46))
                for i, x in enumerate(range(0, w, g)):
                    p.setStrokeWidth(2.2 if i % 5 == 0 else 1)
                    p.setColor(skia.ColorSetARGB(150 if i % 5 == 0 else 95, 255, 255, 255))
                    c.drawLine(x, 0, x, h, p)
                for i, y in enumerate(range(0, h, g)):
                    p.setStrokeWidth(2.2 if i % 5 == 0 else 1)
                    p.setColor(skia.ColorSetARGB(150 if i % 5 == 0 else 95, 255, 255, 255))
                    c.drawLine(0, y, w, y, p)
            m = blur(render_rgba(w, h, d)[..., 3], .6) * (.55 + .6 * noise(w, h, 80, (seed, 3), 2))
            return img * (1 - m[..., None]) + np.array([.30, .46, .38], np.float32) * m[..., None]
        if kind == "cork":
            n = noise(w, h, 9, (seed, 1), 3)
            img = np.array([.72, .53, .34], np.float32) * (.72 + .55 * n)[..., None]
            sp = smooth(noise(w, h, 13, (seed, 2), 1), .78, .86)
            return img * (1 - sp * .5)[..., None]
        if kind in ("felt", "cloth"):  # the grey-green board of a reading room, or black backing cloth
            yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
            j = noise(w, h, 7, (seed, 1), 2) - .5
            wv = np.sin(xx * 2.1 + j * 3) * .5 + np.sin(yy * 2.1 + j * 3) * .5
            n = noise(w, h, 300, (seed, 2), 4)
            base = np.array([.235, .262, .245] if kind == "felt" else [.085, .085, .09], np.float32)
            img = base * (.78 + .44 * n + .07 * wv + .22 * j)[..., None]
            fb = fibres(w, h, int(w * h / 5200), (seed, 3), 20, .7)
            return img + (fb * .10 + grain(w, h, seed, .5) * .012)[..., None]
        if kind == "desk":
            n = noise(w, h, 60, (seed, 1), 5, stretch=(9, .35))
            return np.array([.15, .125, .11], np.float32) * (.6 + .8 * n)[..., None] + grain(w, h, seed, .6)[..., None] * .008
        return paper(w, h, kind, seed + 5)
    return cached(("table2", w, h, kind, seed), make)
