"""Turn the lab's two photos of its own USRP B210 (top and underside) into the board textures and part list that
tools/build_b210.py builds the 3D model from.

    python -I tools/b210_photo.py <top photo> <underside photo>     ->  tools/b210_photo/

Both photos are the lab's 960 x 1280 phone shots: top side with the RF edge up, underside flipped left-right (RF
edge still up). Each is rectified from the board's four corners (found on the photos, CORNERS) to a straight-down
view at 12 px per mm, the additive glare of the ceiling lights is taken off the solder mask, and the result is
written in the orientation the model's UVs use. Small parts are then found on the same images, so every 3D part
sits exactly on its own picture:

    top.jpg / bottom.jpg            colour, as photographed (glare removed)
    top_mr.png / bottom_mr.png      glTF metallic-roughness (gold pads metallic, solder mask glossy)
    top_nrm.png / bottom_nrm.png    normal map from the photo (silkscreen, pads, edges of parts)
    parts.json                      {'top': [...], 'bottom': [...]}: x, z, sx, sz (mm), h (mm), kind, colour

Close-ups of parts of the board (detail_top_*.webp / detail_bottom_*.webp here, taken like the main photos) are
found on the board by their features and blended in at their own resolution, so their fine print stays sharp.
"""
import json
import math
import os
import sys

import cv2
import numpy as np

W, L, S = 100.0, 154.7, 12                      # board mm, px per mm
OW, OH = int(W * S), int(L * S)
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'b210_photo')

# board corners on the photos (TL, TR, BR, BL as photographed), from line fits to the board's edges between the
# connectors
CORNERS = {'top': [(173.31, 154.76), (792.67, 150.62), (794.46, 1115.27), (172.91, 1116.63)],
           'bottom': [(180.75, 134.05), (819.57, 119.78), (831.58, 1139.23), (165.53, 1142.62)]}

# areas whose look is kept exactly as photographed (labels, stickers, the FPGA lid), in model mm: x0, z0, x1, z1
PROTECT = {'top': [(-17.5, 9.5, 18.0, 22.5), (-8.5, -35.5, -0.5, -26.0), (38.0, 35.5, 46.0, 52.0), (-16.5, -21.5, 8.0, 3.5)],
           'bottom': [(35.0, 22.0, 43.5, 42.0)]}

# what tools/build_b210.py models itself (connectors, sockets, the big packages): no auto-detected parts there
OWN = {'top': [(-50, -77.35, 50, -64.5), (-50, 64.0, 50, 77.35),                    # connector edges
               (-16.5, -21.5, 8.0, 3.5), (-9.0, -53.5, 3.0, -41.5), (4.5, -49.5, 12.2, -41.2),   # FPGA, FX3, U700
               (-5.6, 29.0, 5.6, 40.4), (-11.0, 44.0, 14.0, 50.5),                  # AD9361 and its four inductors
               (-44.5, -59.5, -37.5, -53.0), (-31.0, -59.5, -24.0, -53.5), (-44.5, -42.5, -38.0, -36.5), (-31.0, -41.5, -25.0, -35.5),
               (-46.5, -15.0, -37.5, 13.0), (-31.5, -27.5, -22.5, -8.0), (-30.0, -5.0, -22.5, 9.5),   # J502, J503, J504
               (21.0, -55.0, 45.5, -26.5), (-19.0, -67.0, -12.5, -60.5), (24.5, -61.0, 31.0, -54.0),  # GPSDO, buttons
               (-17.5, 9.5, 18.0, 22.5), (-8.5, -35.5, -0.5, -26.0), (38.0, 35.5, 46.0, 52.0)],       # stickers
       'bottom': [(-50, -77.35, 50, -67.0), (-50, 70.0, 50, 77.35),
                  (-43.5, -36.5, -38.0, -26.5), (-37.5, -37.0, -26.0, -31.5), (-43.5, -51.0, -38.0, -41.0), (-36.0, -72.0, -28.5, -68.0),
                  (-22.5, -61.0, -12.5, -51.5), (35.0, 22.0, 43.5, 42.0),
                  (-29.5, -24.0, -24.0, -8.0), (21.0, -54.0, 45.0, -26.0)]}


