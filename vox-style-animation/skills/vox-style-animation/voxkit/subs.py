"""Subtitles for a finished film, from the script words in the storyboard.

  vox subs story.json [--out out]

Writes subtitles.srt (for YouTube) and video-subtitled.mp4 (words in the picture). video.mp4 stays clean and nothing is rendered again."""
from __future__ import annotations
import argparse, re, subprocess, sys
from pathlib import Path
import cv2
from . import type as Y
from .core import paint, render_rgba
from .render import FPS, load
from .stage import H, SAFE, W
from .timing import norm, scene_seconds, seconds

FONT, SIZE, LINE, WIDE = "sans-sb", 45, 62, 1180
PAIRS = ("галт тэрэг", "галт тэр", "төмөр зам", "их наяд", "united states", "new york")


def lines(text):
    """One or two lines of even length, or None when it needs more."""
    if Y.width(text, FONT, SIZE) <= WIDE:
        return [text]
    w = text.split()
    # even halves, but a number stays with its noun and a fixed pair of words stays whole
    tied = lambda i: w[i - 1][-1].isdigit() or f"{w[i - 1]} {w[i]}".lower().startswith(PAIRS)
    wide = [(max(Y.width(" ".join(p), FONT, SIZE) for p in (w[:i], w[i:])), i) for i in range(1, len(w))]
    best = min((v for v in wide if v[0] <= WIDE), key=lambda v: v[0] + 400 * tied(v[1]), default=(1e9, 0))
    return [" ".join(w[:best[1]]), " ".join(w[best[1]:])] if best[0] <= WIDE else None


def pieces(say):
    """Sentences; one too long for two lines is cut at a comma near its middle, or between two words."""
    todo, out = [p for p in re.split(r"(?<=[.!?…])\s+", " ".join(say.split())) if p], []
    while todo:
        p = todo.pop(0)
        if lines(p):
            out.append(p)
            continue
        gaps = [m.start() for m in re.finditer(r" ", p)]
        i = min(gaps, key=lambda g: abs(g - len(p) / 2) - (len(p) * .22 if p[g - 1] in ",;:—–" else 0))
        todo[:0] = [p[:i], p[i + 1:]]
    return out


def cues(show):
    """[(start, end, lines, scene)] on the clock of the whole film, with the word timing the pictures use."""
    out, t0 = [], 0.0
    for s in show["scenes"]:
        d, say = round(scene_seconds(s) * FPS) / FPS, " ".join((s.get("say") or "").split())
        if say:
            lead, whole, pos, row = float(s.get("lead", .35)), max(seconds(norm(say)), 1e-6), 0, []
            for p in pieces(say):
                i = say.index(p, pos)
                pos = i + len(p)
                at = lead + seconds(norm(say[:i])) / whole * (d - lead - .5)
                if row and (at - row[-1][0] < 1.3 or d - .1 - at < 1.0) and lines(row[-1][1] + " " + p):
                    row[-1][1] += " " + p  # too short to read alone
                else:
                    row.append([at, p])
            for k, (at, p) in enumerate(row):
                end = row[k + 1][0] - .1 if k + 1 < len(row) else d - .1
                out.append((t0 + max(at - .1, 0), t0 + min(end, at + max(len(p) / 11, 2.0) + 1.2), lines(p), s))
        t0 += d
    return out


def stamp(t):
    ms = round(t * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def plate(ls):
    """White words on a dark strip: readable over paper, film and maps alike."""
    ws, pad = [Y.width(l, FONT, SIZE) for l in ls], 22
    w, h = int(max(ws) + 2 * pad) + 2, LINE * len(ls) + 2

    def draw(c):
        import skia
        for i, v in enumerate(ws):
            c.drawRect(skia.Rect.MakeXYWH((w - v) / 2 - pad, i * LINE, v + 2 * pad, LINE), paint("#0c0c0c", .80, AntiAlias=False))
        for i, l in enumerate(ls):
            Y.draw_text(c, l, w / 2, i * LINE + LINE * .5 + SIZE * .35, FONT, SIZE, paint("#ffffff"), align="center")
    return render_rgba(w, h, draw), w, h


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("story")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    show = load(a.story)
    out = Path(a.out or Path(a.story).resolve().parent / "out")
    film, rows = out / "video.mp4", cues(show)
    if not rows:
        sys.exit("no scene has words in 'say', so there is nothing to subtitle")
    (out / "subtitles.srt").write_text("\n".join(f"{i}\n{stamp(x)} --> {stamp(y)}\n" + "\n".join(l) + "\n" for i, (x, y, l, _) in enumerate(rows, 1)), encoding="utf-8")
    if not film.exists():
        sys.exit(f"subtitles.srt written; {film} is not there yet, so render the film and run this again")
    tmp = out / ".parts" / "subs"
    tmp.mkdir(parents=True, exist_ok=True)
    ins, chain, last = [], [], "0:v"
    for i, (x, y, l, s) in enumerate(rows):
        im, w, h = plate(l)
        cv2.imwrite(str(tmp / f"{i:03d}.png"), cv2.cvtColor((im.clip(0, 1) * 255).round().astype("uint8"), cv2.COLOR_RGBA2BGRA))
        ins += ["-i", str(tmp / f"{i:03d}.png")]
        low = H - SAFE - (140 if s.get("label") else 60)  # above the source line, and above a name chip if there is one
        chain.append(f"[{last}][{i + 1}:v]overlay={(W - w) // 2}:{low - h}:enable='gte(t,{x:.3f})*lt(t,{y:.3f})'[v{i}]")
        last = f"v{i}"
    full = out / "video-subtitled.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(film), *ins, "-filter_complex", ";".join(chain), "-map", f"[{last}]", "-map", "0:a?", "-c:v", "libx264", "-crf", "17", "-preset", "faster",
                    "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-c:a", "copy", "-movflags", "+faststart", str(full)], check=True)
    print(f"{len(rows)} subtitles\nfilm with subtitles: {full}\nfile for YouTube: {out / 'subtitles.srt'}")


if __name__ == "__main__":
    main()
