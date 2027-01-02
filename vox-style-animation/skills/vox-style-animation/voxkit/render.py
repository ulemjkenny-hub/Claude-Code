"""Storyboard to video.

python -m voxkit.render story.json --check            build every scene, report timing and rule breaks
python -m voxkit.render story.json --stills           one contact sheet per scene, to look at before rendering
python -m voxkit.render story.json                    full video, one clip per scene, sound track, timing sheet
options: --out DIR   --only id,id   --jobs N   --draft (fast 960x540 preview)"""
from __future__ import annotations
import argparse
import json
import multiprocessing as mp
import os
import subprocess
import sys
import time
import traceback
from pathlib import Path
import cv2
import numpy as np
import soundfile as sf
from . import sfx
from .stage import FPS, H, W, StoryError
from .theme import PAIRED, THEMES
from .timing import lang, scene_seconds

COMMON = {"id", "type", "say", "dur", "lead", "pace", "in", "out", "dir", "label", "source", "seed", "focus_hunt"}
KEYS = {
    "headline": {"text", "sub", "kicker", "marks", "paper", "reveal", "size", "align", "push", "measure"},
    "document": {"org", "title", "meta", "body", "marks", "table", "pdf", "page", "image", "crop", "tilt", "stack", "size", "title_size", "mark_start", "wide"},
    "newspaper": {"masthead", "date", "edition", "headline", "deck", "body", "photo", "photo_crop", "photo_ratio", "focus", "caption", "marks", "table", "stack", "tilt", "persp", "align", "headline_size", "mark_start", "wide"},
    "photos": {"photos", "table"},
    "chapter": {"number", "title", "steps", "active"},
    "collage": {"style", "image", "cut", "crop", "back", "back_cut", "back_crop", "sky", "sky_crop", "title", "title_y", "title_size", "title_color", "sink", "color", "tint", "focus", "ground", "pieces", "subject_w", "subject_h", "subject_x"},
    "archive": {"image", "video", "start", "speed", "cuts", "tone", "ratio", "height", "push", "to", "focus", "crop"},
    "parallax": {"image", "cut", "crop", "layers", "title", "title_x", "title_y", "title_size", "title_color", "screen", "move", "tone", "focus"},
    "map": {"center", "span_km", "to", "highlight", "labels", "arrows", "pins", "clouds", "look", "tilt", "turn", "path", "routes", "overlays", "title"},
    "board": {"wall", "title", "items", "links", "path", "tilt", "turn", "frame"},
    "detail": {"image", "crop", "pdf", "page", "points", "color", "border", "table", "tilt", "turn", "spot", "back", "title"},
    "timeline": {"events", "scale", "title", "sub", "paper", "tilt", "zoom", "back"},
    "count": {"title", "sub", "icon", "per", "unit", "groups", "prefix", "suffix", "decimals", "paper", "circle"},
    "compare": {"left", "right", "mode", "slow", "stop"},
    "quote": {"text", "name", "role", "image", "crop", "cut", "cutout", "color", "focus", "marks", "paper", "size", "measure", "push", "reveal"},
    "chart": {"kind", "title", "sub", "data", "prefix", "suffix", "decimals", "highlight", "note", "y0", "paper", "first", "series", "ring", "push", "follow", "band", "bench"},
    "screen": {"site", "section", "title", "byline", "body", "photo", "photo_crop", "image", "crop", "marks"},
}
LIST_KEYS = {
    "marks": {"kind", "on", "box", "cue", "at", "color", "wid", "low", "double", "bend", "head", "from", "len", "zoom", "stay"},
    "photos": {"image", "crop", "caption", "x", "y", "w", "rot", "focus", "ratio", "color", "at", "cue"},
    "layers": {"image", "depth", "x", "y", "w", "cut", "crop"},
    "highlight": {"iso", "color", "label", "label_at", "label_w", "at", "cue", "style", "grow", "lift", "until", "keep", "dur"},
    "labels": {"text", "lon", "lat", "kind", "size", "at", "cue", "until"},
    "arrows": {"from", "to", "at", "cue", "color", "bend"},
    "pins": {"lon", "lat", "label", "at", "cue", "side", "until", "color"},
    "path": {"lon", "lat", "zoom", "tilt", "turn", "cue", "at", "dur", "route"},
    "routes": {"points", "icon", "color", "arc", "dash", "cue", "at", "dur", "label", "until"},
    "overlays": {"image", "crop", "points", "cue", "at", "until", "alpha", "dur"},
    "series": {"name", "data", "color", "cue"},
    "items": {"kind", "image", "crop", "x", "y", "w", "rot", "ratio", "focus", "color", "caption", "name", "role", "org", "title", "headline", "meta", "body", "text", "mark", "xerox", "fix", "at", "cue"},
    "links": {"from", "to", "at", "cue"},
    "points": {"x", "y", "r", "label", "role", "ring", "zoom", "tilt", "turn", "side", "color", "at", "cue", "dur"},
    "events": {"when", "x", "text", "image", "crop", "focus", "color", "name", "role", "at", "cue", "dur"},
    "groups": {"value", "label", "color", "icon", "from", "at", "cue"},
}
BOARD_PATH = {"item", "x", "y", "zoom", "tilt", "turn", "at", "cue", "dur"}
NEEDS = {"headline": ["text"], "newspaper": ["headline"], "photos": ["photos"], "chapter": ["title"], "map": ["center", "span_km"], "chart": ["title", "source"], "collage": ["image"], "board": ["items"], "detail": ["points"], "timeline": ["events"], "count": ["groups"], "compare": ["left", "right"], "quote": ["text"]}