def mm_to_px(side, x, z):
    """model mm -> pixel of the written texture. top: row 0 = rear edge, column 0 = x -50 (the photo turned 180
    degrees); bottom: row 0 = front edge, column 0 = x -50 (as photographed, the board being flipped left-right)."""
    if side == 'top':
        return (x + W / 2) * S, (z + L / 2) * S
    return (x + W / 2) * S, (L / 2 - z) * S


def px_to_mm(side, c, r):
    if side == 'top':
        return c / S - W / 2, r / S - L / 2
    return c / S - W / 2, L / 2 - r / S


def rectify(path, corners):
    im = cv2.imread(path, cv2.IMREAD_COLOR)
    M = cv2.getPerspectiveTransform(np.float32(corners), np.float32([(0, 0), (OW, 0), (OW, OH), (0, OH)]))
    return cv2.warpPerspective(im, M, (OW, OH), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)[..., ::-1].astype(float)


def blur(x, r):
    return cv2.GaussianBlur(x.astype(np.float32), (0, 0), r)


def deglare(a, protect):
    """Ceiling-light glare is close to additive white. Estimate it on the solder mask from the red channel (the
    mask's darkest), take it off the mask; where the photo clipped, use the mask's colour plus the photo's detail."""
    R, G, B = a[..., 0], a[..., 1], a[..., 2]
    green = (G > R + 12) & (G > B + 4)
    base_r = np.median(R[green])
    k = 6
    hs, ws = a.shape[0] // k, a.shape[1] // k
    Rs = R[:hs * k, :ws * k].reshape(hs, k, ws, k).transpose(0, 2, 1, 3).reshape(hs, ws, -1)
    Ms = green[:hs * k, :ws * k].reshape(hs, k, ws, k).transpose(0, 2, 1, 3).reshape(hs, ws, -1)
    with np.errstate(all='ignore'):
        import warnings
        warnings.simplefilter('ignore')
        loc = np.nanpercentile(np.where(Ms, Rs, np.nan), 40, axis=2)
    ok = ~np.isnan(loc)
    l0 = np.where(ok, loc, 0)
    for r in (2, 4, 8, 16):                       # fill the gaps (chips, labels) from the surroundings
        wgt = blur(ok.astype(float), r)
        l0 = np.where(ok, l0, blur(l0, r) / np.maximum(wgt, 1e-6))
        ok = ok | (wgt > 1e-3)
    g = np.clip(blur(l0, 1.0) - base_r, 0, 225 - base_r)
    g = cv2.resize(g, (a.shape[1], a.shape[0]), interpolation=cv2.INTER_CUBIC)
    out = a - g[..., None] * np.array([1.0, 1.15, 1.05])
    lum = a.mean(-1)
    hp = lum - blur(lum, 3)
    base = np.median(a[green & (g < 5)], axis=0)
    w = np.clip((a.min(-1) - 150) / 60, 0, 1) * np.clip((g - 50) / 40, 0, 1)
    out = out * (1 - w[..., None]) + (base[None, None, :] + 0.5 * hp[..., None]) * w[..., None]
    mx, mn = a.max(-1), a.min(-1)
    out = np.where(((mn > 150) & ((mx - mn) < 40) & (g < 95))[..., None], a, out)
    wm = np.clip((G - R - 2) / 10, 0, 1)          # only the solder mask is corrected
    for x0, y0, x1, y1 in protect:
        wm[int(y0):int(y1), int(x0):int(x1)] = 0
    return np.clip(a * (1 - wm[..., None]) + out * wm[..., None], 0, 255)


def classes(a):
    R, G, B = a[..., 0], a[..., 1], a[..., 2]
    mx, mn = a.max(-1), a.min(-1)
    green = (G - np.maximum(R, B) > 12)
    gold = (R > 130) & (G > 105) & (B < 120) & (R - B > 45) & (G - B > 25)
    white = (mn > 165) & (mx - mn < 45)
    return green, gold, white


