"""Paper scenes: headline, document, newspaper, photo stack, chapter card."""
from __future__ import annotations
import math
import cv2
import numpy as np
import skia
from . import marks as M
from . import textures as T
from . import type as Y
from .core import Camera, LINEAR, clamp, cover, ease, fit_width, hsh, lerp, load_image, lum, paint, prog, put, render_rgba, rgb, smooth, step, to_skia
from .stage import FPS, H, SAFE, W, Scene, StoryError

INK = "#000000"


class Sheet:
    """A physical sheet: baked image + layout + where it lies. Marks and camera targets use its own coordinates."""

    def __init__(self, w, h, img, unit, lay=None, x=0., y=0., rot=0., persp=(0., 0.)):
        self.w, self.h, self.unit, self.lay, self.img = w, h, unit, lay, img
        self.x, self.y, self.rot, self.persp = x, y, rot, persp

    def matrix(self, dx=0., dy=0., drot=0., s=1.):
        m = skia.Matrix.Translate(self.x + dx, self.y + dy)
        m.preConcat(skia.Matrix.MakeAll(1, 0, 0, 0, 1, 0, self.persp[0], self.persp[1], 1))
        m.preConcat(skia.Matrix.RotateDeg(self.rot + drot))
        m.preScale(s, s)
        m.preTranslate(-self.w / 2, -self.h / 2)
        return m

    def world(self, boxes):
        m, out = self.matrix(), []
        for x0, y0, x1, y1 in boxes:
            r = m.mapRect(skia.Rect.MakeLTRB(x0, y0, x1, y1))
            out.append((r.left(), r.top(), r.right(), r.bottom()))
        return out

    def find(self, phrase):
        return self.lay.find(phrase)

    def draw(self, c, margin=0):
        c.drawImageRect(self.img, skia.Rect.MakeLTRB(-margin, -margin, self.w + margin, self.h + margin), LINEAR)


def greek(lay_w, text_h, size, seed, unit, mn=False, lead=1.28, face="serif"):
    """Out-of-focus body copy. It reads as print from afar and never pretends to be a quote."""
    ab = "аэоөуүинлгхрсдтбмшйчзяе" if mn else "etaoinshrdlucmfwypvbgk"
    r = T.rng("greek", seed)

    def d(c):
        c.scale(unit, unit)
        y = size
        p = skia.Paint(AntiAlias=True, Color=skia.ColorWHITE)
        while y < text_h:
            x, end = (size if r.random() < .16 else 0), lay_w * (1 if r.random() < .84 else r.uniform(.3, .8))
            while x < end:
                w = "".join(ab[int(i)] for i in r.integers(0, len(ab), r.integers(2, 10)))
                x += Y.draw_text(c, w, x, y, face, size, p) + size * .3 if x + size * len(w) * .46 < end + size else 1e4
            y += size * lead
    m = render_rgba(int(lay_w * unit), int(text_h * unit), d)[..., 3]
    return cv2.GaussianBlur(m, (0, 0), size * .16 * unit) * .95


def finish_sheet(img, unit, seed, th, fold=True, tear="", edge=True, opacity=1.0, margin=30, specks=.75):
    """Ink specks, folded corner, dark cut edge, shadow. Returns RGBA with a margin for the shadow."""
    h, w = img.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    sp = smooth(T.noise(w, h, 3.0 * unit, (seed, 31), 1), .988, .998) * smooth(T.noise(w, h, 260 * unit, (seed, 32), 2), .50, .70) * .8
    img = img * (1 - (0 if th["name"] == "ez" else specks * .55) * sp[..., None])
    a = np.ones((h, w), np.float32)
    if tear:
        a, lip = T.torn_mask(w, h, seed, 4.5 * unit, tear, 5 * unit)
        img = img * (1 - lip[..., None]) + np.array([.97, .965, .95]) * lip[..., None]
    elif edge:  # the cut edge of a sheet catches a thin dark line
        d = np.minimum.reduce([xx, yy, w - 1 - xx, h - 1 - yy])
        img = img * (1 - .34 * np.exp(-d / (1.3 * unit)))[..., None] * (1 - .05 * np.exp(-d / (26 * unit)))[..., None]
    if fold:  # top-right corner turned over
        s = (62 + 26 * hsh(seed, "f")) * unit
        a = np.where((xx > w - s) & (yy < s) & ((xx - (w - s)) > yy), 0, a)
        tri = (xx > w - s) & (yy < s) & ((xx - (w - s)) <= yy)
        g = np.clip((yy - (xx - (w - s))) / s, 0, 1)
        img = np.where(tri[..., None], (np.array([.80, .79, .76]) + .16 * g[..., None]), img)
        dd = np.maximum(yy - s, (w - s) - xx)
        near = (xx > w - s * 1.6) & (yy < s * 1.6) & ~tri & (a > 0)
        img = np.where(near[..., None], img * (1 - .30 * np.exp(-np.clip(dd, 0, None) / (7 * unit)))[..., None], img)
    m = int(margin * unit)
    out = np.zeros((h + 2 * m, w + 2 * m, 4), np.float32)
    out[m:-m, m:-m, :3], out[m:-m, m:-m, 3] = np.clip(img, 0, 1), cv2.GaussianBlur(a.astype(np.float32), (0, 0), .5) * opacity
    return out


