"""The lab's own DJI Neo, rebuilt from its photos (tools/neo_photo/).

    python -I tools/build_neo.py        ->  models/devices/dji-neo.glb   (then tools/bake_shadow.py dji-neo)

Measured on the photos (top view 28: 7.9 px per mm; bottom view 29: 4.34 px per mm) and DJI's spec sheet
(130 x 157 x 48.5 mm): the four guards are centred 45.3 mm either side and 30.2 mm fore and aft, 33.5 mm to the
outside of their bowls. Front is +z, x to the drone's left, y up.

  * guards: deep bowls with a flat 6 mm top lip; on top a grille of an inner ring, a small hub ring and an X of
    bars; a bar joins the front and rear guard on each side; underneath, three spokes hold the motor hub (grey,
    three screw holes) and a lower ring;
  * props: the lab's five-blade, translucent neon yellow-green props; black motors;
  * body: low at the tail, rising to a tall front with the camera in its nose; joined to the guards by webs.
    Its top and bottom faces carry the photos themselves (mode panel, icons, dji logo, rear button; battery and
    its labels, the two downward sensors, the camera's ribbed underside).
"""
import math
import os
import sys

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_models as bm                                # noqa: E402
from build_models import MM, Mesh                        # noqa: E402
import drone_parts as dp                                 # noqa: E402

PH = os.path.join(HERE, 'neo_photo')
CX, CZ, R = 45.3, 30.2, 33.5
# photo mappings, model mm -> photo px
TOP = dict(file='28.webp', k=7.9, c=(1056.5, 717.0), flip=False)      # image right = +z (front), up = +x
BOT = dict(file='29.webp', k=4.34, c=(517.0, 379.0), flip=True)       # seen from below: up = -x

bm.MATS.update({
    'neo_plastic': dict(c='#b4b5b1', m=0.0, r=0.62, ds=True),
    'neo_inner': dict(c='#a6a7a3', m=0.0, r=0.65, ds=True),
    'neo_dark': dict(c='#18191b', m=0.1, r=0.45, ds=True),
    'neo_motor': dict(c='#1c1d1f', m=0.5, r=0.4, ds=True),
    'neo_prop': dict(c='#c9f23c', m=0.0, r=0.25, a=0.82, ds=True),
    'neo_glass': dict(c='#050608', m=0.2, r=0.05, cc=1.0, ccr=0.0),
    'neo_top': dict(c='#e6e6e6', m=0.0, r=0.55, tex='neo_top_img', ds=True),
    'neo_bot': dict(c='#e6e6e6', m=0.0, r=0.55, tex='neo_bot_img', ds=True),
    'neo_word': dict(c='#ffffff', m=0.0, r=0.5, tex='neo_word_img', a=0.999),
})


def photo_uv(P, ph, W, H, crop):
    """model point (metres) -> uv in the cropped photo texture"""
    x, z = P[0] / MM, P[2] / MM
    u = ph['c'][0] + z * ph['k']
    v = ph['c'][1] + (x if ph['flip'] else -x) * ph['k']
    return [(u - crop[0]) / W, (v - crop[1]) / H]