def maps(a):
    """metallic-roughness and normal maps from the photo."""
    green, gold, white = classes(blur(a, 0.8))
    h, w = green.shape
    mr = np.zeros((h, w, 3), np.uint8)
    rough = np.full((h, w), 0.34)                 # LPI solder mask: glossy
    rough[gold] = 0.3
    rough[white] = 0.62
    rough[~green & ~gold & ~white] = 0.5
    metal = np.where(gold, 1.0, 0.0)
    mr[..., 1] = (blur(rough, 0.7) * 255).astype(np.uint8)
    mr[..., 2] = (blur(metal, 0.7) * 255).astype(np.uint8)
    lum = a.mean(-1) / 255
    height = 0.25 * white + 0.2 * gold + 0.3 * (~green & ~gold & ~white)   # real steps only: the mask itself is smooth
    height = blur(height.astype(np.float32), 1.6)
    gx = cv2.Sobel(height, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(height, cv2.CV_32F, 0, 1, ksize=3)
    st = 0.4
    n = np.dstack([-gx * st, -gy * st, np.ones_like(gx)])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    nrm = ((n * 0.5 + 0.5) * 255).astype(np.uint8)
    return mr, nrm


def find_parts(a, side):
    """Small parts: compact blobs that are neither solder mask, gold nor silkscreen, 0.6 - 9 mm across."""
    green, gold, white = classes(blur(a, 0.8))
    part = ~green & ~gold & ~white
    part = cv2.morphologyEx(part.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    own = np.zeros_like(part)
    for x0, z0, x1, z1 in OWN[side]:
        c0, r0 = mm_to_px(side, x0, z0); c1, r1 = mm_to_px(side, x1, z1)
        own[int(min(r0, r1)):int(max(r0, r1)) + 1, int(min(c0, c1)):int(max(c0, c1)) + 1] = 1
    m = 3 * S                                       # the plated rails along the long edges
    own[:, :m] = 1; own[:, -m:] = 1; own[:m] = 1; own[-m:] = 1
    part[own > 0] = 0
    n, lab, st, cen = cv2.connectedComponentsWithStats(part, connectivity=4)
    out = []
    for k in range(1, n):
        x, y, w, h, area = st[k]
        sx, sz = w / S, h / S
        if min(sx, sz) < 0.55 or max(sx, sz) > 9.0 or area / (w * h) < 0.55 or max(sx, sz) / min(sx, sz) > 3.5:
            continue
        col = np.median(a[lab == k], axis=0)
        p = max(3, int(0.45 * S))                     # plated holes: a dark centre ringed with gold
        ring = gold[max(0, y - p):y + h + p, max(0, x - p):x + w + p]
        if ring.mean() > 0.22 and col.max() < 90:
            continue
        cx, cz = px_to_mm(side, x + w / 2, y + h / 2)
        if col.max() < 60 and min(sx, sz) < 1.0:      # thin dark slivers: shadows in openings, not parts
            continue
        if any(abs(cx - hx) < 2.6 and abs(cz - hz) < 3.2 for hx, hz, _ in HOLES):   # through-holes, both faces
            continue
        big = min(sx, sz) >= 2.8
        hgt = 0.95 if big else (0.45 if max(sx, sz) < 1.3 else (0.6 if max(sx, sz) < 2.2 else 0.85))
        out.append(dict(x=round(cx, 2), z=round(cz, 2), sx=round(sx, 2), sz=round(sz, 2), h=hgt,
                        kind='ic' if big else 'smd', col=[int(c) for c in col]))
    return out


def find_holes(a, approx):
    """Refine the holes' positions on the top photo: the dark opening nearest each approximate position.
    approx: (x, z, kind) in mm; returns x, z, half sizes (mm)."""
    dark = (a.max(-1) < 80).astype(np.uint8)
    bright = (a.min(-1) > 165).astype(np.uint8)       # the mounting holes show the white table through them
    out = []
    for x, z, kind in approx:
        c, r = mm_to_px('top', x, z)
        rad = int(2.6 * S)
        c0, r0 = int(c) - rad, int(r) - rad
        win = (bright if kind == 'mount' else dark)[max(r0, 0):r0 + 2 * rad, max(c0, 0):c0 + 2 * rad]
        n, lab, st, cen = cv2.connectedComponentsWithStats(win, connectivity=4)
        best = None
        for k in range(1, n):
            w, h, area = st[k][2], st[k][3], st[k][4]
            if area < (0.6 * S) ** 2 or max(w, h) > 4.2 * S:
                continue
            d = math.hypot(cen[k][0] - rad, cen[k][1] - rad)
            if best is None or d < best[0]:
                best = (d, cen[k], w, h)
        if best is None or best[0] > 2.2 * S:
            out.append(dict(x=x, z=z, kind=kind, found=False))
            continue
        _, (cx, cy), w, h = best
        hx, hz = px_to_mm('top', max(c0, 0) + cx, max(r0, 0) + cy)
        out.append(dict(x=round(hx, 2), z=round(hz, 2), hx=round(w / S / 2, 2), hz=round(h / S / 2, 2), kind=kind, found=True))
    return out


HOLES = [(-46.85, -62.95, 'mount'), (46.85, -62.95, 'mount'), (-46.85, 57.35, 'mount'), (46.85, 57.35, 'mount')] +         [(x, 64.05, 'slot') for x in (43.9, 36.8, 23.7, 16.5, -1.8, -8.9, -22.1, -29.3)]


# printed names set again in clean type over the photo: text, x0, z0, x1, z1 (mm), reading angle (0 = along the
# front edge with the RF edge up, 90 = bottom to top), bold
TEXTS = [('RF B: TX/RX', 27.1, 69.0, 38.75, 70.85, 0, False), ('RF B: RX2', 10.4, 69.0, 18.2, 70.85, 0, False),
         ('RF A: RX2', -14.8, 69.0, -7.3, 70.85, 0, False), ('RF A: TX/RX', -39.6, 69.0, -27.9, 70.85, 0, False),
         ('USRP', 10.4, 17.7, 20.8, 21.5, 0, False),
         ('PPS', -14.2, -75.0, -11.7, -70.0, 90, False), ('10MHz', 22.2, -76.2, 24.4, -69.0, 90, False),
         ('GPS ANT', 38.9, -69.0, 42.2, -57.35, 90, False)]
SILK = (226, 230, 224)


def sharpen_top(a, prot_mm, side='top'):
    """The top colour map at twice the resolution: Lanczos, a light unsharp mask, silkscreen re-cut as crisp white on
    the mask, the large printed names set again in type. a: top texture (row 0 = rear edge), float RGB."""
    from PIL import Image, ImageDraw, ImageFont
    k = 2
    up = cv2.resize(a.astype(np.float32), None, fx=k, fy=k, interpolation=cv2.INTER_LANCZOS4)
    up = np.clip(up + 0.6 * (up - blur(up, 1.4)), 0, 255)
    S2 = S * k
    u8 = up.astype(np.uint8)
    bg = cv2.medianBlur(u8, 13).astype(np.float32)
    mn = up.min(-1)
    t = np.clip((mn - 75) / 85, 0, 1)
    alpha = t * t * (3 - 2 * t)
    bgg = (bg[..., 1] > bg[..., 0] + 14) & (bg[..., 1] > bg[..., 2] + 2) & (bg.max(-1) < 190)
    near = cv2.dilate((alpha > 0.25).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    zone = (bgg & near).astype(np.float32)
    for x0, z0, x1, z1 in prot_mm:
        c0, r0 = mm_to_px(side, x0, z0); c1, r1 = mm_to_px(side, x1, z1)
        zone[int(min(r0, r1) * k):int(max(r0, r1) * k), int(min(c0, c1) * k):int(max(c0, c1) * k)] = 0
    zone = blur(zone, 1.0)
    a2 = alpha * zone
    clean = bg * (1 - a2[..., None]) + np.array(SILK)[None, None, :] * a2[..., None]
    up = up * (1 - zone[..., None]) + clean * zone[..., None]
    if side != 'top':
        return up
    # the names, in the photo's reading orientation (RF edge up = this map turned 180 degrees)
    ru = np.ascontiguousarray(up[::-1, ::-1]).astype(np.uint8)
    H, Wd = ru.shape[:2]
    rpx = lambda x, z: ((W / 2 - x) * S2, (L / 2 - z) * S2)
    for txt, x0, z0, x1, z1, ang, bold in TEXTS:
        c0, r0 = rpx(x1, z1); c1, r1 = rpx(x0, z0)
        e = int(1.6 * S2)                          # find the printed word itself near where it was measured
        sc0, sr0 = max(int(c0) - e, 0), max(int(r0) - e, 0)
        win = ru[sr0:int(r1) + e, sc0:int(c1) + e].astype(int)
        wm = (win.min(-1) > 120) & ((win.max(-1) - win.min(-1)) < 70)
        wm = cv2.morphologyEx(wm.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
        n_, lab_, st_, _ = cv2.connectedComponentsWithStats(wm)
        cx_, cy_ = (c0 + c1) / 2 - sc0, (r0 + r1) / 2 - sr0
        keep = [i for i in range(1, n_) if st_[i][4] > 30 and
                abs(st_[i][0] + st_[i][2] / 2 - cx_) < (c1 - c0) / 2 + e * 0.6 and abs(st_[i][1] + st_[i][3] / 2 - cy_) < (r1 - r0) / 2 + e * 0.6]
        if keep:
            xs = [st_[i][0] for i in keep] + [st_[i][0] + st_[i][2] for i in keep]
            ys = [st_[i][1] for i in keep] + [st_[i][1] + st_[i][3] for i in keep]
            c0, c1, r0, r1 = sc0 + min(xs), sc0 + max(xs), sr0 + min(ys), sr0 + max(ys)
        c0, r0, c1, r1 = int(c0) - 4, int(r0) - 4, int(c1) + 4, int(r1) + 4
        box = ru[r0:r1, c0:c1]
        m = (box.min(-1) > 85).astype(np.uint8)
        m = cv2.dilate(m, np.ones((7, 7), np.uint8))
        ru[r0:r1, c0:c1] = cv2.inpaint(box, m, 5, cv2.INPAINT_TELEA)
        bw, bh = c1 - c0 - 8, r1 - r0 - 8
        lw, lh = (bw, bh) if ang == 0 else (bh, bw)
        fpath = os.path.join(os.environ.get('WINDIR', 'C:/Windows'), 'Fonts', 'arialbd.ttf' if bold else 'arial.ttf')
        size = 10
        while True:
            f = ImageFont.truetype(fpath, size + 1)
            l, tp, rr, bb = f.getbbox(txt)
            if rr - l > lw or bb - tp > lh * 1.02:
                break
            size += 1
        f = ImageFont.truetype(fpath, size)
        l, tp, rr, bb = f.getbbox(txt)
        lab = Image.new('L', (rr - l + 4, bb - tp + 4), 0)
        ImageDraw.Draw(lab).text((2 - l, 2 - tp), txt, font=f, fill=255)
        if ang == 90:
            lab = lab.rotate(90, expand=True)
        la = np.asarray(lab, np.float32) / 255
        oy = r0 + 4 + (bh - la.shape[0]) // 2
        ox = c0 + 4 + (bw - la.shape[1]) // 2
        reg = ru[oy:oy + la.shape[0], ox:ox + la.shape[1]].astype(np.float32)
        la = la[:reg.shape[0], :reg.shape[1]]
        ru[oy:oy + la.shape[0], ox:ox + la.shape[1]] = (reg * (1 - la[..., None]) + np.array(SILK) * la[..., None]).astype(np.uint8)
    return ru[::-1, ::-1].astype(np.float32)


def add_details(col, side):
    """Close-up photos of parts of the board (tools/b210_photo/detail_<side>_*.webp|png|jpg), registered onto the
    colour map with SIFT and a RANSAC homography, colour-matched to it and feathered in: where a close-up exists
    the designators and fine print are the photo's own, at its resolution. col: colour map at 2 x S, float RGB, in
    the written orientation."""
    import glob
    files = sorted(glob.glob(os.path.join(OUT, f'detail_{side}_*.*')))
    if not files:
        return col
    flip = side == 'top'                          # close-ups are taken like the main photo: RF edge up
    ref = np.ascontiguousarray(col[::-1, ::-1] if flip else col).astype(np.uint8)
    sift = cv2.SIFT_create(8000)
    k2, d2 = sift.detectAndCompute(cv2.cvtColor(ref, cv2.COLOR_RGB2GRAY), None)
    out = ref.astype(np.float32)
    for f in files:
        det = cv2.imread(f, cv2.IMREAD_COLOR)[..., ::-1].copy()
        k1, d1 = sift.detectAndCompute(cv2.cvtColor(det, cv2.COLOR_RGB2GRAY), None)
        good = [a for a, b in cv2.BFMatcher().knnMatch(d1, d2, k=2) if a.distance < 0.75 * b.distance]
        if len(good) < 30:
            print('  ', os.path.basename(f), 'not placed: too few matches'); continue
        H, inl = cv2.findHomography(np.float32([k1[g.queryIdx].pt for g in good]), np.float32([k2[g.trainIdx].pt for g in good]),
                                    cv2.RANSAC, 4.0)
        if H is None or inl.sum() < 25:
            print('  ', os.path.basename(f), 'not placed: no consistent fit'); continue
        hw = (ref.shape[1], ref.shape[0])
        w = cv2.warpPerspective(det.astype(np.float32), H, hw, flags=cv2.INTER_LANCZOS4)
        m = cv2.warpPerspective(np.full(det.shape[:2], 255, np.uint8), H, hw, flags=cv2.INTER_NEAREST)
        inside = m > 0
        prot = []                                  # the close-up gets the same glare removal as the main photo
        for x0, z0, x1, z1 in PROTECT[side]:
            if flip:
                c0, r0, c1, r1 = (W / 2 - x1) * 2 * S, (L / 2 - z1) * 2 * S, (W / 2 - x0) * 2 * S, (L / 2 - z0) * 2 * S
            else:
                c0, r0, c1, r1 = (x0 + W / 2) * 2 * S, (L / 2 - z1) * 2 * S, (x1 + W / 2) * 2 * S, (L / 2 - z0) * 2 * S
            prot.append((c0, r0, c1, r1))
        small = cv2.resize(w, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
        fixed = deglare(small.astype(float), [tuple(v / 2 for v in r) for r in prot])
        corr = cv2.resize((fixed - small).astype(np.float32), hw, interpolation=cv2.INTER_LINEAR)
        w = np.clip(w + corr * inside[..., None], 0, 255)
        for c in range(3):                         # match the main photo's colour over the overlap
            a, b = w[..., c][inside], out[..., c][inside]
            w[..., c] = (w[..., c] - a.mean()) / max(a.std(), 1e-3) * b.std() + b.mean()
        ramp = int(1.5 * 2 * S)
        fm = np.clip(cv2.distanceTransform((m > 0).astype(np.uint8), cv2.DIST_L2, 5) / ramp, 0, 1)
        fm = fm * fm * (3 - 2 * fm)
        out = out * (1 - fm[..., None]) + np.clip(w, 0, 255) * fm[..., None]
        print('  ', os.path.basename(f), f'placed: {int(inl.sum())} matching points, {inside.mean() * 100:.0f} % of the face')
    return out[::-1, ::-1] if flip else out


def main():
    os.makedirs(OUT, exist_ok=True)
    parts = {}
    for side, path in (('top', sys.argv[1]), ('bottom', sys.argv[2])):
        a = rectify(path, CORNERS[side])
        if side == 'top':
            a = a[::-1, ::-1]                       # RF edge up as photographed -> rear edge at row 0
        prot = []
        for x0, z0, x1, z1 in PROTECT[side]:
            c0, r0 = mm_to_px(side, x0, z0); c1, r1 = mm_to_px(side, x1, z1)
            prot.append((min(c0, c1), min(r0, r1), max(c0, c1), max(r0, r1)))
        a = deglare(a, prot)
        mr, nrm = maps(a)
        col = sharpen_top(a, PROTECT[side], side)
        col = add_details(col, side)
        cv2.imwrite(os.path.join(OUT, f'{side}.jpg'), col[..., ::-1].astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 88])
        cv2.imwrite(os.path.join(OUT, f'{side}_mr.png'), mr[..., ::-1])
        cv2.imwrite(os.path.join(OUT, f'{side}_nrm.png'), nrm[..., ::-1])
        parts[side] = find_parts(a, side)
        if side == 'top':
            parts['holes'] = find_holes(a, HOLES)
            print(parts['holes'])
        print(side, len(parts[side]), 'parts')
    json.dump(parts, open(os.path.join(OUT, 'parts.json'), 'w'), indent=0)


if __name__ == '__main__':
    main()