def pdf_page(path, n, w):
    """Render one page of a real PDF and recover its word positions, so phrases on it can be marked."""
    import pypdfium2 as P
    doc = P.PdfDocument(str(path))
    if not 1 <= n <= len(doc):
        raise StoryError(f"{path} has {len(doc)} pages; page {n} does not exist")
    pg = doc[n - 1]
    pw, ph = pg.get_size()
    k = w / pw
    img = np.asarray(pg.render(scale=k * 2.2).to_pil().convert("RGB")).astype(np.float32) / 255
    tp, lay = pg.get_textpage(), Y.Layout()
    word, bb = "", None

    def flush():
        nonlocal word, bb
        if word.strip():
            lay.words.append(Y.Word(word, bb[0] * k, (ph - bb[1]) * k, (bb[2] - bb[0]) * k, max((bb[3] - bb[1]) * k * 1.15, 6), "serif", INK))
        word, bb = "", None
    for i in range(tp.count_chars()):
        ch = tp.get_text_range(i, 1)
        if not ch.strip():
            flush()
            continue
        l, b, r, t = tp.get_charbox(i)
        if bb and (abs(b - bb[1]) > (t - b) * 1.2 or l - bb[2] > (t - b) * .6):
            flush()
        word += ch
        bb = (l, b, r, t) if bb is None else (min(bb[0], l), min(bb[1], b), max(bb[2], r), max(bb[3], t))
    flush()
    return img, w, ph * k, lay


class PageScene(Scene):
    """Shared by document and newspaper: table, sheets under it, the page, marks, a camera that goes to the proof."""
    corner, U = .75, 2.2

    def place(self, sheet, table, under=2):
        self.page = sheet
        self.tab = to_skia(T.table(int(W * 1.5), int(H * 1.6), table, self.seed % 50))
        self.under = []
        r = T.rng("under", self.seed)
        for i in range(under):
            w, h = int(sheet.w), int(sheet.h)
            im = T.paper(w, h, "white" if self.th["name"] == "vox" else "ez", 60 + i) * .95
            g = greek(w * .8, h * .84, 21, (self.seed, i), 1)
            im[int(h * .08):int(h * .08) + g.shape[0], int(w * .1):int(w * .1) + g.shape[1]] *= (1 - g * .55)[..., None]
            o = finish_sheet(im, 1, (self.seed, i, "u"), self.th, fold=False)
            self.under.append((self.lift(o, 1, 9), r.uniform(-60, 60), r.uniform(-34, 34), r.uniform(2, 5.5) * (-1 if i % 2 else 1)))
        if not self.arrive:
            self.sfx(.02, "paper", .55, .9, -.2)
            self.sfx(.34, "thud", .2, .35)
        start = float(self.s.get("mark_start", 1.5))
        self.plan_marks(self.boxes, self.U, start)
        self.route()

    def boxes(self, phrase):
        return self.page.find(phrase)

    def route(self):
        """Wide first so the viewer sees what the thing is, then in to the first mark, on to the next."""
        p, z0 = self.page, self.s.get("wide", self.wide)
        keys = [(0, *self.start_view(), z0, 0)]
        last = None
        for (k, t0), m in zip(self.marks, [m for m in self.s.get("marks", []) for _ in range(self._n(m))]):
            if m is last or m.get("stay"):
                continue
            last = m
            b = p.world(self.mark_boxes(m, self.page.find))
            cx, cy, z = self.frame_box(b, m.get("zoom"), 1.9)
            z = max(z, z0)
            x0, x1, hw = min(q[0] for q in b), max(q[2] for q in b), W / 2 / z - 130 / z
            if x1 - x0 < 2 * hw:  # stay as near the middle of the page as the marked words allow
                cx = clamp(p.x, x1 - hw, x0 + hw)
            a = max(keys[-1][0] + .15, t0 - 1.0)
            keys += [(a, *keys[-1][1:]), (max(a + .5, t0 - .08), cx, cy + 18 / z, z, -p.rot * .55)]
            if a > .1:
                self.sfx(a + .12, "whoosh", max(.5, t0 - a), .28)
        self.cam = Camera(W, H, keys, self.drift, seed=self.seed % 7)

    def _n(self, m):
        return 1 if m["kind"] in ("arrow", "circle") else len(self.mark_boxes(m, self.page.find))

    def draw(self, c, t):
        c.clear(skia.ColorBLACK)
        self.cam.apply(c, t)
        put(c, self.tab, W / 2, H / 2, 1.18)
        q = step(t)
        for i, (im, dx, dy, r) in enumerate(self.under):
            put(c, im, self.page.x + dx, self.page.y + dy, 1, self.page.rot + r)
        k = 1 if self.arrive else prog(q, 0, .46, "out")  # the sheet slides in on twos and settles
        c.save()
        c.concat(self.page.matrix((1 - k) * 150, (1 - k) * 760, (1 - k) * 7))
        self.page.draw(c, self.M)
        self.draw_marks(c, t)
        c.restore()


