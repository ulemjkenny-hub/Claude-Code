"""Foley, synthesised: marker, pen, paper, thud, whoosh, tick, stamp, projector, hum. 48 kHz stereo, no samples to license.
Drop your own recording in assets/sfx/<name>.wav and it is used instead."""
from __future__ import annotations
import numpy as np
from scipy.signal import butter, resample_poly, sosfilt
from .core import ROOT, hsh

SR = 48000


def _rng(*s):
    return np.random.default_rng(int(hsh("sfx", *s) * 2 ** 32))


def _bp(x, lo, hi, order=2):
    return sosfilt(butter(order, [max(20, lo), min(hi, SR / 2 - 200)], "band", fs=SR, output="sos"), x)


def _lp(x, f, order=2):
    return sosfilt(butter(order, f, "low", fs=SR, output="sos"), x)


def _env(n, a, r):
    """Attack and release in seconds."""
    t = np.arange(n) / SR
    return np.clip(t / max(a, 1e-4), 0, 1) * np.clip((n / SR - t) / max(r, 1e-4), 0, 1)


def _slow(n, rate, r, lo=0., hi=1.):
    k = max(4, int(n / SR * rate) + 3)
    return np.interp(np.arange(n), np.linspace(0, n - 1, k), r.uniform(lo, hi, k))


def _norm(x, peak):
    return x / (np.abs(x).max() + 1e-9) * peak


def marker(dur, r):
    """Felt tip dragging on paper: soft band of noise with a squeaky resonance."""
    n = int((dur + .06) * SR)
    x = _bp(r.normal(0, 1, n), 900, 5200) * _slow(n, 34, r, .5, 1) * _slow(n, 6, r, .7, 1)
    sq = np.sin(2 * np.pi * np.cumsum(_slow(n, 12, r, 1500, 2150)) / SR) * _slow(n, 16, r, 0, 1) ** 4 * .10
    land = np.zeros(n)
    m = int(.02 * SR)
    land[:m] = _lp(r.normal(0, 1, m), 900) * np.exp(-np.arange(m) / (.005 * SR)) * 3
    return _norm((x / (x.std() * 3) + sq + land) * _env(n, .012, .06), .50)


def pen(dur, r):
    """Ballpoint scratch: brighter, thinner, with stroke-by-stroke pulses."""
    n = int((dur + .05) * SR)
    x = _bp(r.normal(0, 1, n), 2400, 9500) * (.35 + _slow(n, 22, r, 0, 1) ** 1.5) + _bp(r.normal(0, 1, n), 300, 900) * .5
    return _norm(x * _env(n, .01, .05), .34)


def paper(dur, r):
    """A sheet sliding in and settling: swish plus crackle."""
    n = int(dur * SR)
    t = np.linspace(0, 1, n)
    x = _bp(r.normal(0, 1, n), 700, 7000) * np.exp(-((t - .28) / .17) ** 2)
    c = np.zeros(n)
    for _ in range(int(46 * dur + 10)):
        i, m = int(min(r.beta(2, 3), .97) * n), int(r.uniform(.002, .008) * SR)
        m = min(m, n - i)
        c[i:i + m] += r.normal(0, 1, m) * np.exp(-np.arange(m) / (m / 3 + 1)) * r.uniform(.3, 1)
    c = _bp(c, 1500, 9000)
    return _norm(x / (np.abs(x).max() + 1e-9) + c / (np.abs(c).max() + 1e-9) * .75, .50)


def thud(dur, r):
    n = int(max(dur, .28) * SR)
    t = np.arange(n) / SR
    x = np.sin(2 * np.pi * (62 * t + 5 * (1 - np.exp(-t * 32)))) * np.exp(-t * 17)
    return _norm(x + _lp(r.normal(0, 1, n), 1600) * np.exp(-t * 60) * .55, .62)