def classes():
    from . import board, chart, facts, flight, pages, pictures, screen
    return {"headline": pages.Headline, "document": pages.Document, "newspaper": pages.Newspaper, "photos": pages.Photos, "chapter": pages.Chapter,
            "collage": pictures.Collage, "archive": pictures.Archive, "parallax": pictures.Parallax, "map": flight.pick, "chart": chart.Chart, "screen": screen.Screen,
            "board": board.Board, "detail": board.Detail,
            "timeline": facts.Timeline, "count": facts.Count, "compare": facts.Compare, "quote": facts.Quote}


def load(path):
    path = Path(path).resolve()
    show = json.loads(path.read_text(encoding="utf-8"))
    bad = set(show) - {"title", "theme", "lang", "sound", "scenes", "art"}
    if bad:
        raise StoryError(f"unknown storyboard keys: {sorted(bad)}")
    show.setdefault("theme", "vox")
    if show["theme"] not in THEMES:
        raise StoryError(f"theme must be one of {list(THEMES)}")
    show.setdefault("lang", lang(" ".join(s.get("say", "") for s in show["scenes"])))
    show.setdefault("sound", THEMES[show["theme"]]["sound"])
    show["dir"], seen = path.parent, set()
    for i, s in enumerate(show["scenes"]):
        s.setdefault("id", f"{s.get('type', 'scene')}{i + 1}")
        n = s["id"]
        if n in seen:
            raise StoryError(f"two scenes are called {n!r}")
        seen.add(n)
        if s.get("type") not in KEYS:
            raise StoryError(f"{n}: unknown type {s.get('type')!r}; use one of {sorted(KEYS)}")
        bad = set(s) - COMMON - KEYS[s["type"]]
        if bad:
            raise StoryError(f"{n}: unknown keys {sorted(bad)} for type {s['type']}; allowed: {sorted(KEYS[s['type']])}")
        for k in NEEDS.get(s["type"], []):
            if k not in s:
                raise StoryError(f"{n}: '{k}' is missing")
        for k, ok in LIST_KEYS.items():
            ok = BOARD_PATH if (s["type"], k) == ("board", "path") else ok
            if isinstance(s.get(k), list):
                for d in s[k]:
                    bad = set(d) - ok
                    if bad:
                        raise StoryError(f"{n}: unknown keys {sorted(bad)} in {k}; allowed: {sorted(ok)}")
    sc = show["scenes"]
    for a, b in zip(sc, sc[1:]):  # a transition has two halves; the second one must answer the first
        if a.get("out", "cut") in PAIRED and b.get("in", "cut") != a["out"]:
            if "in" in b:
                raise StoryError(f"{a['id']} goes out with '{a['out']}' but {b['id']} comes in with '{b['in']}': give both the same transition")
            b["in"] = a["out"]
            b.setdefault("dir", a.get("dir", "left"))
        if b.get("in", "cut") in PAIRED and a.get("out", "cut") != b["in"]:
            raise StoryError(f"{b['id']} comes in with '{b['in']}' but {a['id']} goes out with '{a.get('out', 'cut')}': set \"out\": \"{b['in']}\" on {a['id']}")
    return show