class Document(PageScene):
    """spec: org, title, meta, body [paragraphs], marks, table; or pdf + page; or image."""
    wide, M = .86, 30

    def build(self):
        s, U, w = self.s, self.U, 1000
        kind = "white" if self.th["name"] == "vox" else "ez"
        if s.get("pdf") or s.get("image"):
            if s.get("pdf"):
                raw, w, h, L = pdf_page(self.show["dir"] / s["pdf"], int(s.get("page", 1)), w)
            else:
                raw = self.pic(s)[..., :3]
                h, L = raw.shape[0] / raw.shape[1] * w, Y.Layout()
            self.boxdim = (w, h)
            h = min(h, 1500)
            raw = fit_width(raw, int(w * U))[:int(h * U)]
            base = T.paper(raw.shape[1], raw.shape[0], kind, self.seed % 9)
            g = lum(raw)
            cov = np.clip((.96 - g) / .9, 0, 1)
            sat = raw.max(2) - raw.min(2)
            img = Y.printed(cov, base, np.where(sat[..., None] > .12, raw, .02).astype(np.float32), self.seed, U, rough=.5)
            h = raw.shape[0] / U
        else:
            L, m, h = Y.Layout(), 112, 1300
            cw, y = w - 2 * m, 96.0
            if s.get("org"):
                y = L.para(s["org"].upper(), m, y, cw, self.th["bodyb"], 19, INK, track=.12) + 12
                L.rule(m, y, cw, 2.4)
                y += 34
            y = L.para(s["title"], m, y, Y.snug(s["title"], self.th["bodyb"], s.get("title_size", 46), cw), self.th["bodyb"], s.get("title_size", 46), INK, 1.12) + 14
            if s.get("meta"):
                y = L.para(s["meta"], m, y, cw, "serif-i" if self.th["name"] == "vox" else "sans", 21, "#2b2b2b") + 16
            L.rule(m, y, cw, 1)
            y += 30
            size = s.get("size", 25)
            for p in s["body"]:
                y = L.para(p, m, y, cw, self.th["body"], size, INK, 1.42) + size * .75
            if y > h - 60:
                raise Y.FitError(f"{s['id']}: the document runs {y - h + 60:.0f} px past the page. Cut the body or lower 'size'")
            base = T.paper(int(w * U), int(h * U), kind, self.seed % 9)
            img = Y.print_layout(L, base, U, self.seed)
            if h - 120 - y > 80:
                g = greek(cw, h - 120 - y, size, self.seed, U, self.show["lang"] == "mn", 1.42)
                yy, xx = int(y * U), int(m * U)
                img[yy:yy + g.shape[0], xx:xx + g.shape[1]] *= (1 - g * .8)[..., None]
        o = finish_sheet(img, U, self.seed, self.th, opacity=.965, margin=self.M)  # opacity: real paper is never perfectly solid
        rot = s.get("tilt", (-1 if hsh(self.seed) < .5 else 1) * (1.2 + 1.4 * hsh(self.seed, 1)))
        self.wide = .80
        self.place(Sheet(w, h, self.lift(o, U, 12), U, L, W / 2, H / 2 + 150, rot), s.get("table", self.th["table"]), s.get("stack", 2))

    def start_view(self):
        return W / 2, self.page.y - self.page.h / 2 + 560


