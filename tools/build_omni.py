"""The lab's magnetic-base omni whip antenna, rebuilt from four photos taken around it.

    python -I tools/build_omni.py        ->  models/omni-whip.glb

Proportions read off the photos with the 30 mm magnetic base as the scale: a rubber boot on the base, a 1.2 mm
black-coated whip, an eight-turn loading coil about 95 mm up, a one-turn kink at about 212 mm, a black sleeve at
266-299 mm, and a capped tip that ends about 343 mm above the desk. A short cable leaves the base. Y is up.
"""
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_models as bm                                    # noqa: E402
from build_models import MM, Mesh, lathe, fix_winding        # noqa: E402

bm.MATS.update({
    'rubber': dict(c='#18191b', m=0.0, r=0.62),
    'wire':   dict(c='#1d1f22', m=0.3, r=0.38),
    'sleeve': dict(c='#141517', m=0.0, r=0.45),
    'cable':  dict(c='#202124', m=0.0, r=0.55),
})

WIRE_R = 0.6 * MM


def tube(path, r, seg=14):
    """Sweep a circle of radius r along a polyline (parallel-transport frames)."""
    P = [np.array(p, float) for p in path]
    T = []
    for k in range(len(P)):
        d = P[min(k + 1, len(P) - 1)] - P[max(k - 1, 0)]
        T.append(d / (np.linalg.norm(d) or 1))
    ref = np.array([1.0, 0, 0]) if abs(T[0][0]) < 0.9 else np.array([0, 0, 1.0])
    n = np.cross(T[0], ref); n /= np.linalg.norm(n)
    pts, nor, idx = [], [], []
    for k, (p, t) in enumerate(zip(P, T)):
        if k:
            n = n - t * np.dot(n, t); n /= np.linalg.norm(n) or 1
        b = np.cross(t, n)
        for j in range(seg + 1):
            a = 2 * math.pi * j / seg
            rad = math.cos(a) * n + math.sin(a) * b
            pts.append(p + rad * r); nor.append(rad)
    W = seg + 1
    for k in range(len(P) - 1):
        for j in range(seg):
            q = k * W + j
            idx += [q, q + 1, q + W + 1, q, q + W + 1, q + W]
    return fix_winding(Mesh().add(pts, nor, idx))


def line(y0, y1, x=0.0, z=0.0, n=2):
    return [(x, y0 + (y1 - y0) * i / (n - 1), z) for i in range(n)]


def helix(y0, y1, turns, rad, steps_per_turn=36):
    """Coil around the whip's axis, entering and leaving on the axis."""
    n = int(turns * steps_per_turn)
    pts = [(0, y0 - 2 * MM, 0)]
    for i in range(n + 1):
        a = 2 * math.pi * turns * i / n
        y = y0 + (y1 - y0) * i / n
        pts.append((rad * math.cos(a) - rad, y, rad * math.sin(a)))
    pts.append((0, y1 + 2 * MM, 0))
    return pts


def omni():
    parts = []
    m = MM
    # magnetic base: a disc with a rounded edge, then the rubber boot tapering up to the whip
    parts.append(('Base', 'rubber', lathe([(0, 0), (0, 14.5 * m), (1.2 * m, 15 * m), (6.5 * m, 15 * m), (8 * m, 14 * m),
                                           (9 * m, 11 * m), (9.4 * m, 6 * m), (9.4 * m, 0)], (0, 1, 0), (0, 0, 0), 48)))
    parts.append(('Boot', 'rubber', lathe([(0, 6 * m), (4 * m, 5 * m), (14 * m, 3 * m), (26 * m, 1.6 * m), (30 * m, 1.1 * m),
                                           (30 * m, 0)], (0, 1, 0), (0, 9 * m, 0), 32)))
    # whip: rod, loading coil, rod, one-turn kink, rod
    path = (line(38 * m, 80 * m)[:-1] + helix(82 * m, 110 * m, 8, 4.8 * m)
            + line(112 * m, 206 * m)[1:-1] + helix(208 * m, 216 * m, 1.25, 3.6 * m) + line(218 * m, 262 * m)[1:])
    parts.append(('Whip', 'wire', tube(path, WIRE_R)))
    # sleeve, thin top rod, tip cap
    parts.append(('Sleeve', 'sleeve', lathe([(0, 0), (0, 2.6 * m), (1 * m, 3 * m), (32 * m, 3 * m), (33 * m, 2.6 * m),
                                             (33 * m, 0)], (0, 1, 0), (0, 264 * m, 0), 32)))
    parts.append(('Top rod', 'wire', tube(line(296 * m, 320 * m), 0.75 * m)))
    parts.append(('Tip', 'sleeve', lathe([(0, 0), (0, 1.6 * m), (2 * m, 2.1 * m), (20 * m, 2.1 * m), (23 * m, 1.2 * m),
                                          (24 * m, 0)], (0, 1, 0), (0, 319 * m, 0), 28)))
    # cable leaving the base on the desk
    cab = [(0, 4 * m, -8 * m)] + [(18 * m * math.sin(t) , 2.2 * m, -8 * m - 60 * m * t) for t in np.linspace(0.05, 0.6, 16)]
    parts.append(('Cable', 'cable', tube(cab, 1.6 * m)))
    return parts, {}


if __name__ == '__main__':
    p, im = omni()
    bm.write_glb(os.path.join(HERE, '..', 'models', 'omni-whip.glb'), 'Magnetic-base omni whip', p, im)
    print('written models/omni-whip.glb')