def make(show, s):
    try:
        return classes()[s["type"]](s, show)
    except (StoryError, FileNotFoundError):
        raise
    except Exception as e:
        raise type(e)(f"scene {s['id']}: {e}") if type(e).__name__ in ("FitError", "ValueError", "KeyError") else e


def enc(path, w, h, crf, preset):
    return subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(FPS), "-i", "-", "-an",
                             "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-maxrate", "18M", "-bufsize", "18M", "-bf", "0", "-threads", "1",
                             "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", str(path)], stdin=subprocess.PIPE)


def _chunk(sc, a, b, path, draft):
    w, h = (960, 540) if draft else (W, H)
    p = enc(path, w, h, 24 if draft else 18, "veryfast" if draft else "medium")
    for i in range(a, b):
        f = sc.frame(i)
        p.stdin.write((cv2.resize(f, (w, h), interpolation=cv2.INTER_AREA) if draft else f).tobytes())
    p.stdin.close()
    if p.wait():
        raise RuntimeError(f"ffmpeg failed on {path}")


def _scene(show, s, tmp, parts, draft, mode, q):
    """Runs in its own process: build once, then fork so the workers share the baked plates."""
    cv2.setNumThreads(0)
    try:
        t0 = time.time()
        sc = make(show, s)
        n = round(sc.dur * FPS)
        info = dict(id=s["id"], dur=n / FPS, events=sc.events, build=time.time() - t0)
        if mode == "stills":
            ts = sorted({min(.45, sc.dur / 4), *(round(min(sum((k.dur for k, _ in sc.marks), sc.marks[0][1]) + .2, sc.dur - .2), 2) for _ in [0] if sc.marks), sc.dur * .5, sc.dur - .7})
            ts = (ts + [sc.dur * .75, sc.dur * .3])[:4] if len(ts) < 4 else ts[:4]
            ims = [cv2.resize(sc.frame(int(t * FPS)), (960, 540), interpolation=cv2.INTER_AREA) for t in sorted(ts)]
            cv2.imwrite(str(tmp / f"{s['id']}.jpg"), np.vstack([np.hstack(ims[:2]), np.hstack(ims[2:])])[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, 90])
        elif mode == "render":
            sc.frame(min(1, n - 1))  # fill lazy caches before the fork
            cut = np.linspace(0, n, parts + 1).astype(int)
            ps, fs = [], []
            for j in range(parts):
                f = tmp / f"{s['id']}.{j:02d}.mp4"
                fs.append(f)
                ps.append(mp.get_context("fork").Process(target=_chunk, args=(sc, int(cut[j]), int(cut[j + 1]), f, draft)))
                ps[-1].start()
            for p in ps:
                p.join()
            if any(p.exitcode for p in ps):
                raise RuntimeError(f"scene {s['id']}: a render worker failed")
            lst = tmp / f"{s['id']}.txt"
            lst.write_text("".join(f"file '{f.name}'\n" for f in fs))
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(tmp / f"{s['id']}.v.mp4")], check=True)
            for f in fs:
                f.unlink()
        info["secs"] = time.time() - t0
        q.put(info)
    except BaseException as e:
        q.put(dict(id=s["id"], error=f"{e}" if isinstance(e, (StoryError, FileNotFoundError, ValueError, KeyError)) else traceback.format_exc()))