class Newspaper(PageScene):
    """spec: masthead, date, headline, deck, body [paragraphs], photo, caption, marks."""
    wide, M, U = 1.0, 30, 2.0

    def build(self):
        s, U, w, h = self.s, self.U, 1560, 1560
        L, m, mn = Y.Layout(), 56, self.show["lang"] == "mn"
        cw = w - 2 * m
        mast = s.get("masthead", "Өдрийн тойм" if mn else "The Daily Record")
        mf = "black" if all(ord(ch) < 0x250 for ch in mast) else "mast"
        size, _ = Y.fit(mast, mf, cw * .8, 130, 118 if mf == "black" else 104)
        y = L.para(mast, m, 52, cw, mf, size, INK, 1, "center") + 6
        L.rule(m, y, cw, 4)
        L.para(s.get("date", ""), m, y + 13, cw, "serif", 22, INK)
        L.para(s.get("edition", ""), m, y + 13, cw, "serif", 22, INK, align="right")
        L.rule(m, y + 40, cw, 1.6)
        y += 62
        hs, _ = Y.fit(s["headline"], self.th["head"], cw, 250, s.get("headline_size", 112), 48, 1.04)
        al = s.get("align", "left")
        hw = Y.snug(s["headline"], self.th["head"], hs, cw)
        y = L.para(s["headline"], m if al == "left" else m + (cw - hw) / 2, y, hw, self.th["head"], hs, INK, 1.04, al) + 10
        if s.get("deck"):
            y = L.para(s["deck"], m, y, cw * .86, self.th["body"], 33, INK, 1.22) + 10
        L.rule(m, y, cw, 1.4)
        top = y + 22
        n, gut = 5, 26
        colw = (cw - gut * (n - 1)) / n
        cx = lambda i: m + i * (colw + gut)
        photo, blocks = None, []
        if s.get("photo"):
            pw = colw * 3 + gut * 2
            ph = pw * float(s.get("photo_ratio", .62))
            photo = (cx(2), top, pw, ph)
            yb = L.para(s.get("caption", ""), cx(2), top + ph + 12, pw, "serif-i" if self.th["name"] == "vox" else "sans", 19, INK) if s.get("caption") else top + ph
            blocks = [(0, top), (1, top)] + [(i, yb + 20) for i in (2, 3, 4)]
        else:
            blocks = [(i, top) for i in range(n)]
        words = [p.split() for p in s.get("body", [])]
        fs, lead, k = 21, 1.30, 0
        flat = " \n ".join(" ".join(p) for p in words).split(" ")
        rest = []
        for i, y0 in blocks:  # pour the real text, then out-of-focus print
            y1, take = y0, 0
            while k < len(flat):
                hi = min(len(flat), k + 14)
                chunk = " ".join(flat[k:hi]).strip("\n ")
                break_at = " ".join(flat[k:hi]).find("\n")
                if break_at > 0:
                    chunk = " ".join(flat[k:hi])[:break_at].strip()
                    hi = k + len(chunk.split()) + 1
                if len(Y.wrap(chunk, self.th["body"], fs, colw)) * fs * lead + y1 > h - 50:
                    break
                y1 = L.para(chunk, cx(i), y1, colw, self.th["body"], fs, INK, lead, "justify" if break_at <= 0 and hi < len(flat) else "left")
                y1 = y1 if break_at <= 0 else y1 + 8
                k = hi
            rest.append((cx(i), y1 + (6 if y1 > y0 else 0)))
        base = T.paper(int(w * U), int(h * U), "newsprint" if self.th["name"] == "vox" else "ez", self.seed % 9)
        if photo:
            x, yy, pw, ph = (int(v * U) for v in photo)
            g = T.tone(lum(cover(self.pic(s, "photo", "photo_crop")[..., :3], pw, ph, s.get("focus", (.5, .5)))), gamma=.9)
            ink = T.halftone(g, 5.2 * U, 45)
            base[yy:yy + ph, x:x + pw] = Y.printed(ink, base[yy:yy + ph, x:x + pw], None, self.seed, U, rough=.3, soft=.4, wear=.15)
        img = Y.print_layout(L, base, U, self.seed)
        for i, (x, y0) in enumerate(rest):
            if h - 40 - y0 > 50:
                g = greek(colw, h - 40 - y0, fs, (self.seed, i), U, mn, lead)
                a, b = int(y0 * U), int(x * U)
                img[a:a + g.shape[0], b:b + g.shape[1]] *= (1 - g * .85)[..., None]
        for i in range(1, n):  # column rules, not across the photo
            if photo and i > 2:
                continue
            xx = int((cx(i) - gut / 2) * U)
            img[int(top * U):-int(40 * U), xx:xx + int(1.2 * U)] *= .55
        o = finish_sheet(img, U, self.seed, self.th, fold=False, tear="b", edge=True, margin=self.M)
        self.place(Sheet(w, h, self.lift(o, U, 12), U, L, W / 2, H / 2 + 330, s.get("tilt", -1.4), (0, s.get("persp", -.00005))),
                   s.get("table", "desk" if self.th["name"] == "vox" else "night"), s.get("stack", 1))

    def start_view(self):
        return W / 2, self.page.y - self.page.h / 2 + 510