def whoosh(dur, r):
    """Air past the lens. The loudest point is in the middle: put that on the cut."""
    n = int(dur * SR)
    t = np.linspace(0, 1, n)
    w = r.normal(0, 1, n)
    e = np.exp(-((t - .5) / .19) ** 2)
    x = _bp(w, 180, 700) * e + _bp(w, 700, 2600) * e ** 2 * .9 + _bp(w, 2600, 8000) * e ** 4 * .6
    return _norm(x, .52)


def tick(dur, r):
    n = int(.05 * SR)
    t = np.arange(n) / SR
    return _norm(np.sin(2 * np.pi * r.uniform(1700, 2100) * t) * np.exp(-t * 190) + _bp(r.normal(0, 1, n), 2000, 8000) * np.exp(-t * 330), .26)


def click(dur, r):
    a, b = tick(0, r), tick(0, r)
    x = np.zeros(int(.13 * SR))
    x[:len(a)] += a
    x[int(.072 * SR):int(.072 * SR) + len(b)] += b * .6
    return _norm(x, .32)


def stamp(dur, r):
    x = thud(.4, r)
    n = len(x)
    return _norm(x + _bp(r.normal(0, 1, n), 500, 3200) * np.exp(-np.arange(n) / SR * 48) * .9, .70)


def projector(dur, r):
    """Film gate chatter, a bed under archive scenes."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    x, per = np.zeros(n), int(SR / 18)
    k = _bp(r.normal(0, 1, 900), 700, 4200) * np.exp(-np.arange(900) / 130)
    for i in range(0, n - 900, per):
        j = i + int(r.normal(0, 22))
        if 0 <= j < n - 900:
            x[j:j + 900] += k * r.uniform(.6, 1)
    x = x / (np.abs(x).max() + 1e-9) + _bp(r.normal(0, 1, n), 90, 420) * .5 + np.sin(2 * np.pi * 100 * t) * .05
    return _norm(x * _env(n, .25, .35), .17)


def hum(dur, r):
    """Room tone of a screen."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    x = np.sin(2 * np.pi * 60 * t) + .5 * np.sin(2 * np.pi * 120 * t) + .10 * np.sin(2 * np.pi * 3800 * t) + _lp(r.normal(0, 1, n), 500) * .8
    return _norm(x * _env(n, .3, .4), .06)


def riser(dur, r):
    n = int(dur * SR)
    t = np.linspace(0, 1, n)
    return _norm(_bp(r.normal(0, 1, n), 250, 5000) * t ** 3 * np.clip((1 - t) / .02, 0, 1), .30)


KIT = {k: v for k, v in globals().items() if callable(v) and k in "marker pen paper thud whoosh tick click stamp projector hum riser".split()}


def _user(name):
    p = ROOT / "assets" / "sfx" / f"{name}.wav"
    if not p.exists():
        return None
    import soundfile as sf
    x, sr = sf.read(str(p), always_2d=True)
    return resample_poly(x, SR, sr, axis=0) if sr != SR else x


def render(events, total, seed=0):
    """events: (time s, name, dur s, gain, pan -1..1). Returns float stereo, peak-limited at -3 dBFS."""
    out = np.zeros((int(round(total * SR)), 2))
    for i, (t, name, dur, gain, pan) in enumerate(events):
        u = _user(name)
        if u is not None:
            x = np.repeat(u, 2, 1) if u.shape[1] == 1 else u[:, :2]
        else:
            m = KIT[name](dur, _rng(seed, i, name))
            a = (pan + 1) * np.pi / 4
            x = np.stack([m * np.cos(a), m * np.sin(a)], 1) * 1.2
            d = int(.0006 * SR * abs(pan)) + 9  # tiny delay on one side: width without phase trouble
            x[d:, 1] = x[d:, 1] * .8 + x[:-d, 1] * .2
        i0 = int(round(t * SR))
        s0 = max(0, -i0)
        n = min(len(x) - s0, len(out) - max(i0, 0))
        if n > 0:
            out[max(i0, 0):max(i0, 0) + n] += x[s0:s0 + n] * gain
    pk, lim = np.abs(out).max() if len(out) else 0, 10 ** (-3 / 20)
    return np.tanh(out / lim * .9) * lim / np.tanh(.9) if pk > lim else out