def load(ph, pad_mm=8):
    im = cv2.imread(os.path.join(PH, ph['file']))
    half_w, half_h = (65 + pad_mm) * ph['k'], (80 + pad_mm) * ph['k']
    x0, y0 = int(max(0, ph['c'][0] - half_w)), int(max(0, ph['c'][1] - half_h))
    x1, y1 = int(min(im.shape[1], ph['c'][0] + half_w)), int(min(im.shape[0], ph['c'][1] + half_h))
    crop = im[y0:y1, x0:x1]
    if max(crop.shape[:2]) > 1400:
        s = 1400 / max(crop.shape[:2])
        crop = cv2.resize(crop, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
        W, H = (x1 - x0), (y1 - y0)
    else:
        W, H = crop.shape[1], crop.shape[0]
    return crop, (x0, y0), W, H


def split_faces(mesh, up_thresh=0.72):
    """top-facing, bottom-facing and side triangles of a mesh"""
    out = {'top': Mesh(), 'bot': Mesh(), 'side': Mesh()}
    for t in range(0, len(mesh.i), 3):
        ids = mesh.i[t:t + 3]
        ny = sum(mesh.n[k][1] for k in ids) / 3
        key = 'top' if ny > up_thresh else ('bot' if ny < -up_thresh else 'side')
        dst = out[key]
        b = len(dst.p)
        for k in ids:
            dst.p.append(mesh.p[k]); dst.n.append(mesh.n[k]); dst.uv.append([0.0, 0.0])
        dst.i += [b, b + 1, b + 2]
    return out


def frame_plate(step=0.5, y0=9.0, y1=16.0, r_edge=1.2):
    """The plate between the guards: cells of a fine grid inside |x| < 36, |z| < 27 but outside every bowl's
    opening (r < 31 round each hub), extruded from y0 to y1; outer walls only where a cell's neighbour is empty."""
    xs = np.arange(-36, 36 + 1e-6, step)
    zs = np.arange(-27, 27 + 1e-6, step)
    hubs = [(sx * CX, sz * CZ) for sx in (-1, 1) for sz in (-1, 1)]
    def inside(x, z):
        if abs(x) > 36 or abs(z) > 27:
            return False
        return all(math.hypot(x - hx, z - hz) > 31.0 for hx, hz in hubs)
    occ = np.array([[inside(x + step / 2, z + step / 2) for z in zs[:-1]] for x in xs[:-1]])
    m = Mesh()
    P = lambda x, y, z: [x * MM, y * MM, z * MM]
    def quad(q, n):
        b = len(m.p)
        m.p += q; m.n += [list(n)] * 4; m.uv += [[0.0, 0.0]] * 4
        m.i += [b, b + 1, b + 2, b, b + 2, b + 3]
    nx, nz = occ.shape
    for i in range(nx):                               # top and bottom: one strip per run of filled cells
        j = 0
        while j < nz:
            if not occ[i, j]:
                j += 1; continue
            k = j
            while k + 1 < nz and occ[i, k + 1]:
                k += 1
            x0, x1, z0, z1 = xs[i], xs[i + 1], zs[j], zs[k + 1]
            quad([P(x0, y1, z0), P(x0, y1, z1), P(x1, y1, z1), P(x1, y1, z0)], (0, 1, 0))
            quad([P(x0, y0, z0), P(x1, y0, z0), P(x1, y0, z1), P(x0, y0, z1)], (0, -1, 0))
            j = k + 1
    for i in range(nx):
        for j in range(nz):
            if not occ[i, j]:
                continue
            x0, x1, z0, z1 = xs[i], xs[i + 1], zs[j], zs[j + 1]
            for di, dj, n, q in ((-1, 0, (-1, 0, 0), [P(x0, y0, z0), P(x0, y0, z1), P(x0, y1, z1), P(x0, y1, z0)]),
                                 (1, 0, (1, 0, 0), [P(x1, y0, z1), P(x1, y0, z0), P(x1, y1, z0), P(x1, y1, z1)]),
                                 (0, -1, (0, 0, -1), [P(x1, y0, z0), P(x0, y0, z0), P(x0, y1, z0), P(x1, y1, z0)]),
                                 (0, 1, (0, 0, 1), [P(x0, y0, z1), P(x1, y0, z1), P(x1, y1, z1), P(x0, y1, z1)])):
                ii, jj = i + di, j + dj
                if not (0 <= ii < nx and 0 <= jj < nz and occ[ii, jj]):
                    quad(q, n)
    return m


def neo():
    P = []
    plastic, inner = 'neo_plastic', 'neo_inner'

    # ---------------- body: rear -> front (z, half width, top, bottom, squareness)
    body = dp.loft_z([(-58, 7.5, 21.5, 9.5, 2.8), (-55.5, 12.5, 24.5, 7.5, 3.4), (-50, 14.3, 26.0, 6.5, 4.2),
                      (-20, 14.5, 30.0, 6.2, 4.4), (8, 14.6, 36.5, 6.2, 4.4), (28, 14.8, 42.5, 6.2, 4.4),
                      (44, 14.9, 45.8, 6.4, 4.4), (54, 14.8, 46.6, 6.8, 4.4), (58.5, 14.4, 45.6, 7.8, 4.2),
                      (60.5, 13.2, 43.0, 10.0, 3.8)], 96)
    # the frame: one plate joining the four bowls round the body, its outline taken from the top photo's layout
    # (the space between the guards' outer walls, under and beside the body), rounded at its edges
    webs = frame_plate()
    top_img, top_off, TW, TH = load(TOP)
    bot_img, bot_off, BW, BH = load(BOT)
    images = {'neo_top_img': (cv2.imencode('.jpg', top_img, [cv2.IMWRITE_JPEG_QUALITY, 88])[1].tobytes(), 'image/jpeg'),
              'neo_bot_img': (cv2.imencode('.jpg', bot_img, [cv2.IMWRITE_JPEG_QUALITY, 88])[1].tobytes(), 'image/jpeg')}
    for name, mesh in (('Body', body), ('Frame', webs)):
        f = split_faces(mesh)
        f['top'].uv = [photo_uv(p, TOP, TW, TH, top_off) for p in f['top'].p]
        f['bot'].uv = [photo_uv(p, BOT, BW, BH, bot_off) for p in f['bot'].p]
        P.append((f'{name} top (photo)', 'neo_top', f['top']))
        P.append((f'{name} underside (photo)', 'neo_bot', f['bot']))
        P.append((f'{name} sides', plastic, f['side']))

    # ---------------- the NEO wordmark on both sides of the nose (dark grey, as photographed)
    from PIL import Image, ImageDraw, ImageFont
    wimg = Image.new('RGBA', (256, 96), (0, 0, 0, 0))
    f = ImageFont.truetype(os.path.join(os.environ.get('WINDIR', 'C:/Windows'), 'Fonts', 'segoeui.ttf'), 70)
    ImageDraw.Draw(wimg).text((128, 48), 'NEO', font=f, fill=(70, 72, 74, 255), anchor='mm')
    import io as _io
    buf = _io.BytesIO(); wimg.save(buf, 'PNG')
    images['neo_word_img'] = (buf.getvalue(), 'image/png')
    for sx in (-1, 1):
        w = Mesh()
        x = sx * 15.05
        zc, yc, L, H = 44.0, 27.0, 11.0, 4.1
        q = [[x * MM, (yc - H / 2) * MM, (zc - sx * L / 2) * MM], [x * MM, (yc - H / 2) * MM, (zc + sx * L / 2) * MM],
             [x * MM, (yc + H / 2) * MM, (zc + sx * L / 2) * MM], [x * MM, (yc + H / 2) * MM, (zc - sx * L / 2) * MM]]
        uvq = [[1, 1], [0, 1], [0, 0], [1, 0]] if sx > 0 else [[0, 1], [1, 1], [1, 0], [0, 0]]   # reads front-to-back from outside? see check
        w.add(q, [[sx, 0, 0]] * 4, bm._quad_idx(q, (sx, 0, 0)), uvq)
        P.append(('NEO wordmark', 'neo_word', w))

    # ---------------- camera in the nose: dark housing, lens
    dp.slab_panel(P, 'neo_dark', (0, 27.0, 60.8), (21.0, 22.0, 5.0), r=4.0)
    dp.lens_front(P, ('neo_dark', 'neo_glass', 'neo_glass'), 0, 26.0, 63.4, 6.4, ring=1.6, depth=1.6)
    dp.lens_front(P, ('neo_dark', 'neo_glass', 'neo_glass'), 0, 26.0, 64.2, 4.2, ring=0.9, depth=1.2)

    # ---------------- guards
    yb, yt = 7.0, 21.0                                 # bowl bottom / top of the lip (a shallow bowl, as photographed)
    hgt = yt - yb
    prof = [(22.5, 0.0), (27.5, 0.3), (31.0, 2.0), (33.0, 5.0), (33.6, 9.0), (33.5, hgt - 1.2), (33.0, hgt - 0.2), (32.3, hgt),
            (27.8, hgt), (27.2, hgt - 0.6), (27.0, hgt - 4.0), (25.8, 3.6), (23.8, 1.0), (22.5, 0.0)]
    dome = 4.0                                         # the grille rises to its hub
    for sx in (-1, 1):
        for sz in (-1, 1):
            cx, cz = sx * CX, sz * CZ
            P.append(('Guard bowl', plastic, dp.revolve(prof, (cx, yb, cz), 120)))
            ring = lambda rr, yy, n=72: [(cx + rr * math.cos(2 * math.pi * j / n), yy, cz - rr * math.sin(2 * math.pi * j / n)) for j in range(n + 1)]
            P.append(('Guard grille ring', plastic, dp.tube(ring(15.0, yt + dome * 0.62), [(0.9, 0.9, 2.4)] * 73, 12)))
            P.append(('Guard grille hub', plastic, dp.tube(ring(3.6, yt + dome, 40), [(0.9, 0.9, 2.4)] * 41, 10)))
            for k in range(4):                         # the X across the grille
                a = math.pi / 4 + k * math.pi / 2
                c, s_ = math.cos(a), math.sin(a)
                pts = [(cx + rr * c, yt + dome * (1 - (rr / 27.4) ** 2) + 0.2, cz - rr * s_) for rr in (3.6, 9.0, 15.0, 21.0, 27.4)]
                P.append(('Guard grille bar', plastic, dp.tube(pts, [(0.95, 0.95, 2.4)] * len(pts), 10)))
            # under the bowl: lower ring, three spokes to the motor hub
            P.append(('Guard lower ring', inner, dp.tube(ring(15.0, yb + 0.6), [(0.8, 0.8, 2.4)] * 73, 12)))
            for k in range(3):
                a = math.pi / 2 + k * 2 * math.pi / 3 + (0.3 if sz > 0 else -0.3)
                c, s_ = math.cos(a), math.sin(a)
                dp.bar(P, inner, (cx + 5.5 * c, yb + 0.4, cz - 5.5 * s_), (cx + 24.0 * c, yb + 0.6, cz - 24.0 * s_), 1.6, 1.1)
            P.append(('Motor hub', inner, dp.revolve([(6.2, 0.0), (6.2, 2.6), (5.6, 3.0), (0.0, 3.0)], (cx, yb - 0.8, cz), 40)))
            for k in range(3):                         # three screw holes in the hub's underside
                a = k * 2 * math.pi / 3
                P.append(('Hub screw', 'neo_dark', dp.revolve([(1.0, 0.0), (1.0, 0.2), (0.0, 0.2)], (cx + 2.8 * math.cos(a), yb - 1.0, cz - 2.8 * math.sin(a)), 16)))
            dp.motor(P, 'neo_motor', 'neo_motor', cx, yb + 2.2, cz, 6.2, 7.5)
            dp.propeller(P, 'neo_prop', None, cx, yb + 12.0, cz, 23.5, 5, ang0=0.3 * sx * sz, chord=(9.0, 6.0), twist=(26, 14), hub_r=3.2)
        # the bar joining the front and rear grille on this side
        dp.bar(P, plastic, (sx * 36.0, yt + 0.4, -8.0), (sx * 36.0, yt + 0.4, 8.0), 1.0, 1.0)
    return [q for q in P if len(q[2].p)], images


if __name__ == '__main__':
    p, im = neo()
    bm.write_glb(os.path.join(HERE, '..', 'models', 'devices', 'dji-neo.glb'), 'DJI Neo', p, im)