class Headline(Scene):
    """The claim in print, words landing as they are spoken. spec: text, sub, kicker, marks, paper, reveal."""
    corner, U = .55, 2.0
    left, measure, big, edge = 210, 1500, 168, 1e9

    def build(self):
        s, U, ez = self.s, self.U, self.th["name"] == "ez"
        OX, OY = 200, 130  # plate overscan
        pw, ph = W + 2 * OX, H + 2 * OY
        L = Y.Layout()
        x, mw = self.left, s.get("measure", self.measure)
        big = s.get("size", self.big)
        size, lines = Y.fit(s["text"], self.th["head"], mw, 560, big, 64, 1.08)
        hh = len(lines) * size * 1.08
        subl = Y.wrap(s["sub"], self.th["body"], 46, 1180) if s.get("sub") else []
        subw = Y.snug(s["sub"], self.th["body"], 46, 1180) if s.get("sub") else 0
        tot = (58 if s.get("kicker") else 0) + hh + (30 + len(subl) * 46 * 1.3 if subl else 0)
        y = max(120, (H - tot) / 2 - 14)
        al = s.get("align", "left")
        if al == "center":
            x = (W - mw) / 2
        if s.get("kicker"):
            y = L.para(s["kicker"].upper(), x, y, mw, "cond" if not ez else "sans-blk", 34, "#c0261c" if not ez else "#5b544a", align=al, track=.06) + 16
        self.n0 = len(L.words)
        hw = Y.snug(s["text"], self.th["head"], size, mw)
        y = L.para(s["text"], x if al == "left" else x + (mw - hw) / 2, y, hw, self.th["head"], size, INK, 1.08, al) + size * .16 + 22
        self.n1 = len(L.words)
        if subl:
            L.para(s["sub"], x if al != "center" else x + (mw - subw) / 2, y, subw, self.th["body"], 46, INK if not ez else "#5b544a", 1.3, al)
        self.lay = L
        if ez:  # the fixed EZ paper card, sized from measured text, over the night ground
            x0, x1 = min(q.x for q in L.words) - 90, max(q.x + q.w for q in L.words) + 90
            y0, y1 = min(q.y - q.size for q in L.words) - 60, max(q.y for q in L.words) + 90
            cw_, ch = int(x1 - x0), int(y1 - y0)
            card = T.paper(int(cw_ * U), int(ch * U), "ez", 3)
            L2 = Y.Layout([Y.Word(q.text, q.x - x0, q.y - y0, q.w, q.size, q.font, q.color, q.track) for q in L.words])
            img = Y.print_layout(L2, card, U, self.seed, rough=.5, wear=.1)
            o = finish_sheet(img, U, self.seed, self.th, fold=False, tear="tb", margin=40)
            self.card, self.cpos = self.lift(o, U, 16), ((x0 + x1) / 2, (y0 + y1) / 2)
            self.bg = to_skia(T.table(pw, ph, "night", 4))
            self.tw = [0] * len(L.words)
            self.sfx(0, "paper", .5)
        else:
            base = T.paper(int(pw * U), int(ph * U), s.get("paper", self.th["ground"]), self.seed % 11)
            dark = s.get("paper") in ("black", "slate")
            if dark:
                for q in L.words:
                    q.color = "#ece8dc" if q.color == INK else q.color
            LL = Y.Layout([Y.Word(q.text, q.x + OX, q.y + OY, q.w, q.size, q.font, q.color, q.track) for q in L.words])
            img = Y.print_layout(LL, base, U, self.seed)
            self.blank, self.full, self.card = to_skia(base), to_skia(img), None
            self.org = (OX, OY)
            self._schedule()
        self.plan_marks(L.find, U, start=(max(self.tw) if self.tw else 0) + .35)
        b = L.find(s["marks"][0]["on"]) if s.get("marks") and "on" in s["marks"][0] else None
        z1, keys = s.get("push", 1.06), [(0, W / 2, H / 2, 1.0, 0)]
        if self.card is not None:  # the EZ card stays whole: at least 40 px from every edge, however close the camera goes
            (kx, ky), kw, kh = self.cpos, cw_ / 2, ch / 2
            room = min((W / 2 - 40) / (abs(kx - W / 2) + kw), (H / 2 - 40) / (abs(ky - H / 2) + kh))
            keys.append((self.dur, W / 2, H / 2, clamp(room, 1, z1), 0))
        elif b:
            t0 = self.marks[0][1]
            cx, cy, _ = self.frame_box(b)
            tx0, tx1 = min([self.edge] + [q.x for q in L.words]), max(q.x + q.w for q in L.words)
            ty0, ty1 = min(q.y - q.size * .8 for q in L.words), max(q.y + q.size * .25 for q in L.words)
            m = 112  # the camera leans towards the marked words, but every word stays in the frame
            z = max(1.0, min(z1 + .09, (W - 2 * m) / (tx1 - tx0), (H - 2 * m) / (ty1 - ty0)))
            hold = lambda want, lo, hi, full: clamp(want, hi + m / z - full / 2 / z, lo - m / z + full / 2 / z)
            keys += [(max(.1, t0 - .7), W / 2, H / 2, 1.012, 0), (t0 + .25, hold(lerp(W / 2, cx, .35), tx0, tx1, W), hold(lerp(H / 2, cy, .35), ty0, ty1, H), z, -.5)]
        self.cam = Camera(W, H, keys, self.drift, seed=self.seed % 7)

    def _schedule(self):
        ws, say = self.lay.words, self.s.get("say")
        n = max(self.n1 - self.n0, 1)
        span = clamp(self.dur * .42, .5, 2.6)
        if self.s.get("reveal") == "none":
            self.tw = [-1] * len(ws)
            return
        self.tw = []
        for i, q in enumerate(ws):
            if i < self.n0:
                t = .05
            elif i < self.n1:
                t = self.lead * .6 + span * (i - self.n0) / n
            else:
                t = self.lead * .6 + span + .18
            self.tw.append(t)
        hit = sorted(set(round(t * 12) / 12 for t in self.tw[self.n0:self.n1]))
        for t in hit[::max(1, len(hit) // 9)]:
            self.sfx(t, "tick", .05, .55)

    def draw(self, c, t):
        c.clear(skia.ColorBLACK)
        self.cam.apply(c, t)
        q = step(t)
        if self.card is not None:
            put(c, self.bg, W / 2, H / 2, 1.0)
            k = prog(q, 0, .55, "out")
            put(c, self.card, *self.cpos, lerp(1.12, 1, k) / self.U, (1 - k) * -2, clamp(k * 3))
        else:
            U = self.U
            R = skia.Rect.MakeXYWH(-self.org[0], -self.org[1], self.full.width() / U, self.full.height() / U)
            if q >= max(self.tw):
                c.drawImageRect(self.full, R, LINEAR)
            else:
                c.drawImageRect(self.blank, R, LINEAR)
                p = skia.Path()
                for w, tw in zip(self.lay.words, self.tw):
                    if q >= tw:
                        p.addRect(skia.Rect.MakeLTRB(w.x - w.size * .12, w.y - w.size * 1.0, w.x + w.w + w.size * .14, w.y + w.size * .32))
                c.save()
                c.clipPath(p)
                c.drawImageRect(self.full, R, LINEAR)
                c.restore()
        self.draw_marks(c, t)


class Photos(Scene):
    """White-bordered prints dropped on the table one by one. spec: photos [{image, caption, x, y, w, rot, focus, ratio}]."""
    corner = .6

    def build(self):
        s, U = self.s, 1.6
        ps = s["photos"]
        if not 1 <= len(ps) <= 5:
            raise StoryError(f"{s['id']}: use 1 to 5 photos")
        self.tab = to_skia(T.table(int(W * 1.3), int(H * 1.35), s.get("table", "kraft" if self.th["name"] == "vox" else "night"), 3))
        n = len(ps)
        slots = {1: [(960, 520, 1080, -1.5)], 2: [(610, 510, 860, -3), (1320, 560, 860, 2.4)], 3: [(500, 470, 720, -4), (1420, 480, 720, 3), (960, 640, 760, -1)],
                 4: [(530, 266, 604, -3), (1390, 260, 604, 2.4), (550, 716, 604, 2), (1400, 722, 604, -2.6)],
                 5: [(420, 262, 560, -4), (1500, 256, 560, 3), (430, 712, 560, 2.5), (1500, 716, 560, -3), (960, 500, 680, -1)]}[n]
        self.items = []
        gap = min(1.0, (self.dur - 1.4) / max(n, 1))
        for i, (p, sl) in enumerate(zip(ps, slots)):
            x, y, w, r = p.get("x", sl[0]), p.get("y", sl[1]), p.get("w", sl[2]), p.get("rot", sl[3])
            img = cover(self.pic(p)[..., :3], int((w - 44) * U), int((w - 44) * p.get("ratio", .68 if n < 4 else .6) * U), p.get("focus", (.5, .5)))
            img = self.print_photo(img, p.get("color", False), U, i)
            b, foot = int(22 * U), int((22 if not p.get("caption") else 74) * U)
            fh, fw = img.shape[0] + b + foot, img.shape[1] + 2 * b
            card = T.paper(fw, fh, "white", 20 + i)
            card[b:b + img.shape[0], b:b + img.shape[1]] = img
            if p.get("caption"):
                L = Y.Layout()
                fs, _ = Y.fit(p["caption"], "hand" if self.th["name"] == "vox" else "sans-b", fw / U - 60, 50, 38, 20)
                L.para(p["caption"], 30, 0, fw / U - 60, "hand" if self.th["name"] == "vox" else "sans-b", fs, "#26262a", 1, "center")
                yb = (b + img.shape[0]) / U + (foot / U) / 2 + fs * .25
                for q in L.words:
                    q.y = yb
                card = Y.print_layout(L, card, U, self.seed, rough=.4)
            o = finish_sheet(card, U, (self.seed, i), self.th, fold=False, margin=34, specks=.16)
            t0 = p.get("at", self.cue(p.get("cue"), .1 + i * gap))
            if i == 0 and self.arrive:
                t0 = -1
            self.items.append((self.lift(o, U, 14), x, y, r, t0, U))
            if t0 >= 0:
                self.sfx(t0, "paper", .42, .8, (x - 960) / 1200)
                self.sfx(t0 + .24, "thud", .2, .32, (x - 960) / 1200)
        self.cam = Camera(W, H, [(0, W / 2, H / 2 + 10, 1.0, 0), (self.dur, W / 2, H / 2, 1.05, .6)], self.drift, "linear", self.seed % 7)

    def print_photo(self, img, color, U, i):
        h, w = img.shape[:2]
        if not color:
            g = T.tone(lum(img), gamma=.95)
            img = g[..., None] * np.array([.93, .915, .88]) + np.array([.055, .05, .048])
        img = img + T.grain(w, h, (self.seed, i), .8)[..., None] * .022
        return np.clip(img * T.vignette(w, h, .22)[..., None], 0, 1).astype(np.float32)

    def draw(self, c, t):
        c.clear(skia.ColorBLACK)
        self.cam.apply(c, t)
        put(c, self.tab, W / 2, H / 2, 1)
        q = step(t)
        for im, x, y, r, t0, U in self.items:
            if q >= t0 - 1e-6:
                k = prog(q, t0, .42, "out")
                put(c, im, x + (1 - k) * 60, y - (1 - k) * 90, lerp(1.22, 1, k) / U, r + (1 - k) * 6, clamp(k * 4 + .3))


class Chapter(Scene):
    """Chapter card: a printed timeline with a red progress line. spec: number, title, steps [names], active (0-based)."""
    corner, U = .5, 2.0

    def build(self):
        s, U = self.s, self.U
        ez = self.th["name"] == "ez"
        self.pw, self.ph = W + 300, H + 200
        base = T.paper(int(self.pw * U), int(self.ph * U), "white" if not ez else "night", 8, show_through=False)
        ink = INK if not ez else "#ECE8DE"
        L = Y.Layout()
        st, a = s.get("steps", []), int(s.get("active", 0))
        size, ls = Y.fit(s["title"], self.th["head"], 1500, 470, 220, 60, 1.06)
        yt = (420 if st else 540) + (46 if s.get("number") is not None else 0)
        y = yt - len(ls) * size * .53 + 100
        if s.get("number") is not None:
            L.para(str(s["number"]), 150 + 210, y - 128, 400, "cond" if not ez else "ez-blk", 92, "#c0261c" if not ez else "#3D5BFF")
        L.para(s["title"], 150 + 210, y, Y.snug(s["title"], self.th["head"], size, 1500), self.th["head"], size, ink, 1.06)
        self.x = []
        if st:
            x0, x1, yl = 360, 1860, 100 + 800
            self.x = [x0 + (x1 - x0) * i / max(len(st) - 1, 1) for i in range(len(st))]
            L.rule(x0, yl - 1.5, x1 - x0, 3, ink)
            cwid = min(420, (x1 - x0) / max(len(st) - 1, 1) - 24)
            for i, (nm, xx) in enumerate(zip(st, self.x)):
                L.rule(xx - 2, yl - 13, 4, 26, ink)
                al = "left" if i == 0 else "right" if i == len(st) - 1 else "center"
                L.para(nm, {"left": xx - 2, "center": xx - cwid / 2, "right": xx - cwid + 2}[al], yl + 40, cwid, "sans-b", 34, ink, 1.2, al)
            self.yl = yl
        self.img = to_skia(Y.print_layout(L, base, U, self.seed))
        self.act = a
        self.sfx(.05, "whoosh", .7, .5)
        if st:
            self.sfx(.62, "marker", .5, .7)
            self.sfx(1.12, "click", .1, .9)
        if st and a > 0:
            pts = np.stack([np.linspace(self.x[max(a - 1, 0)], self.x[a], 60), np.full(60, self.yl)], 1) - (150, 100)
            self.line = M._pen(pts, 11, self.th["pen"], self.seed, U, .5)
        else:
            self.line = None

    def draw(self, c, t):
        c.clear(skia.ColorBLACK)
        k = prog(t, 0, .55, "out5")
        c.translate((1 - k) * 900, 0)
        self.cam.apply(c, t)
        c.save()
        c.translate(-150, -100)
        c.drawImageRect(self.img, skia.Rect.MakeWH(self.pw, self.ph), LINEAR)
        c.restore()
        if self.x:
            pen = paint(M.color(self.th["pen"]))
            if self.line:
                self.line.draw(c, prog(t, .62, .5, "inout"))
            j = prog(step(t), 1.08, .2, "back")
            if j > 0:
                c.save()
                c.translate(self.x[self.act] - 150, self.yl - 100)
                c.rotate(-3)
                c.scale(j, j)
                c.drawRect(skia.Rect.MakeXYWH(-15, -15, 30, 30), pen)
                c.restore()

    def frame(self, i):
        t = i / FPS
        if t > .6:
            return super().frame(i)
        n = 9  # the card arrives with motion blur
        acc = sum(self._paint(clamp(t + (j / (n - 1) - .5) / FPS, 0, self.dur)).astype(np.float32) for j in range(n)) / (255 * n)
        return self._out(self._lens(acc, i, t), t)