def run_all(show, scenes, tmp, jobs, draft, mode):
    """A few scenes at a time; each renders its frames in parallel parts."""
    wide = 1 if mode == "render" and jobs < 4 else min(len(scenes), jobs if mode != "render" else max(1, jobs // 3))
    parts = max(1, -(-jobs // wide))
    q, out, todo, live = mp.get_context("spawn").Queue(), {}, list(scenes), {}
    while todo or live:
        while todo and len(live) < wide:
            s = todo.pop(0)
            p = mp.get_context("spawn").Process(target=_scene, args=(show, s, tmp, parts, draft, mode, q))
            p.start()
            live[s["id"]] = p
        try:
            r = q.get(timeout=2)
        except Exception:
            for k, p in list(live.items()):
                if p.exitcode not in (None, 0):
                    q_err = dict(id=k, error=f"worker stopped with code {p.exitcode} (out of memory?). Try --jobs {max(1, jobs // 2)}")
                    out[k] = q_err
                    print(f"  ✗ {k}: {q_err['error']}", flush=True)
                    live.pop(k)
            continue
        out[r["id"]] = r
        live.pop(r["id"]).join()
        print(f"  ✗ {r['id']}: {r['error']}" if "error" in r else f"  ✓ {r['id']}  {r['dur']:.1f}s of film, {r['secs']:.0f}s of work", flush=True)
    return out


def clock(t):
    return f"{int(t // 60)}:{t % 60:04.1f}"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("story")
    ap.add_argument("--out")
    ap.add_argument("--only")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 4)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--stills", action="store_true")
    ap.add_argument("--draft", action="store_true")
    a = ap.parse_args(argv)
    try:
        show = load(a.story)
    except (StoryError, json.JSONDecodeError, FileNotFoundError) as e:
        sys.exit(f"storyboard: {e}")
    sc = show["scenes"]
    total = sum(scene_seconds(s) for s in sc)
    print(f"{show.get('title', '')}: {len(sc)} scenes, {clock(total)}, {show['theme']} look, language {show['lang']}, sound {'on' if show['sound'] else 'off'}")
    pick = [s for s in sc if not a.only or s["id"] in a.only.split(",")]
    if not pick:
        sys.exit(f"--only matched nothing; scenes are: {', '.join(s['id'] for s in sc)}")
    out = Path(a.out or Path(a.story).resolve().parent / "out")
    mode = "check" if a.check else "stills" if a.stills else "render"
    tmp = out / ("stills" if mode == "stills" else ".parts")
    tmp.mkdir(parents=True, exist_ok=True)
    res = run_all(show, pick, tmp, a.jobs, a.draft, mode)
    bad = [r for r in res.values() if "error" in r]
    if bad:
        sys.exit(f"{len(bad)} scene(s) need fixing")
    if mode != "render":
        if mode == "stills":
            print(f"contact sheets: {tmp}")
        return
    clips = out / "clips"
    clips.mkdir(exist_ok=True)
    ev, t, rows, fresh = [], 0.0, [], []
    for i, s in enumerate(sc):  # sound is mixed for the whole film, then cut, so a whoosh runs on over the edit
        d = round(scene_seconds(s) * FPS) / FPS
        rows.append((i + 1, s, t, d))
        memo = tmp / f"{s['id']}.json"  # remembered, so re-rendering one scene still gives the whole film its sound
        if s["id"] in res:
            memo.write_text(json.dumps(dict(dur=res[s["id"]]["dur"], events=res[s["id"]]["events"], draft=a.draft)))
        old = json.loads(memo.read_text()) if memo.exists() else None
        fresh.append(bool(old and abs(old["dur"] - d) < .02 and old["draft"] == a.draft and (tmp / f"{s['id']}.v.mp4").exists()))
        ev += [(max(t + e[0], 0), *e[1:]) for e in old["events"]] if fresh[-1] else []
        t += d
    wav = None
    if show["sound"]:
        mix = sfx.render(ev, t, 1)
        wav = out / "sound-effects.wav"
        sf.write(wav, mix, 48000, subtype="PCM_24")
    aac = ["-c:a", "aac", "-b:a", "256k"]
    for i, s, t0, d in rows:
        if s["id"] not in res:
            continue
        au = ["-ss", f"{t0:.6f}", "-t", f"{d:.6f}", "-i", str(wav)] if wav else []
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(tmp / f"{s['id']}.v.mp4"), *au, "-map", "0:v", *(["-map", "1:a", *aac] if wav else []), "-c:v", "copy", "-movflags", "+faststart", str(clips / f"{i:02d}-{s['id']}.mp4")], check=True)
    have = [tmp / f"{s['id']}.v.mp4" for s in sc]
    if all(fresh):
        (tmp / "all.txt").write_text("".join(f"file '{f.name}'\n" for f in have))
        full = out / ("draft.mp4" if a.draft else "video.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(tmp / "all.txt"), *(["-i", str(wav)] if wav else []), "-map", "0:v", *(["-map", "1:a", *aac] if wav else []), "-c:v", "copy", "-movflags", "+faststart", str(full)], check=True)
        print(f"video: {full}")
    else:
        print("full video not joined: render the remaining scenes first")
    sheet = "\n".join(f"{i:02d}  {clock(t0)} to {clock(t0 + d)}  {s['id']}\n    {s.get('say', '(no words)')}\n" for i, s, t0, d in rows)
    (out / "timing.txt").write_text(f"{show.get('title', '')}, {clock(t)}\n\n{sheet}", encoding="utf-8")
    print(f"clips: {clips}\ntiming sheet: {out / 'timing.txt'}")


if __name__ == "__main__":
    main()
