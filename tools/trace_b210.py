"""Trace a straight-down photo of the USRP B210 top side into layout data for build_models.py.

Usage:  python tools/trace_b210.py <photo> [U0 SU V0 SV]
The photo must show the top side with the RF edge at the top. U0/V0 are the pixel column of the board's left edge
(x = +50 mm) and the pixel row of its front edge; SU/SV are pixels per mm. Writes tools/b210_trace/: masks of the
copper under the mask, exposed gold and silkscreen (in the board texture's orientation, 8 px per mm), and
trace.json with the parts found. No photo pixels are stored, only what is where.
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageFilter

W, L, S = 100.0, 154.7, 8                       # board mm, trace px per mm
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'b210_trace')


def rectify(path, U0, SU, V0, SV):
    im = np.asarray(Image.open(path).convert('RGB'), np.float32)
    w, h = int(W * S), int(L * S)
    U = U0 + (np.arange(w) + 0.5) / S * SU
    V = V0 + (np.arange(h) + 0.5) / S * SV
    uu, vv = np.meshgrid(U, V)
    u0 = np.clip(np.floor(uu).astype(int), 0, im.shape[1] - 2); v0 = np.clip(np.floor(vv).astype(int), 0, im.shape[0] - 2)
    fu, fv = (uu - u0)[..., None], (vv - v0)[..., None]
    r = (im[v0, u0] * (1 - fu) * (1 - fv) + im[v0, u0 + 1] * fu * (1 - fv) +
         im[v0 + 1, u0] * (1 - fu) * fv + im[v0 + 1, u0 + 1] * fu * fv)
    return np.clip(r, 0, 255).astype(np.uint8)       # row 0 = front edge, column 0 = x +50


def classify(rgb):
    a = np.asarray(Image.fromarray(rgb).filter(ImageFilter.GaussianBlur(1.0))).astype(int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    mx, mn = a.max(-1), a.min(-1)
    cls = np.zeros(r.shape, np.uint8)            # 0 mixed (small parts)
    green = (g - np.maximum(r, b) > 22) & (mx < 215)
    cls[green] = 1                                # mask
    cls[green & (g > 128)] = 2                    # mask over copper
    cls[(r > 140) & (g > 115) & (b < 125) & (r - b > 55) & (g - b > 35)] = 3   # gold / yellow
    white = (mn > 175) & (mx - mn < 50)
    cls[white] = 4
    cls[(mn > 95) & (mx - mn < 38) & ~white & ~green] = 5                       # grey / silver
    cls[(mx < 78) & ~green] = 6                                                 # black
    cls[(cls == 0) & (r > 85) & (r - b > 12) & (abs(r - g) < 45)] = 7          # beige
    return cls, a


def label(mask):
    """4-connected components; returns label image (0 = background) and count."""
    h, w = mask.shape
    lab = np.zeros((h, w), np.int32)
    par = [0]

    def find(a):
        while par[a] != a:
            par[a] = par[par[a]]; a = par[a]
        return a
    for y in range(h):
        row, up = mask[y], (lab[y - 1] if y else None)
        for x in np.flatnonzero(row):
            l = lab[y, x - 1] if x and row[x - 1] else 0
            u = up[x] if y and mask[y - 1, x] else 0
            if l and u:
                a, b = find(l), find(u)
                lab[y, x] = min(a, b); par[max(a, b)] = min(a, b)
            elif l or u:
                lab[y, x] = l or u
            else:
                par.append(len(par)); lab[y, x] = len(par) - 1
    roots = np.array([find(i) for i in range(len(par))])
    uniq, inv = np.unique(roots, return_inverse=True)
    return inv[lab], len(uniq) - 1


def to_mm(px, py):                              # trace pixel -> board mm (x across, z along; front +z)
    return 50 - px / S, L / 2 - py / S


def main():
    path = sys.argv[1]
    U0, SU, V0, SV = (float(v) for v in sys.argv[2:6]) if len(sys.argv) > 5 else (219, 3.58, 124.5, 3.555)
    rgb = rectify(path, U0, SU, V0, SV)
    cls, col = classify(rgb)
    H, Wp = cls.shape
    P = lambda x, z: (int(round((50 - x) * S)), int(round((L / 2 - z) * S)))

    # parts that build_models.py places itself (connectors, FPGA, headers, sockets, buttons, holes, label)
    excl = np.zeros_like(cls, bool)

    def ex(x0, z0, x1, z1):
        a, b = P(x0, z0), P(x1, z1)
        excl[max(0, min(a[1], b[1])):max(a[1], b[1]), max(0, min(a[0], b[0])):max(a[0], b[0])] = True
    for x in (-33.3, -13.0, 12.5, 32.7):
        ex(x - 4.4, L / 2 - 8.0, x + 4.4, L / 2)
    for x in (-20.9, 15.8, 35.8):
        ex(x - 4.4, -L / 2, x + 4.4, -L / 2 + 8.0)
    ex(-1.7 - 7.0, -L / 2, -1.7 + 7.0, -L / 2 + 17.0)            # USB
    ex(-39.4 - 5.8, -L / 2, -39.4 + 5.8, -L / 2 + 13.5)          # DC jack
    ex(-21.5, -22.0, 8.0, 3.2)                                   # FPGA
    ex(-33.6, -18.6, -24.2, 0.6)                                 # JTAG
    for z, x0, x1 in ((-31.3, 22.0, 44.5), (-54.5, 22.0, 41.5)):
        ex(x0, z - 2.0, x1, z + 2.0)                             # GPSDO sockets
    ex(24.8, -62.6, 30.7, -55.6); ex(-18.6, -67.0, -12.6, -61.4)  # buttons
    for x, z in ((-46.85, -62.95), (46.85, -62.95), (-46.85, 57.35), (46.85, 57.35)):
        ex(x - 3.6, z - 3.6, x + 3.6, z + 3.6)
    ex(-11.4, 8.6, 7.8, 17.9)                                    # serial label
    excl_mech = excl.copy()                                      # what covers the artwork
    for r in ((17.5, 11.3, 25.6, 19.7), (-32.3, 13.8, -24.7, 21.4), (27.2, 11.3, 32.8, 18.7), (35.2, 9.2, 45.0, 18.7)):
        ex(*r)                                                   # silkscreen logos and a text block
    excl_logo = excl.copy()
    ex(-50, -L / 2, -47.0, L / 2); ex(47.0, -L / 2, 50, L / 2)   # edge rails
    ex(-50, L / 2 - 1.5, 50, L / 2); ex(-50, -L / 2, 50, -L / 2 + 1.5)
    ex(-47.0, -L / 2, -33.0, -L / 2 + 14.0)                      # round the DC jack
    for x, z in [(x, 64.05) for x in (43.9, 36.8, 23.7, 16.5, -1.8, -8.9, -22.1, -29.3)] +                 [(x, -63.95) for x in (31.7, 24.6, -24.9, -32.1)]:
        ex(x - 1.9, z - 3.6, x + 1.9, z + 3.6)                   # plated slots
    for (x0, z0, x1, z1), gr, gf in [((16.1, -19.35, 46.7, 10.35), [(18.0, 19.9), (25.7, 27.5)], []),
                                     ((-21.1, -57.45, 14.7, 10.35), [(-6.4, 0.3)], []),
                                     ((-46.6, 21.95, 46.7, 76.35), [], [(27.1, 38.4), (6.8, 18.2), (-18.6, -7.3), (-39.1, -29.8)])]:
        ex(x0 - 1.3, z0 - 1.3, x1 + 1.3, z0 + 1.3); ex(x0 - 1.3, z1 - 1.3, x1 + 1.3, z1 + 1.3)   # frame strips
        ex(x0 - 1.3, z0 - 1.3, x0 + 1.3, z1 + 1.3); ex(x1 - 1.3, z0 - 1.3, x1 + 1.3, z1 + 1.3)
    strips = excl & ~excl_logo                                   # rails, slots, frames: drawn crisp by build_models

    # shielded power inductors (grey, textured, which colour rules miss): read off the photo
    found = []
    for x, z, c in ((-27.75, -27.65, (150, 150, 146)), (-41.0, -28.3, (150, 150, 146)),
                    (-26.6, -44.0, (78, 80, 80)), (-40.4, -44.8, (150, 150, 146))):
        found.append(dict(kind='inductor', x=x, z=z, sx=5.4, sz=5.4, h=2.4, col=list(c)))
        ex(x - 3.0, z - 3.0, x + 3.0, z + 3.0)

    # yellow tantalum capacitors: compact gold-coloured blocks
    labs, n = label(((cls == 3) & ~excl)[::2, ::2])
    for i in range(1, n + 1):
        ys, xs = np.nonzero(labs == i)
        if len(ys) < 20:
            continue
        x0, x1, y0, y1 = xs.min() * 2, xs.max() * 2 + 2, ys.min() * 2, ys.max() * 2 + 2
        sx, sz = (x1 - x0) / S, (y1 - y0) / S
        if min(sx, sz) >= 2.4 and len(ys) * 4 / ((x1 - x0) * (y1 - y0)) > 0.55:
            x, z = to_mm((x0 + x1) / 2, (y0 + y1) / 2)
            found.append(dict(kind='tantalum', x=x, z=z, sx=sx, sz=sz, h=1.9))
            excl[y0:y1, x0:x1] = True

    # black chips, then grey power inductors, each found on its own colour first
    def solid(mask, minsize, minfill, kind, h_of):
        m = np.asarray(Image.fromarray((mask * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MaxFilter(3))) > 127
        labs_, n_ = label(m[::2, ::2])
        for i in range(1, n_ + 1):
            ys, xs = np.nonzero(labs_ == i)
            if len(ys) < 12:
                continue
            x0, x1, y0, y1 = xs.min() * 2, min(xs.max() * 2 + 2, Wp), ys.min() * 2, min(ys.max() * 2 + 2, H)
            sx, sz = (x1 - x0) / S, (y1 - y0) / S
            if min(sx, sz) < minsize or len(ys) * 4 / ((x1 - x0) * (y1 - y0)) < minfill or max(sx, sz) > 3.2 * min(sx, sz):
                continue
            x, z = to_mm((x0 + x1) / 2, (y0 + y1) / 2)
            mean = col[y0:y1, x0:x1].reshape(-1, 3).mean(0)
            found.append(dict(kind=kind, x=x, z=z, sx=sx, sz=sz, h=h_of(sx, sz), col=[int(c) for c in mean]))
            excl[max(0, y0 - 2):y1 + 2, max(0, x0 - 2):x1 + 2] = True
    solid((cls == 6) & ~excl, 1.6, 0.5, 'ic', lambda a, b: 0.9 if max(a, b) < 4.2 else 1.1)

    # everything that is not bare board: chips, inductors, clusters of passives
    part = np.isin(cls, (0, 5, 6, 7)) & ~excl
    part = np.asarray(Image.fromarray((part * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.MinFilter(3))) > 127
    labs, n = label(part[::2, ::2])
    passives, holes = [], []
    rng = np.random.default_rng(7)
    cluster = np.zeros_like(cls, bool)
    for i in range(1, n + 1):
        ys, xs = np.nonzero(labs == i)
        if len(ys) < 2:
            continue
        x0, x1, y0, y1 = xs.min() * 2, min(xs.max() * 2 + 2, Wp), ys.min() * 2, min(ys.max() * 2 + 2, H)
        bm = (labs[ys.min():ys.max() + 1, xs.min():xs.max() + 1] == i).repeat(2, 0).repeat(2, 1)[:y1 - y0, :x1 - x0]
        sx, sz = (x1 - x0) / S, (y1 - y0) / S
        area = len(ys) * 4 / S ** 2
        fill = area / max(sx * sz, 1e-6)
        sub = cls[y0:y1, x0:x1][bm]
        frac = {k: float((sub == k).mean()) for k in (0, 5, 6, 7)}
        x, z = to_mm((x0 + x1) / 2, (y0 + y1) / 2)
        mean = col[y0:y1, x0:x1].reshape(-1, 3).mean(0)
        if max(sx, sz) < 1.3 and frac[6] > 0.5:   # a drilled hole in a pad
            holes.append((x, z, max(sx, sz) / 2))
            continue
        if min(sx, sz) >= 1.8 and fill > 0.55 and max(sx, sz) <= 6.0 and max(sx, sz) <= 2.5 * min(sx, sz):
            if frac[6] > 0.45:
                kind, h = 'ic', (0.9 if max(sx, sz) < 4.2 else 1.1)
            elif frac[5] > 0.4 and min(sx, sz) >= 3.0:
                kind, h = 'inductor', 2.4
            else:
                kind, h = 'block', 1.0
            found.append(dict(kind=kind, x=x, z=z, sx=sx, sz=sz, h=h, col=[int(c) for c in mean]))
            continue
        cluster[y0:y1, x0:x1] |= bm

    # small parts: greedy picks where the photo shows a part body, at 0402 / 0603 size, never overlapping
    body = np.where(cls == 7, 1.0, 0) + np.where(cls == 6, 0.85, 0) + np.where(cls == 5, 0.75, 0) +         np.where(cls == 4, 0.7, 0) + np.where(cls == 0, 0.55, 0)
    near = np.asarray(Image.fromarray(((cluster | (part & ~excl)) * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(5))) > 127
    body = body * (near & ~excl)

    def boxmean(a, bh, bw):
        c = np.pad(a, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
        out = np.zeros_like(a)
        hh, ww = a.shape[0] - bh + 1, a.shape[1] - bw + 1
        out[bh // 2:bh // 2 + hh, bw // 2:bw // 2 + ww] = (c[bh:, bw:] - c[:-bh, bw:] - c[bh:, :-bw] + c[:-bh, :-bw]) / (bh * bw)
        return out
    cands = []
    for (pl, pw, thr) in ((1.6, 0.8, 0.66), (1.0, 0.5, 0.55)):
        for az in (False, True):
            bh, bw = (int(pl * S), int(pw * S)) if az else (int(pw * S), int(pl * S))
            m_ = boxmean(body, bh, bw)
            ys, xs = np.nonzero(m_ > thr)
            for y, x in zip(ys, xs):
                cands.append((m_[y, x] + (0.05 if pl > 1.2 else 0), x, y, pl, pw, az))
    cands.sort(key=lambda c: -c[0])
    occ = np.zeros_like(cls, bool)
    for v, x, y, pl, pw, az in cands:
        sx, sz = (pw, pl) if az else (pl, pw)
        a0, a1 = int(x - sx * S / 2 - 2), int(x + sx * S / 2 + 2)
        b0, b1 = int(y - sz * S / 2 - 2), int(y + sz * S / 2 + 2)
        if a0 < 0 or b0 < 0 or occ[b0:b1, a0:a1].any():
            continue
        occ[b0:b1, a0:a1] = True
        c = cls[b0 + 2:b1 - 2, a0 + 2:a1 - 2]
        kind = 'resistor' if (c == 6).mean() > 0.35 else 'mlcc'
        px, pz = to_mm(x, y)
        passives.append((round(float(px), 2), round(float(pz), 2), sx, sz, kind, bool(az)))

    # tidy them the way a placement machine leaves a board: neighbours share one orientation, positions sit on a
    # 0.25 mm grid, and nothing overlaps
    P_ = np.array([(q[0], q[1]) for q in passives]) if passives else np.zeros((0, 2))
    tidy = []
    for i, (x, z, sx, sz, kind, az) in enumerate(passives):
        d = np.hypot(P_[:, 0] - x, P_[:, 1] - z)
        near = [passives[j][5] for j in np.nonzero(d < 2.6)[0]]
        az2 = sum(near) * 2 >= len(near)
        pl, pw = max(sx, sz), min(sx, sz)
        sx2, sz2 = (pw, pl) if az2 else (pl, pw)
        tidy.append((round(x * 4) / 4, round(z * 4) / 4, sx2, sz2, kind, bool(az2)))
    passives, acc = [], []
    for q in tidy:
        x, z, sx, sz = q[:4]
        r = (x - sx / 2 - 0.15, z - sz / 2 - 0.15, x + sx / 2 + 0.15, z + sz / 2 + 0.15)
        if any(r[0] < o[2] and r[2] > o[0] and r[1] < o[3] and r[3] > o[1] for o in acc):
            continue
        acc.append(r)
        passives.append(q)

    part_px = np.zeros_like(cls, bool)              # no silkscreen on top of the parts found
    for f in found:
        a, b = P(f['x'] + f['sx'] / 2, f['z'] + f['sz'] / 2), P(f['x'] - f['sx'] / 2, f['z'] - f['sz'] / 2)
        part_px[max(0, a[1]):b[1], max(0, a[0]):b[0]] = True
    for x, z, sx, sz, k, az in passives:
        a, b = P(x + sx / 2, z + sz / 2), P(x - sx / 2, z - sz / 2)
        part_px[max(0, a[1]):b[1], max(0, a[0]):b[0]] = True

    # texture masks, turned to the board texture's orientation (row 0 = rear edge, column 0 = x -50)
    os.makedirs(OUT, exist_ok=True)

    def save(mask, name, blur=1.2, thr=110):
        m = Image.fromarray((mask * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(blur))
        m = m.point(lambda v: 255 if v > thr else 0).rotate(180)
        m.save(os.path.join(OUT, name), optimize=True)
    save(cls == 2, 'copper.png', 2.6, 120)
    def drop_small(mask, min_px, blobs=False):      # remove isolated specks; strokes, outlines and pads are larger
        lab, n = label(mask)
        if n == 0:
            return mask
        size = np.bincount(lab.ravel())
        keep = size >= min_px
        if blobs:                                   # and small solid blobs (tin glints): silkscreen strokes are thin
            ys, xs = np.nonzero(lab)
            ids = lab[ys, xs]
            x0 = np.full(n + 1, 1 << 30); x1 = np.zeros(n + 1, int); y0 = np.full(n + 1, 1 << 30); y1 = np.zeros(n + 1, int)
            np.minimum.at(x0, ids, xs); np.maximum.at(x1, ids, xs); np.minimum.at(y0, ids, ys); np.maximum.at(y1, ids, ys)
            w, h = x1 - x0 + 1, y1 - y0 + 1
            fill = size / np.maximum(w * h, 1)
            keep &= ~((np.maximum(w, h) < 22) & (fill > 0.5))
        if blobs == 'outlines':                     # only long strokes and large shapes survive
            keep &= np.maximum(w, h) >= 26
        keep[0] = False
        return keep[lab]
    save(drop_small((cls == 3) & ~excl_mech & ~strips, 24), 'gold.png', 0.9)
    q = rgb.astype(int)                              # silkscreen: lighter than its surroundings, near-white or pale green
    lum = q.mean(-1)
    bg = np.asarray(Image.fromarray(lum.astype(np.uint8)).filter(ImageFilter.BoxBlur(10))).astype(int)
    silk = (q[..., 0] > 105) & (q[..., 2] > 105) & (q[..., 1] > 150) & (lum - bg > 28)
    near_part = np.asarray(Image.fromarray((part_px * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(13))) > 127
    save(drop_small(silk & (cls != 3) & ~excl_mech & ~strips & ~near_part, 20, blobs='outlines'), 'silk.png', 0.5, 100)

    # silkscreen words (designators, port names): characters merged along a line into word boxes, for re-setting
    # as crisp type. Boxes are in trace pixels (8 per mm); 'vertical' words run along z.
    silk_all = silk & (cls != 3) & ~excl_mech & ~strips

    def smear(m, k, axis):
        out = m.copy()
        for d in range(1, k + 1):
            out[(slice(None), slice(d, None)) if axis else (slice(d, None), slice(None))] |= m[(slice(None), slice(None, -d)) if axis else (slice(None, -d), slice(None))]
            out[(slice(None), slice(None, -d)) if axis else (slice(None, -d), slice(None))] |= m[(slice(None), slice(d, None)) if axis else (slice(d, None), slice(None))]
        return out
    words, taken = [], np.zeros_like(silk_all)
    for vertical in (False, True):
        lab, n = label(smear(silk_all & ~taken, 4, 0 if vertical else 1))
        if n == 0:
            continue
        ys, xs = np.nonzero(lab)
        ids = lab[ys, xs]
        x0 = np.full(n + 1, 1 << 30); x1 = np.zeros(n + 1, int); y0 = np.full(n + 1, 1 << 30); y1 = np.zeros(n + 1, int)
        np.minimum.at(x0, ids, xs); np.maximum.at(x1, ids, xs); np.minimum.at(y0, ids, ys); np.maximum.at(y1, ids, ys)
        for i in range(1, n + 1):
            w, h = x1[i] - x0[i] + 1, y1[i] - y0[i] + 1
            along, across = (h, w) if vertical else (w, h)
            if not (5 <= across <= 16 and along >= 1.3 * across and along <= 110):
                continue
            box = silk_all[y0[i]:y1[i] + 1, x0[i]:x1[i] + 1]
            fill = box.mean()
            if not (0.12 <= fill <= 0.7):
                continue
            taken[y0[i]:y1[i] + 1, x0[i]:x1[i] + 1] = True
            cx, cz = to_mm((x0[i] + x1[i] + 1) / 2, (y0[i] + y1[i] + 1) / 2)
            words.append(dict(id=len(words), x=round(float(cx), 2), z=round(float(cz), 2), along=round(along / S, 2),
                              across=round(across / S, 2), vertical=vertical, px=[int(x0[i]), int(y0[i]), int(x1[i]) + 1, int(y1[i]) + 1]))
    json.dump(words, open(os.path.join(OUT, 'words_raw.json'), 'w'), indent=0)
    print(len(words), 'silkscreen words')
    json.dump(dict(source_px_per_mm=[SU, SV], parts=found, passives=passives,
                   holes=[(round(x, 2), round(z, 2), round(r, 2)) for x, z, r in holes]),
              open(os.path.join(OUT, 'trace.json'), 'w'), indent=0)
    print(len(found), 'parts', len(passives), 'passives', len(holes), 'holes')
    for k in ('ic', 'inductor', 'tantalum', 'block'):
        print(' ', k, sum(f['kind'] == k for f in found))


if __name__ == '__main__':
    main()
