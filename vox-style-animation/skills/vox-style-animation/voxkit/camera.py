"""Cameras that fly: the smooth zoom-and-pan path of van Wijk and Nuij (2003), and a drone that tilts and orbits over a flat plate."""
from __future__ import annotations
import math
import numpy as np
import skia
from .core import clamp, ease, lerp


def zoompan(u, w0, w1, rho=1.38):
    """Best way from a view w0 wide to one w1 wide, u apart: pull back, travel, come down. -> (length, f(k) -> (share of the way, width))."""
    if u < 1e-3 * min(w0, w1):
        s = abs(math.log(w1 / w0)) / rho
        return s, lambda k: (k, w0 * (w1 / w0) ** k)
    r2, r4 = rho * rho, rho ** 4
    b0, b1 = (w1 * w1 - w0 * w0 + r4 * u * u) / (2 * w0 * r2 * u), (w1 * w1 - w0 * w0 - r4 * u * u) / (2 * w1 * r2 * u)
    r0, r1 = math.asinh(-b0), math.asinh(-b1)
    S = (r1 - r0) / rho

    def f(k):
        s = k * S
        return clamp(w0 / (r2 * u) * (math.cosh(r0) * math.tanh(rho * s + r0) - math.sinh(r0))), w0 * math.cosh(r0) / math.cosh(rho * s + r0)
    return S, f


class Stop:
    """One place the camera rests. t = when it arrives, dur = how long it travelled. rail = f(k) -> (x, y): ride along a line instead."""

    def __init__(self, t, x, y, z, tilt=0., turn=0., dur=None, rail=None):
        self.t, self.x, self.y, self.z, self.tilt, self.turn, self.dur, self.rail = t, x, y, z, tilt, turn, dur, rail


class Drone:
    """Flies over plate pixels. Height, tilt and turn are separate hands: the turn starts late and ends late, which is what makes a move feel like an orbit."""
    F = 1900.0

    def __init__(self, W, H, stops, drift=.010, spin=.5, seed=0):
        self.W, self.H, self.drift, self.spin, self.seed = W, H, drift, spin, seed
        self.st, self.seg = stops, []
        for a, b in zip(stops, stops[1:]):
            S, f = zoompan(math.hypot(b.x - a.x, b.y - a.y), W / a.z, W / b.z)
            room = max(b.t - a.t - .12, .3)
            d = min(b.dur or clamp(.62 + S * .62, .9, 3.4), room)
            self.seg.append((b.t - d, b.t, a, b, f))
        self.keys = [(0, stops[0].x, stops[0].y, stops[0].z, 0)]
        for t0, t1, a, b, f in self.seg:
            self.keys += [(t0, a.x, a.y, a.z, 0), (t1, b.x, b.y, b.z, 0)]

    def _raw(self, t):
        s = self.st[0]
        x, y, z, tl, tn = s.x, s.y, s.z, s.tilt, s.turn
        for t0, t1, a, b, f in self.seg:
            tl += (b.tilt - a.tilt) * ease("inout", (t - t0) / (t1 - t0))
            d = (t1 - t0) * .25
            tn += (b.turn - a.turn) * ease("inout", (t - t0 - d) / (t1 - t0 - d + .7))
            if t >= t1:
                x, y, z = b.x, b.y, b.z
            elif t > t0:
                k = clamp((t - t0) / (t1 - t0))
                if b.rail:
                    k = lerp(k, k * k * (3 - 2 * k), .8)
                    x, y = b.rail(k)
                    z = math.exp(lerp(math.log(a.z), math.log(b.z), k))
                else:
                    k = k ** 3 * (k * (6 * k - 15) + 10)  # starts and stops without a jerk
                    u, w = f(k)
                    x, y, z = lerp(a.x, b.x, u), lerp(a.y, b.y, u), self.W / w
        return x, y, z, tl, tn

    def at(self, t):
        x, y, z, tl, tn = self._raw(t)
        z *= 1 + self.drift * t
        on = clamp(tl / 20)
        tn += self.spin * t * on + .12 * math.sin(t * .7 + self.seed)
        tl += .45 * math.sin(t * .5 + self.seed) * on
        return x + 2.2 * math.sin(t * .9 + self.seed) / z, y + 1.8 * math.sin(t * 1.13 + self.seed * 2) / z, z, max(tl, 0), tn

    def matrix(self, t, h=0.):
        """Plate px -> screen px, for a sheet lying h plate px above the ground."""
        x, y, z, tl, tn = self.at(t)
        st, ct, sp, cp, f = math.sin(math.radians(tl)), math.cos(math.radians(tl)), math.sin(math.radians(tn)), math.cos(math.radians(tn)), self.F
        R = np.array([[cp * z, -sp * z, -(cp * x - sp * y) * z], [sp * z, cp * z, -(sp * x + cp * y) * z], [0, 0, 1.]])
        P = np.array([[f, 0, 0], [0, f * ct, -f * h * z * st], [0, -st, f - h * z * ct]])
        return np.array([[1, 0, self.W / 2], [0, 1, self.H / 2], [0, 0, 1.]]) @ P @ R

    def skia(self, t, h=0.):
        return skia.Matrix.MakeAll(*(self.matrix(t, h) / 1.0).ravel().tolist())

    def project(self, t, pts, h=0.):
        """-> screen (n, 2) and the scale there (1 plate px = scale screen px). h may be one height per point."""
        p = np.atleast_2d(np.asarray(pts, float))
        m = self.matrix(t)
        x, y, z, tl, _ = self.at(t)
        a = p @ m[:, :2].T + m[:, 2]
        hh = np.broadcast_to(np.asarray(h, float), (len(p),)) * z
        st, ct, f = math.sin(math.radians(tl)), math.cos(math.radians(tl)), self.F
        dw = hh * ct
        w = np.maximum(a[:, 2] - dw, f * .05)
        sx = (a[:, 0] - self.W / 2 * dw) / w
        sy = (a[:, 1] - f * hh * st - self.H / 2 * dw) / w
        return np.stack([sx, sy], 1), z * f / w

    def ground(self, t, pts):
        """Screen px -> plate px."""
        p = np.atleast_2d(np.asarray(pts, float))
        a = np.concatenate([p, np.ones((len(p), 1))], 1) @ np.linalg.inv(self.matrix(t)).T
        return a[:, :2] / a[:, 2:]

    def speed(self, t, dt=1 / 30):
        q = np.array([[-.36, -.34], [.36, -.34], [-.36, .36], [.36, .36], [0, 0]]) * (self.W, self.H) + (self.W / 2, self.H / 2)
        b, _ = self.project(t + dt / 2, self.ground(t - dt / 2, q))
        return float(np.hypot(*(b - q).T).max())

    def span(self, dur, pad=60):
        """Plate rectangle the camera can see during the scene."""
        c = np.array([[0, 0], [self.W, 0], [0, self.H], [self.W, self.H]], float)
        g = np.concatenate([self.ground(t, c) for t in np.arange(0, dur + .1, .1)])
        return g[:, 0].min() - pad, g[:, 1].min() - pad, g[:, 0].max() + pad, g[:, 1].max() + pad
