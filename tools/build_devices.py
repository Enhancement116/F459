"""3D models of the devices the lab tests GeoTrust against: drones, Android phones, iPhones, AirPods Pro 2, AirTag.

    python tools/build_devices.py        ->  models/devices/<id>.glb  and  models/devices/index.json

Shapes are parametric and follow each device's published outside dimensions (mm), its camera layout, screen cut-out
and a representative colour. No maker's logos or wordmarks are drawn. Units in the files are metres, Y up; phones
stand on their bottom edge with the screen facing +Z; drones face +Z with their props in the X-Z plane.
"""
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_models import MATS, MM, Mesh, fix_winding, cyl, rbox, write_glb  # noqa: E402
from build_models import lathe as _lathe  # noqa: E402
import drone_parts as dp  # noqa: E402


def lathe(profile, axis, origin, seg=40, rot=0.0):
    """Revolve a profile of (t, r) in millimetres about `axis` through `origin` (metres)."""
    return _lathe([(t * MM, r * MM) for t, r in profile], axis, origin, seg, rot)

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'models', 'devices')


# ================================================================ materials
def mat(hexcol, m=0.0, r=0.4, cc=None, ccr=0.05):
    key = f'c{hexcol.strip("#")}_{int(m * 100)}_{int(r * 100)}' + ('g' if cc else '')
    if key not in MATS:
        MATS[key] = dict(c=hexcol, m=m, r=r)
        if cc:
            MATS[key].update(cc=cc, ccr=ccr)
    return key


DISPLAY = mat('#141c2c', 0.0, 0.06, cc=1.0, ccr=0.02)
BLACK = mat('#0b0b0c', 0.0, 0.35)
LENS = mat('#06070a', 0.3, 0.04, cc=1.0, ccr=0.02)
COAT = mat('#1d2b4f', 0.8, 0.12)
FLASH = mat('#f3e9c9', 0.0, 0.3)
COVER = 'cover_glass'                          # clear lens cover: mostly reflection
MATS[COVER] = dict(c='#0a0c12', m=0.0, r=0.03, a=0.22, cc=1.0, ccr=0.0)
BARREL = mat('#050506', 0.0, 0.6)               # matte black inside the lens barrel
COAT_IN = mat('#17162e', 0.9, 0.14)             # anti-reflection coated element: deep violet, mostly black
COAT_GR = mat('#0f1c1c', 0.9, 0.18)             # second element, faint green
CORE = mat('#020203', 0.2, 0.05, cc=1.0, ccr=0.0)
FRESNEL = mat('#efe6cc', 0.0, 0.28, cc=1.0, ccr=0.05)
FRESNEL_RIM = mat('#b8bcc2', 1.0, 0.25)
WINDOW = mat('#08090b', 0.0, 0.07, cc=1.0, ccr=0.0)   # black camera glass
PORT = mat('#141518', 0.2, 0.5)


# ================================================================ geometry helpers (mm in, metres out)
def rrect(hw, hh, rc, nc=8):
    """Rounded-rectangle outline, counter-clockwise, with an outward normal for each point."""
    rc = max(0.01, min(rc, hw - 0.001, hh - 0.001))
    pts = []
    for cx, cy, a0 in ((hw - rc, hh - rc, 0), (-hw + rc, hh - rc, 90), (-hw + rc, -hh + rc, 180), (hw - rc, -hh + rc, 270)):
        for k in range(nc + 1):
            a = math.radians(a0 + 90 * k / nc)
            pts.append((cx + rc * math.cos(a), cy + rc * math.sin(a), math.cos(a), math.sin(a)))
    return pts


def slab(W, H, D, rc, re, at=(0, 0, 0), nc=8, nphi=4, caps=True):
    """A slab W (x) x H (y) x D (z) with plan corners of radius rc and its edges rounded by re, centred at `at`."""
    re = max(0.05, min(re, D / 2 - 0.01))
    ax, ay, az = at
    layers = []
    for k in range(nphi + 1):                     # back fillet: face -> side
        a = math.pi / 2 * (1 - k / nphi)
        layers.append((-(D / 2 - re) - re * math.sin(a), re * (1 - math.cos(a)), -math.sin(a), math.cos(a)))
    for k in range(nphi + 1):                     # front fillet: side -> face
        a = math.pi / 2 * k / nphi
        layers.append(((D / 2 - re) + re * math.sin(a), re * (1 - math.cos(a)), math.sin(a), math.cos(a)))
    m = Mesh()
    rings = []
    for z, inset, nz, nr in layers:
        ring = []
        for x, y, nx, ny in rrect(W / 2 - inset, H / 2 - inset, rc - inset, nc):
            ring.append(len(m.p))
            m.p.append([(ax + x) * MM, (ay + y) * MM, (az + z) * MM])
            v = np.array([nx * nr, ny * nr, nz]); v /= np.linalg.norm(v)
            m.n.append(list(v))
        rings.append(ring)
    for r0, r1 in zip(rings, rings[1:]):
        n = len(r0)
        for i in range(n):
            j = (i + 1) % n
            m.i += [r0[i], r0[j], r1[j], r0[i], r1[j], r1[i]]
    out = fix_winding(m)
    if caps:
        for z, ring_ix, nz in ((-D / 2, rings[0], -1), (D / 2, rings[-1], 1)):
            c = Mesh()
            pts = [m.p[i] for i in ring_ix]
            c.p = [[ax * MM, ay * MM, (az + z) * MM]] + pts
            c.n = [[0, 0, nz]] * (len(pts) + 1)
            for i in range(len(pts)):
                c.i += [0, 1 + i, 1 + (i + 1) % len(pts)]
            out.merge(fix_winding(c))
    return out


def plate(hw, hh, rc, z, nz, at=(0, 0), nc=8):
    """A flat rounded rectangle at depth z facing +Z (nz=1) or -Z (nz=-1)."""
    m = Mesh()
    pts = rrect(hw, hh, rc, nc)
    m.p = [[at[0] * MM, at[1] * MM, z * MM]] + [[(at[0] + x) * MM, (at[1] + y) * MM, z * MM] for x, y, _, _ in pts]
    m.n = [[0, 0, nz]] * (len(pts) + 1)
    for i in range(len(pts)):
        m.i += [0, 1 + i, 1 + (i + 1) % len(pts)]
    return fix_winding(m)


def disc(r, z, nz, at, seg=32):
    return plate(r, r, r, z, nz, at, nc=seg // 4)


def lens(parts, x, y, zb, r, ring='steel', rise=0.9, d=-1, rw=None):
    """A phone camera lens on a back (facing -Z) at height zb, as seen in product photos: a metal ring with chamfered
    edges standing `rise` proud, a black barrel 0.5 mm down, violet / green coated elements, a dark core, and a clear
    cover glass on top that carries the reflections."""
    rm = mat(*RINGS[ring]) if isinstance(ring, str) else ring
    rw = rw if rw else max(0.35, 0.09 * r)        # ring width
    R = r + rw
    h = max(rise, 0.25)
    ch = min(0.22, rw * 0.45, h * 0.4)
    o = [x * MM, y * MM, zb * MM]
    ax = (0, 0, d)
    parts.append(('Lens ring', rm, lathe([(0, R), (h - ch, R), (h, R - ch), (h, r + ch * 0.6), (h - ch * 0.6, r), (h - 0.45, r), (h - 0.45, r)],
                                         ax, o, 56)))
    z = lambda t: zb + d * t
    parts.append(('Lens barrel', BARREL, disc(r, z(h - 0.44), d, (x, y), 48)))
    parts.append(('Lens element', COAT_IN, lathe([(h - 0.43, r * 0.82), (h - 0.30, r * 0.62), (h - 0.30, r * 0.62)], ax, o, 48)))
    parts.append(('Lens element', COAT_GR, disc(r * 0.6, z(h - 0.31), d, (x, y), 40)))
    parts.append(('Lens element', BARREL, disc(r * 0.46, z(h - 0.29), d, (x, y), 36)))
    parts.append(('Lens core', CORE, lathe([(h - 0.28, r * 0.3), (h - 0.2, r * 0.18), (h - 0.17, 0)], ax, o, 32)))
    parts.append(('Lens cover', COVER, lathe([(h - 0.08, r), (h - 0.05, r * 0.6), (h - 0.04, 0)], ax, o, 48)))


def flash_led(parts, x, y, z, r, d=-1):
    """LED flash behind a fresnel lens: pale yellow rings and a thin rim."""
    o = [x * MM, y * MM, z * MM]
    prof = [(0, r * 1.18), (0.06, r * 1.18), (0.06, r)]
    for k in range(5):                              # fresnel steps
        rr = r * (1 - k / 5)
        prof += [(0.06, rr), (0.03, rr - r * 0.1), (0.06, rr - r * 0.2)]
    prof.append((0.06, 0))
    parts.append(('Flash rim', FRESNEL_RIM, lathe([(0, r * 1.18), (0.07, r * 1.18), (0.07, r), (0.07, r)], (0, 0, d), o, 32)))
    parts.append(('Flash', FRESNEL, lathe(prof[2:], (0, 0, d), [x * MM, y * MM, (z + d * 0.0) * MM], 32)))


RINGS = {'desert': ('#c9b49e', 1.0, 0.22), 'purple': ('#5a4f66', 1.0, 0.2), 'blue14': ('#a9c1d8', 1.0, 0.28),
         'lavender': ('#d3c7e4', 1.0, 0.25), 'darkchrome': ('#2b2c30', 1.0, 0.18), 'onyx': ('#55585e', 1.0, 0.25),
         'steel': ('#b9bcc0', 1.0, 0.2), 'black': ('#202124', 0.8, 0.3), 'gold': ('#c9a46b', 1.0, 0.25),
         'silver': ('#d6d8da', 1.0, 0.18), 'graphite': ('#3a3b3e', 1.0, 0.3)}


def rot_y(m, ang, cx=0.0, cz=0.0):
    c, s = math.cos(ang), math.sin(ang)
    out = Mesh()
    out.i = list(m.i)
    for p, n in zip(m.p, m.n):
        x, z = p[0] - cx * MM, p[2] - cz * MM
        out.p.append([cx * MM + c * x + s * z, p[1], cz * MM - s * x + c * z])
        out.n.append([c * n[0] + s * n[2], n[1], -s * n[0] + c * n[2]])
    return out


def superq(a, b, c, e1, e2, at, nu=48, nv=24, v0=-math.pi / 2, v1=math.pi / 2):
    """Superellipsoid with half sizes a (x), b (y), c (z): smooth pebbles for drone bodies and the AirPods case."""
    sp = lambda x, e: math.copysign(abs(x) ** e, x)
    m = Mesh()
    for i in range(nv + 1):
        v = v0 + (v1 - v0) * i / nv
        for j in range(nu + 1):
            u = -math.pi + 2 * math.pi * j / nu
            cv, sv, cu, su = math.cos(v), math.sin(v), math.cos(u), math.sin(u)
            m.p.append([(at[0] + a * sp(cv, e1) * sp(cu, e2)) * MM, (at[1] + b * sp(sv, e1)) * MM, (at[2] + c * sp(cv, e1) * sp(su, e2)) * MM])
            nn = np.array([sp(cv, 2 - e1) * sp(cu, 2 - e2) / a, sp(sv, 2 - e1) / b, sp(cv, 2 - e1) * sp(su, 2 - e2) / c])
            ln = np.linalg.norm(nn)
            m.n.append(list(nn / ln) if ln > 1e-9 else [0, 1 if v > 0 else -1, 0])
    W = nu + 1
    for i in range(nv):
        for j in range(nu):
            q = i * W + j
            m.i += [q, q + 1, q + W + 1, q, q + W + 1, q + W]
    return fix_winding(m)


# ================================================================ small procedural textures
import io as _io
from PIL import Image as _Image

IMAGES = {}


def _png(img):
    b = _io.BytesIO()
    img.save(b, 'PNG', optimize=True)
    return b.getvalue(), 'image/png'


def _hex(c):
    c = c.strip('#')
    return np.array([int(c[i:i + 2], 16) for i in (0, 2, 4)], np.float32)


def grad_tex(stops, rays=None, size=(128, 512)):
    """Back-glass colour as an image: vertical gradient through `stops` [(t, hex)], optional light rays from a point."""
    key = 'grad_' + '_'.join(f'{t}{c.strip("#")}' for t, c in stops) + ('_r' if rays else '')
    if key not in IMAGES:
        w, h = size
        t = np.linspace(0, 1, h)[:, None]
        img = np.zeros((h, w, 3), np.float32)
        ts = [a for a, _ in stops]
        cs = [_hex(c) for _, c in stops]
        for k in range(3):
            img[..., k] = np.interp(t, ts, [c[k] for c in cs])
        if rays:                                      # Y20-style light rays fanning out of the camera corner
            cx, cy, amt = rays
            yy, xx = np.mgrid[0:h, 0:w]
            ang = np.arctan2((yy / h - cy) * 2.2, xx / w - cx)
            ray = (np.sin(ang * 26) * 0.5 + 0.5) ** 6 * np.exp(-np.hypot(xx / w - cx, (yy / h - cy) * 2.2) * 1.6)
            img += ray[..., None] * amt
        IMAGES[key] = _png(_Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)))
    return key


def grain_nrm(kind='leather', size=512):
    """Tangent-space normal map for pebbled leather: soft rounded pebbles about 1.2 mm across, gentle relief.
    (No per-pixel noise: that renders as sparkling grain.)"""
    key = 'nrm_' + kind
    if key not in IMAGES:
        rng = np.random.default_rng(7)
        n_cells = 3200                                 # ~75 x 160 mm back -> pebbles about 1.9 mm apart
        pts = rng.random((n_cells, 2))
        yy, xx = np.mgrid[0:size, 0:size] / size
        d1 = np.full((size, size), 9.0)
        for px, py in pts:                             # distance to the nearest cell centre (tileable)
            dx = np.abs(xx - px); dx = np.minimum(dx, 1 - dx)
            dy = np.abs(yy - py); dy = np.minimum(dy, 1 - dy)
            d1 = np.minimum(d1, dx * dx + dy * dy)
        h = -np.sqrt(d1)
        h = (h - h.min()) / (h.max() - h.min())
        h = h ** 0.6                                   # rounded tops, narrow grooves
        for _ in range(2):
            h = (h + np.roll(h, 1, 0) + np.roll(h, -1, 0) + np.roll(h, 1, 1) + np.roll(h, -1, 1)) / 5
        gy, gx = np.gradient(h)
        st = 2.6
        nm = np.dstack([-gx * st, -gy * st, np.ones_like(h)])
        nm /= np.linalg.norm(nm, axis=2, keepdims=True)
        IMAGES[key] = _png(_Image.fromarray(((nm * 0.5 + 0.5) * 255).astype(np.uint8)))
    return key


def tex_mat(name, tex=None, nrm=None, m=0.0, r=0.4, cc=None, ccr=0.05, col='#ffffff'):
    key = 'tex_' + name
    MATS[key] = dict(c=col, m=m, r=r)
    if tex:
        MATS[key]['tex'] = tex
    if nrm:
        MATS[key]['nrm'] = nrm
        if not tex:                                    # the writer only emits UVs for textured materials
            MATS[key]['tex'] = flat_tex(col)
            MATS[key]['c'] = '#ffffff'
    if cc:
        MATS[key].update(cc=cc, ccr=ccr)
    return key


def flat_tex(col):
    key = 'flat_' + col.strip('#')
    if key not in IMAGES:
        IMAGES[key] = _png(_Image.new('RGB', (4, 4), tuple(int(v) for v in _hex(col))))
    return key


def mirror_x(m):
    out = Mesh()
    out.p = [[-p[0], p[1], p[2]] for p in m.p]
    out.n = [[-n[0], n[1], n[2]] for n in m.n]
    out.uv = list(m.uv)
    out.i = [v for t in range(0, len(m.i), 3) for v in (m.i[t], m.i[t + 2], m.i[t + 1])]
    return out


def plate_uv(m, W, H, cy):
    """UVs for a back plate: u across (as seen from behind), v from the top edge down."""
    m.uv = [[0.5 - p[0] / MM / W, (cy + H / 2 - p[1] / MM) / H] for p in m.p]
    return m


FACES = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'phone_faces')


def face_images(key):
    """(front key, back key) of the phone's official face images, loaded into IMAGES; None where missing"""
    out = []
    for side in ('front', 'back'):
        path = os.path.join(FACES, f'{key}_{side}.jpg')
        if not os.path.exists(path):
            out.append(None); continue
        k = f'face_{key}_{side}'
        IMAGES[k] = (open(path, 'rb').read(), 'image/jpeg')
        out.append(k)
    return out


def split_back_facing(mesh, W, H, thresh=-0.6):
    """the triangles of a camera part that face -Z (seen from behind), with UVs onto the back image, and the rest;
    coordinates are the spec's (as seen from behind, before the mirror)"""
    face, rest = Mesh(), Mesh()
    for t in range(0, len(mesh.i), 3):
        ids = mesh.i[t:t + 3]
        nz = sum(mesh.n[k][2] for k in ids) / 3
        dst = face if nz < thresh else rest
        b = len(dst.p)
        for k in ids:
            dst.p.append(mesh.p[k]); dst.n.append(mesh.n[k])
            dst.uv.append([0.5 + mesh.p[k][0] / MM / W, (H - mesh.p[k][1] / MM) / H] if dst is face else (mesh.uv[k] if mesh.uv else [0.0, 0.0]))
        dst.i += [b, b + 1, b + 2]
    return face, rest


def auto_cam(path, W, H, rise=1.1, rc=8.0, keep=3.2, boxes=None, lenses_on=True):
    """camera hardware read off the official back image (as seen from behind). Lenses are the dark round blobs in the
    top part, each given a low ring; the camera modules are the boxes read off the same image (spec 'cam_box').
    Returns a cam dict of 'modules' (raised plates) for phone()."""
    import cv2
    im = cv2.imread(path)
    h, w = im.shape[:2]
    sx, sy = W / w, H / h
    gray = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
    inner = np.zeros((h, w), np.uint8)                        # keep `keep` mm off the phone's own outline
    ix, iy, ir = int(keep / sx), int(keep / sy), max(1, int((rc - keep) / sx))
    cv2.rectangle(inner, (ix + ir, iy), (w - ix - ir, h - iy), 1, -1)
    cv2.rectangle(inner, (ix, iy + ir), (w - ix, h - iy - ir), 1, -1)
    for ccx, ccy in ((ix + ir, iy + ir), (w - ix - ir, iy + ir), (ix + ir, h - iy - ir), (w - ix - ir, h - iy - ir)):
        cv2.circle(inner, (ccx, ccy), ir, 1, -1)
    inner[int(h * .42):] = 0
    # lenses: dark, round, at least 3 mm across
    lenses = []
    for thr in (45, 70):
        dark = ((gray < thr) & (inner > 0)).astype(np.uint8)
        dark = cv2.morphologyEx(dark, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        for c in cv2.findContours(dark, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
            x, y, bw, bh = cv2.boundingRect(c)
            dw, dh = bw * sx, bh * sy
            if dw < 3.0 or dh < 3.0 or abs(dw - dh) > 0.22 * max(dw, dh) or max(dw, dh) > 26:
                continue
            if cv2.contourArea(c) < 0.62 * math.pi * bw * bh / 4:
                continue
            cxp, cyp = x + bw / 2, y + bh / 2
            if any(abs(cxp - l[0]) < l[2] / 2 and abs(cyp - l[1]) < l[3] / 2 for l in lenses):
                continue
            lenses.append((cxp, cyp, bw, bh))
    out = []
    for b in boxes or []:                                  # camera modules, read off the same image: (cx, y from top, w, h, rc[, rise])
        bx, bt, bw_, bh_, brc = b[:5]
        out.append((bx, H - bt, bw_, bh_, min(brc, min(bw_, bh_) / 2 - 0.01), b[5] if len(b) > 5 else rise, '#808080', 0.0, 0.3))
    for lx, ly, lw, lh in (lenses if lenses_on else []):    # each lens: a low ring on whatever it sits on
        lr = (lw * sx + lh * sy) / 4
        out.append((lx * sx - W / 2, H - ly * sy, 2 * lr + 0.6, 2 * lr + 0.6, lr + 0.29, 0.35 if out else rise * 0.6,
                    '#111214', 0.6, 0.25))
    return dict(modules=out, lenses=[])


# ================================================================ phones
def phone(spec):
    """spec: H, W, D, rc (plan corner), re (edge), frame, back, bezel, cut (notch/island/hole/drop), cams."""
    H, W, D = spec['H'], spec['W'], spec['D']
    parts = []
    cy = H / 2
    _bp = os.path.join(FACES, f"{spec.get('key', '')}_back.jpg")
    if spec.get('key') and os.path.exists(_bp) and spec.get('frame_auto', True):
        # the side frame in the official colour: the outline band of the back photo, away from camera and logo rows
        _im = np.asarray(_Image.open(_bp).convert('RGB')).astype(float)
        _h, _w = _im.shape[:2]
        _band = np.concatenate([_im[int(_h * .5):int(_h * .85), int(_w * .004):int(_w * .018)].reshape(-1, 3),
                                _im[int(_h * .5):int(_h * .85), int(_w * .982):int(_w * .996)].reshape(-1, 3)])
        _c = np.median(_band, 0)
        spec = dict(spec, frame=('#%02x%02x%02x' % tuple(int(v) for v in _c),) + tuple(spec['frame'][1:]))
    frame = mat(*spec['frame'])
    parts.append(('Frame', frame, slab(W, H, D, spec['rc'], spec['re'], (0, cy, 0), caps=False)))   # faces come from the glass
    back = mat(spec['back'], spec.get('back_m', 0.0), spec.get('back_r', 0.18), cc=spec.get('back_cc', 1.0), ccr=0.08)
    inset = min(spec['re'], D / 2 - 0.01) * 0.9
    if spec.get('back_grad') or spec.get('back_nrm'):
        g = spec.get('back_grad')
        back = tex_mat(spec['name'] + ' back', grad_tex(g, spec.get('back_rays')) if g else None,
                       grain_nrm(spec['back_nrm']) if spec.get('back_nrm') else None,
                       spec.get('back_m', 0.0), spec.get('back_r', 0.18), cc=spec.get('back_cc'), col=spec['back'])
    parts.append(('Back', back, plate_uv(plate(W / 2 - inset, H / 2 - inset, spec['rc'] - inset, -D / 2 - 0.02, -1, (0, cy)), W, H, cy)))
    bz = spec['bezel']
    parts.append(('Display', DISPLAY, plate(W / 2 - inset, H / 2 - inset, spec['rc'] - inset, D / 2 + 0.02, 1, (0, cy))))
    zf = D / 2 + 0.04
    cut = spec['cut']
    top = H - inset - bz
    if cut == 'notch':
        parts.append(('Notch', BLACK, plate(17.5, 3.4, 2.2, zf, 1, (0, top - 2.6))))
    elif cut == 'island':
        parts.append(('Dynamic island', BLACK, plate(9.6, 2.8, 2.79, zf, 1, (0, top - 4.8))))
    elif cut == 'hole':
        parts.append(('Punch hole', BLACK, disc(spec.get('hole_r', 1.6), zf, 1, (spec.get('hole_x', 0), top - 3.4))))
    elif cut == 'drop':
        parts.append(('Notch', BLACK, plate(3.4, 2.6, 2.5, zf, 1, (0, top - 1.2))))
    parts.append(('Earpiece', PORT, plate(5.5, 0.35, 0.34, zf, 1, (0, H - inset - 0.9))))
    # side buttons and the bottom port
    side_m = mat(*spec['frame'])
    for x, y0, y1 in spec.get('buttons', [(W / 2, H - 52, H - 34), (-W / 2, H - 40, H - 30), (-W / 2, H - 52, H - 43)]):
        parts.append(('Button', side_m, rbox(0.9 * MM, (y1 - y0) * MM, (D * 0.42) * MM, 0.35 * MM, [(x + (0.35 if x > 0 else -0.35)) * MM, (y0 + y1) / 2 * MM, 0])))
    parts.append(('USB-C port', PORT, rbox(8.6 * MM, 0.6 * MM, 3.0 * MM, 0.3 * MM, [0, 0.28 * MM, 0])))
    for k in range(6):
        parts.append(('Speaker hole', PORT, cyl(0.45 * MM, 0.5 * MM, 'y', [(14 + k * 1.7) * MM, 0.2 * MM, 0], seg=12)))
    n_cam = len(parts)                             # camera parts are mirrored at the end (specs are as seen from behind)
    # the camera hardware on the back (facing -Z)
    zb0 = -D / 2 - 0.02
    cam = spec['cam']
    _bp = os.path.join(FACES, f"{spec.get('key', '')}_back.jpg")
    if spec.get('key') and os.path.exists(_bp) and spec.get('cam_auto', True):
        cam = auto_cam(_bp, W, H, spec.get('cam_rise', 1.1), spec['rc'], boxes=spec.get('cam_box'), lenses_on=spec.get('cam_lenses', True))
        spec['_auto'] = cam
    tops = []                                      # (x0, y0, x1, y1, z) of every raised surface, for seating lenses

    def top_at(x, y):
        z = zb0
        for x0, y0, x1, y1, zt in tops:
            if x0 <= x <= x1 and y0 <= y <= y1:
                z = min(z, zt)
        return z

    def raised(name, m_, cx, cy_, w, h, rc, rise, edge=None, base=None):
        z0 = top_at(cx, cy_) if base is None else base
        parts.append((name, m_, slab(w, h, rise * 2, rc, min(rise * 0.9, edge if edge else 0.5), (cx, cy_, z0), caps=True, nphi=6)))
        tops.append((cx - w / 2, cy_ - h / 2, cx + w / 2, cy_ + h / 2, z0 - rise))
        return z0 - rise

    if cam.get('strip'):                             # metal band across the back
        sy, sh, scol = cam['strip']
        raised('Back band', mat(*scol), 0, sy, W - 2 * inset, sh, 0.6, 0.12, 0.1)
    if cam.get('bump'):
        bx, by, bw, bh, brc, rise = cam['bump']
        bm = mat(cam.get('bump_col', spec['back']), cam.get('bump_m', 0.0), cam.get('bump_r', 0.15), cc=1.0)
        if cam.get('rim'):                           # polished rim around the module
            raised('Camera rim', mat(*RINGS[cam['rim']]), bx, by, bw + 1.2, bh + 1.2, brc + 0.6, rise * 0.75, 0.4)
        raised('Camera bump', bm, bx, by, bw, bh, brc, rise)
    for mod in cam.get('modules', []):               # extra stepped plates: (x, y, w, h, rc, rise, colour, metal, rough)
        mx, my, mw, mh, mrc, mrise, mcol, mm, mr = mod
        raised('Camera plate', mat(mcol, mm, mr, cc=1.0 if mm == 0 else None), mx, my, mw, mh, mrc, mrise, 0.3)
    if cam.get('pill'):                              # Pixel 9/10 Pro: a free-standing metal island
        px, py, pw, ph, rise, pcol = cam['pill']
        z = raised('Camera bar', mat(*pcol), px, py, pw, ph, ph / 2 - 0.01, rise, 0.9)
        wx0, wx1, wh = cam['window']
        parts.append(('Camera window', WINDOW, slab(wx1 - wx0, wh, 0.3, wh / 2 - 0.01, 0.12, ((wx0 + wx1) / 2, py, z), caps=True)))
        tops.append((wx0, py - wh / 2, wx1, py + wh / 2, z - 0.15))
    if cam.get('visor'):                             # Pixel a-series camera bar: full-width band with a dark pill window
        vy, vh, rise = cam['visor']
        z = raised('Camera bar', mat(*cam.get('visor_mat', spec['frame'])), 0, vy, W - 0.5, vh, 1.6, rise, 0.55)   # runs into the side frame
        wx0, wx1 = cam['window']
        wh = cam.get('window_h', vh - 3.6)
        parts.append(('Camera window', WINDOW, slab(wx1 - wx0, wh, 0.3, wh / 2 - 0.01, 0.12, ((wx0 + wx1) / 2, vy, z), caps=True)))
        tops.append((wx0, vy - wh / 2, wx1, vy + wh / 2, z - 0.15))
    if cam.get('ring'):                              # one large round module
        rx, ry, rr, rise = cam['ring']
        z0 = top_at(rx, ry)
        rm = mat(*RINGS[cam.get('ring_mat', 'graphite')])
        parts.append(('Camera module', rm, lathe([(0, rr), (rise * 0.6, rr), (rise, rr - 0.6), (rise, rr - 0.6), (rise, 0)],
                                                 (0, 0, -1), [rx * MM, ry * MM, z0 * MM], 96)))
        parts.append(('Camera module glass', LENS, disc(rr - 1.8, z0 - rise - 0.03, -1, (rx, ry), 96)))
        tops.append((rx - rr, ry - rr, rx + rr, ry + rr, z0 - rise - 0.03))
    if cam.get('band'):                              # POCO M3: a black glass panel across the top
        bx, by, bw, bh, rise = cam['band']
        raised('Camera panel', mat('#0a0a0b', 0.0, 0.08, cc=1.0), bx, by, bw, bh, cam.get('band_rc', 4.0), rise, rise * 0.8)
    for ln in cam['lenses']:
        x, y, r = ln[:3]
        style = ln[3] if len(ln) > 3 else cam.get('lens_ring', 'steel')
        z = top_at(x, y)
        if style == 'sq':                            # periscope / square telephoto window
            parts.append(('Telephoto window', mat('#1a1c22', 0.6, 0.15), slab(r * 2, r * 2, 0.6, r * 0.32, 0.25, (x, y, z), caps=True)))
            parts.append(('Telephoto glass', LENS, plate(r * 0.62, r * 0.62, r * 0.22, z - 0.33, -1, (x, y))))
            parts.append(('Telephoto element', COAT, disc(r * 0.32, z - 0.35, -1, (x, y), 28)))
        else:
            lens(parts, x, y, z, r, style, cam.get('lens_rise', 0.9), rw=ln[4] if len(ln) > 4 else None)
    for x, y, r in cam.get('flash', []):
        flash_led(parts, x, y, top_at(x, y), r)
    for x, y, w, h in cam.get('flash_pill', []):
        zt = top_at(x, y)
        parts.append(('Flash rim', FRESNEL_RIM, plate(w / 2 + 0.25, h / 2 + 0.25, min(w, h) / 2 + 0.24, zt - 0.04, -1, (x, y))))
        parts.append(('Flash', FRESNEL, plate(w / 2, h / 2, min(w, h) / 2 - 0.01, zt - 0.07, -1, (x, y))))
    for x, y, r in cam.get('dots', []):
        parts.append(('Sensor', LENS, disc(r, top_at(x, y) - 0.05, -1, (x, y), 24)))
    for x, y, r in cam.get('grey_dots', []):
        parts.append(('Sensor window', mat('#55585e', 0.3, 0.3, cc=1.0), disc(r, top_at(x, y) - 0.05, -1, (x, y), 32)))
    for x, y, w, h in cam.get('slots', []):
        parts.append(('Sensor window', WINDOW, plate(w / 2, h / 2, min(w, h) / 2 - 0.01, top_at(x, y) - 0.05, -1, (x, y))))
    for x, y, r in cam.get('red_dots', []):
        parts.append(('Laser window', mat('#8a1010', 0.0, 0.2, cc=1.0), disc(r, top_at(x, y) - 0.06, -1, (x, y), 16)))
    if spec.get('fingerprint'):
        fx, fy, fr = spec['fingerprint']
        parts.append(('Fingerprint reader', mat(spec['back'], 0.2, 0.5), lathe([(0, fr), (-0.25, fr), (-0.25, fr), (-0.25, 0)],
                                                                          (0, 0, -1), [fx * MM, fy * MM, (-D / 2 + 0.2) * MM], 40)))
    fkey, bkey = face_images(spec.get('key', '')) if spec.get('key') else (None, None)
    if bkey:                                         # the official back image on the back and on the camera hardware
        bmat = tex_mat(spec['name'] + ' back photo', bkey, None, 0.0, spec.get('back_r', 0.3), cc=spec.get('back_cc'))
        parts = [(nm, bmat, mesh) if nm == 'Back' else (nm, mt, mesh) for nm, mt, mesh in parts]
        cam_parts = parts[n_cam:]
        parts = parts[:n_cam]
        for nm, mt, mesh in cam_parts:
            face, rest = split_back_facing(mesh, W, H)
            if face.i:
                parts.append((nm + ' (photo)', bmat, face))
            if rest.i:
                parts.append((nm, mt, rest))
    if fkey:                                         # the official front image: glass, screen, bezel and cut-out as photographed
        fmat = tex_mat(spec['name'] + ' front photo', fkey, None, 0.0, 0.12, cc=1.0, ccr=0.02)
        keep = []
        for nm, mt, mesh in parts[:n_cam]:
            if nm in ('Notch', 'Dynamic island', 'Punch hole', 'Earpiece'):
                continue
            if nm == 'Display':
                mesh.uv = [[0.5 + q[0] / MM / W, (H - q[1] / MM) / H] for q in mesh.p]
                mt = fmat
            keep.append((nm, mt, mesh))
        removed = n_cam - len(keep)
        parts = keep + parts[n_cam:]
        n_cam -= removed
    for k in range(n_cam, len(parts)):             # spec x is measured on the back as seen from behind: left there is +x
        nm, mt, mesh = parts[k]
        parts[k] = (nm, mt, mirror_x(mesh))
    if spec.get('spen'):
        parts.append(('S Pen', mat(spec['back'], 0.0, 0.3), rbox(6.0 * MM, 0.8 * MM, 4.8 * MM, 0.3 * MM, [-W / 2 * 0.62 * MM, 0.25 * MM, 0])))
    return parts


ALU = lambda c: (c, 0.9, 0.45)          # anodised, bead-blasted aluminium: satin
STEEL = lambda c: (c, 1.0, 0.12)
TI = lambda c: (c, 1.0, 0.35)
PLA = lambda c: (c, 0.0, 0.35)

PHONES = {
    # iPhone 17, support.apple.com "Identify your iPhone model" image: Lavender, vertical capsule with two lenses
    'iphone-17': dict(name='iPhone 17', H=149.6, W=71.5, D=7.95, rc=10.8, re=0.9, frame=ALU('#cbbfdc'), back='#dcd1ea', back_r=0.42, back_cc=None,
                      bezel=1.6, cut='island', cam=dict(bump=(-21.4, 149.6 - 21.25, 19.9, 32.3, 9.94, 0.9), bump_col='#d2c6e2', bump_r=0.12,
                      lens_ring='lavender', lens_rise=1.1,
                      lenses=[(-21.4, 149.6 - 12.6, 5.2), (-21.4, 149.6 - 30.0, 5.2)], flash=[(-5.35, 149.6 - 22.1, 1.6)], dots=[(-5.35, 149.6 - 27.0, 0.45)])),
    # iPhone 16 Pro, Apple identification image: Desert Titanium, square glass plateau, three lenses, flash and LiDAR
    'iphone-16-pro': dict(name='iPhone 16 Pro', H=149.6, W=71.5, D=8.25, rc=10.8, re=0.75, frame=TI('#bfa98f'), back='#cbb7a1', back_r=0.45, back_cc=None,
                          bezel=1.15, cut='island', cam=dict(bump=(-14.25, 149.6 - 22.4, 38.6, 40.4, 8.6, 1.1), bump_col='#c6b29c', bump_r=0.1,
                          lens_ring='desert', lens_rise=1.5,
                          lenses=[(-22.25, 149.6 - 14.1, 5.9), (-22.25, 149.6 - 33.2, 5.9), (-4.55, 149.6 - 23.65, 5.9)],
                          flash=[(-4.6, 149.6 - 10.1, 1.7)], dots=[(-4.6, 149.6 - 37.2, 2.0)])),
    # iPhone 14, Apple identification image: Blue, square glass plateau with two diagonal lenses
    'iphone-14': dict(name='iPhone 14', H=146.7, W=71.5, D=7.8, rc=10.0, re=0.85, frame=ALU('#a7bfd6'), back='#aec6dc', back_r=0.08, back_cc=1.0,
                      bezel=1.9, cut='notch', cam=dict(bump=(-17.95, 146.7 - 17.05, 28.9, 28.9, 7.5, 0.9), bump_col='#a9c1d8', bump_r=0.35,
                      lens_ring='blue14', lens_rise=1.1,
                      lenses=[(-24.25, 146.7 - 11.8, 5.0), (-12.75, 146.7 - 23.4, 5.0)], flash=[(-10.45, 146.7 - 9.5, 1.7)], dots=[(-23.25, 146.7 - 24.7, 0.5)])),
    # iPhone 14 Pro, Apple identification image: Deep Purple, square glass plateau, three lenses, flash and LiDAR
    'iphone-14-pro': dict(name='iPhone 14 Pro', H=147.5, W=71.5, D=7.85, rc=10.5, re=0.65, frame=STEEL('#5a4f66'), back='#5e5469', back_r=0.45, back_cc=None,
                          bezel=1.3, cut='island', cam=dict(bump=(-14.6, 147.5 - 22.0, 37.5, 39.6, 8.4, 1.1), bump_col='#574c62', bump_r=0.1,
                          lens_ring='purple', lens_rise=1.5,
                          lenses=[(-22.45, 147.5 - 13.3, 5.7), (-22.45, 147.5 - 32.7, 5.7), (-5.55, 147.5 - 23.3, 5.7)],
                          flash=[(-5.55, 147.5 - 9.7, 1.7)], dots=[(-5.55, 147.5 - 36.5, 2.0)])),
    # ---- Android
    # vivo Y20 (V2027), vivo.com product-colour image: Nebula Blue, black camera block with silver rim at top left
    'vivo-v2027': dict(name='Vivo V2027', cam_lenses=False, cam_box=[(-21.9, 24.7, 17.2, 39.2, 3.0, 1.0)], H=164.41, W=76.32, D=8.41, rc=9.5, re=3.0, frame=PLA('#3a63c8'), back='#2f7fd6', back_r=0.12, back_cc=1.0,
                       back_grad=[(0, '#3fd0e8'), (0.45, '#2a7fe0'), (1, '#4a2fc8')], back_rays=(0.18, 0.12, 28),
                       bezel=2.4, cut='drop', buttons=[(76.32 / 2, 164.41 - 62, 164.41 - 50), (76.32 / 2, 164.41 - 46, 164.41 - 30)],
                       cam=dict(bump=(-22.3, 164.41 - 24.95, 17.3, 39.3, 3.6, 0.9), bump_col='#0d0e11', rim='silver', lens_ring='black',
                       lenses=[(-24.96, 164.41 - 11.0, 3.2), (-24.96, 164.41 - 21.1, 2.8), (-24.96, 164.41 - 31.8, 2.8)],
                       flash_pill=[(-24.96, 164.41 - 40.0, 5.0, 2.4)])),
    # vivo Y19 (1915), vivo.com colour image: Spring White, capsule camera with a gold rim, fingerprint off-centre
    'vivo-1915': dict(name='Vivo 1915', cam_lenses=False, cam_box=[(-22.6, 24.0, 10.9, 35.9, 5.4, 0.9)], H=162.15, W=76.47, D=8.89, rc=9.0, re=3.4, frame=ALU('#d8c4a2'), back='#d4efe9', back_r=0.1, back_cc=1.0,
                      back_grad=[(0, '#e6f6f2'), (0.5, '#c9efe8'), (1, '#bfe6ee')],
                      bezel=2.6, cut='drop', fingerprint=(0.6, 162.15 - 36.6, 5.0),
                      cam=dict(bump=(-24.7, 162.15 - 22.0, 10.5, 37.0, 5.2, 0.8), bump_col='#16181c', rim='gold', lens_ring='black',
                      lenses=[(-24.7, 162.15 - 9.5, 3.2), (-24.7, 162.15 - 18.5, 3.0), (-24.7, 162.15 - 27.0, 2.6)],
                      flash_pill=[(-24.7, 162.15 - 35.0, 3.2, 2.0)])),
    # vivo X90 Pro+, vivo.com.cn colour image: black vegan leather, big round module left of centre, metal band below it
    'vivo-x90-pro-plus': dict(name='Vivo X90 Pro+ (中國版)', cam_lenses=False, cam_box=[(-6.3, 32.0, 46.4, 46.4, 23.2, 1.8)], H=164.35, W=75.29, D=9.7, rc=8.5, re=4.2, frame=ALU('#2b2b2e'), back='#1c1c1e', back_r=0.8, back_cc=None,
                              back_nrm='leather', bezel=1.4, cut='hole',
                              cam=dict(strip=(164.35 - 64.0, 5.0, ('#9a9ca0', 1.0, 0.25)), ring=(-6.3, 164.35 - 32.6, 22.5, 3.0), ring_mat='graphite',
                              lens_rise=0.5, lens_ring='black',
                              lenses=[(-16.65, 164.35 - 24.1, 4.6), (2.05, 164.35 - 24.1, 4.6), (-16.65, 164.35 - 43.5, 4.6), (2.05, 164.35 - 43.5, 4.6)],
                              red_dots=[(-7.3, 164.35 - 32.9, 0.6)], dots=[(-7.3, 164.35 - 23.0, 0.7)])),
    # Xiaomi 11T, mi.com header image: Celestial Blue, tall two-step black module, ringed 108 MP lens on top
    'xiaomi-11t': dict(name='Xiaomi 11T', cam_box=[(-15.4, 27.6, 30.1, 43.9, 5.0)], H=164.1, W=76.9, D=8.8, rc=8.5, re=2.8, frame=ALU('#c3c9d3'), back='#9ec3f0', back_r=0.12, back_cc=1.0,
                       back_grad=[(0, '#a9d6f6'), (0.5, '#9db7f2'), (1, '#b7a8ee')],
                       bezel=1.6, cut='hole',
                       cam=dict(bump=(-18.45, 164.1 - 29.3, 27.0, 46.0, 4.2, 0.9), bump_col='#121316', rim='graphite',
                       modules=[(-21.95, 164.1 - 29.3, 16.0, 43.0, 3.6, 0.6, '#0b0b0d', 0.0, 0.1)],
                       lenses=[(-21.95, 164.1 - 17.0, 4.6, 'silver'), (-21.95, 164.1 - 28.0, 2.6, 'black'), (-21.95, 164.1 - 38.9, 4.8, 'black')],
                       flash_pill=[(-10.95, 164.1 - 31.8, 2.2, 7.0)], red_dots=[(-10.95, 164.1 - 40.4, 0.8)])),
    # Redmi Note 10 Pro, mi.com specs image: Onyx Gray, grey glass frame around a black module, main lens in a silver cup
    'redmi-note-10-pro': dict(name='Redmi Note 10 Pro', H=164.0, W=76.5, D=8.1, rc=8.5, re=2.6, frame=PLA('#5f6268'), back='#6d7077', back_r=0.32, back_cc=None,
                              back_grad=[(0, '#90939a'), (0.5, '#7b7e85'), (1, '#62656b')],
                              bezel=1.8, cut='hole', cam=dict(bump=(-16.85, 164.0 - 27.75, 25.8, 42.3, 4.5, 0.7), bump_col='#8a8d94', bump_m=0.3, bump_r=0.15,
                              modules=[(-16.85, 164.0 - 27.75, 22.2, 38.7, 3.2, 0.35, '#0b0b0d', 0.0, 0.08),
                                       (-17.55, 164.0 - 15.75, 14.9, 14.9, 4.0, 0.3, '#c9ccd1', 1.0, 0.18)],
                              lens_ring='black', lens_rise=0.6,
                              lenses=[(-17.55, 164.0 - 15.95, 3.0, 'darkchrome', 1.6), (-21.55, 164.0 - 27.3, 2.0), (-13.35, 164.0 - 27.3, 2.0), (-17.55, 164.0 - 38.4, 3.1)],
                              flash=[(-6.65, 164.0 - 24.3, 1.1)], red_dots=[(-6.65, 164.0 - 27.6, 0.45)], slots=[(-6.65, 164.0 - 36.6, 2.2, 5.7)])),
    # Redmi Note 11, mi.com specs image: Graphite Gray, black module, main lens in a dark chrome cup, 2 x 2 grid below
    'redmi-note-11': dict(name='Redmi Note 11', H=159.87, W=73.87, D=8.09, rc=8.0, re=1.1, frame=PLA('#3a3b3f'), back='#6a6c70', back_r=0.3, back_cc=None,
                          back_grad=[(0, '#8a8c90'), (0.5, '#6a6c70'), (1, '#55575b')],
                          bezel=1.8, cut='hole', cam=dict(bump=(-19.0, 159.87 - 26.35, 21.0, 41.9, 3.4, 0.8), bump_col='#0c0c0e', bump_r=0.1,
                          modules=[(-19.1, 159.87 - 14.0, 19.3, 15.3, 3.6, 0.35, '#2b2c30', 1.0, 0.18)],
                          lens_ring='black', lens_rise=0.5,
                          lenses=[(-19.1, 159.87 - 14.0, 3.2, 'darkchrome', 3.0), (-24.3, 159.87 - 22.4, 1.6), (-15.5, 159.87 - 22.4, 1.6), (-24.3, 159.87 - 31.4, 1.6)],
                          flash=[(-15.5, 159.87 - 31.4, 1.6)], red_dots=[(-15.5, 159.87 - 37.5, 0.45)])),
    # Redmi Note 10 5G, mi.com hero image: Chrome Silver, black module with a silver side panel at top left
    'redmi-note-10-5g': dict(name='Redmi Note 10 5G', cam_box=[(-21.1, 25.5, 20.6, 36.0, 4.0, 1.0)], H=161.81, W=75.34, D=8.92, rc=9.0, re=3.2, frame=PLA('#c9cbcf'), back='#c7c9cc', back_r=0.22, back_cc=1.0,
                             back_grad=[(0, '#d9dbde'), (0.5, '#c4c6ca'), (1, '#aeb6c2')],
                             bezel=2.0, cut='hole',
                             cam=dict(bump=(-18.4, 161.81 - 30.9, 21.5, 40.5, 3.2, 0.8), bump_col='#0f1013', lens_ring='black',
                             modules=[(-12.3, 161.81 - 30.9, 7.5, 38.0, 2.4, 0.15, '#b9bcc2', 1.0, 0.2)],
                             lenses=[(-21.5, 161.81 - 18.3, 3.4), (-21.5, 161.81 - 30.6, 3.0), (-21.5, 161.81 - 43.0, 3.0)],
                             flash_pill=[(-12.3, 161.81 - 20.1, 2.0, 5.0)], red_dots=[(-12.3, 161.81 - 28.2, 0.6)])),
    # POCO M3, po.co product image: POCO Yellow, black glass panel across the top, lenses in a column on its left
    'poco-m3': dict(name='Poco M3', H=162.3, W=77.3, D=9.6, rc=9.0, re=3.6, frame=PLA('#e9b800'), back='#f3c300', back_r=0.4, back_cc=None,
                    bezel=2.6, cut='drop',
                    cam=dict(band=(0, 162.3 - 23.0, 70.0, 30.0, 0.6), band_rc=5.0, lens_ring='graphite',
                    lenses=[(-28.0, 162.3 - 13.0, 3.4), (-28.0, 162.3 - 23.0, 2.7), (-28.0, 162.3 - 33.0, 2.7)],
                    flash_pill=[(-20.5, 162.3 - 13.5, 2.4, 3.6)])),
    # Pixel 7a, Google hardware diagram, orthographic back view: Sea
    'pixel-7a': dict(name='Google Pixel 7a', H=152.0, W=72.9, D=9.0, rc=7.5, re=2.6, frame=ALU('#a8c2cf'), back='#b5cfdb', back_r=0.12, back_cc=1.0,
                     bezel=2.4, cut='hole', cam=dict(visor=(152.0 - 21.9, 16.4, 1.3), window=(-25.5, -0.1), window_h=12.1, lens_ring='black', lens_rise=0.35,
                     lenses=[(-19.5, 152.0 - 21.9, 2.8, 'graphite'), (-4.9, 152.0 - 21.9, 3.6, 'graphite')], flash=[(20.4, 152.0 - 21.9, 1.7)])),
    # ---- Xiaomi T series, from the official spec sheets (size) and product images (camera layout)
    'xiaomi-12t': dict(name='Xiaomi 12T', cam_box=[(-17.6, 31.0, 25.6, 48.0, 4.0, 0.9), (-18.0, 18.8, 24.1, 23.4, 3.0, 0.5)], H=163.1, W=75.9, D=8.6, rc=8.8, re=2.6, frame=ALU('#2f3236'), back='#3a3d42', back_r=0.35, back_cc=None,
                       bezel=1.5, cut='hole', cam=dict(bump=(-17.0, 163.1 - 22.5, 30.0, 33.0, 7.0, 1.2), bump_col='#43464b', bump_r=0.2,
                       lens_ring='darkchrome', lens_rise=1.0,
                       lenses=[(-23.5, 163.1 - 14.5, 6.0, 'black'), (-23.5, 163.1 - 30.0, 4.3), (-10.5, 163.1 - 30.0, 2.6)],
                       flash=[(-10.5, 163.1 - 15.0, 1.6)])),
    'xiaomi-13t': dict(name='Xiaomi 13T', cam_box=[(-8.3, 28.0, 40.8, 43.1, 4.0, 1.0)], H=162.2, W=75.7, D=8.5, rc=8.6, re=2.5, frame=ALU('#26282b'), back='#1f2124', back_r=0.4, back_cc=None,
                       bezel=1.5, cut='hole', cam=dict(bump=(-16.8, 162.2 - 21.5, 31.0, 31.0, 8.0, 1.4), bump_col='#2c2e32', bump_r=0.2,
                       lens_ring='darkchrome', lens_rise=1.1,
                       lenses=[(-24.0, 162.2 - 14.2, 5.4, 'black'), (-24.0, 162.2 - 28.8, 5.4, 'black'), (-9.6, 162.2 - 14.2, 4.4, 'black')],
                       flash=[(-9.6, 162.2 - 27.6, 1.6)])),
    'xiaomi-14t': dict(name='Xiaomi 14T', cam_box=[(-9.8, 27.8, 43.3, 43.8, 6.0)], H=160.5, W=75.1, D=7.8, rc=8.4, re=2.2, frame=ALU('#8a8d91'), back='#9a9da1', back_r=0.4, back_cc=None,
                       bezel=1.4, cut='hole', cam=dict(bump=(-16.5, 160.5 - 21.5, 31.0, 31.0, 8.0, 1.4), bump_col='#a5a8ac', bump_r=0.2,
                       lens_ring='darkchrome', lens_rise=1.1,
                       lenses=[(-23.8, 160.5 - 14.2, 5.1, 'black'), (-23.8, 160.5 - 28.8, 5.1, 'black'), (-9.2, 160.5 - 14.2, 5.1, 'black')],
                       flash=[(-9.2, 160.5 - 28.8, 1.7)])),
    'xiaomi-15t': dict(name='Xiaomi 15T', cam_box=[(-10.6, 27.8, 44.6, 44.6, 9.0)], H=163.2, W=78.0, D=7.5, rc=8.6, re=2.0, frame=ALU('#6d6f73'), back='#7b7d81', back_r=0.42, back_cc=None,
                       bezel=1.3, cut='hole', cam=dict(bump=(-17.2, 163.2 - 22.0, 33.0, 33.0, 8.5, 1.5), bump_col='#86888c', bump_r=0.2,
                       lens_ring='darkchrome', lens_rise=1.2,
                       lenses=[(-24.8, 163.2 - 14.3, 5.4, 'black'), (-24.8, 163.2 - 29.7, 5.4, 'black'), (-9.6, 163.2 - 14.3, 5.4, 'black')],
                       flash=[(-9.6, 163.2 - 29.7, 1.7)])),
    # ---- Redmi Note series
    'redmi-note-12': dict(name='Redmi Note 12', cam_box=[(-15.4, 28.0, 32.1, 41.7, 4.0, 0.7)], H=165.66, W=76.21, D=7.85, rc=9.0, re=2.0, frame=PLA('#b7c7d6'), back='#c3d3e2', back_r=0.12, back_cc=1.0,
                          bezel=2.0, cut='hole', cam=dict(lens_ring='darkchrome', lens_rise=1.0,
                          lenses=[(-27.0, 165.66 - 13.5, 5.0, 'darkchrome'), (-27.0, 165.66 - 26.8, 4.0, 'darkchrome'), (-27.0, 165.66 - 38.0, 2.6, 'darkchrome')],
                          flash=[(-18.6, 165.66 - 13.5, 1.6)])),
    'redmi-note-13': dict(name='Redmi Note 13', H=162.24, W=75.55, D=7.97, rc=9.0, re=2.0, frame=PLA('#1f2023'), back='#232427', back_r=0.4, back_cc=None,
                          bezel=1.9, cut='hole', cam=dict(lens_ring='darkchrome', lens_rise=1.1,
                          lenses=[(-26.8, 162.24 - 13.5, 5.6, 'darkchrome'), (-26.8, 162.24 - 27.6, 4.4, 'darkchrome'), (-26.8, 162.24 - 39.0, 2.6, 'darkchrome')],
                          flash=[(-18.0, 162.24 - 39.0, 1.6)])),
    'redmi-note-14': dict(name='Redmi Note 14', cam_box=[(-10.9, 28.7, 43.3, 46.0, 8.0, 0.8)], H=163.25, W=76.55, D=8.16, rc=9.2, re=2.2, frame=PLA('#b6a8d2'), back='#c2b5dc', back_r=0.4, back_cc=None,
                          bezel=1.9, cut='hole', cam=dict(bump=(-20.5, 163.25 - 24.5, 26.0, 33.0, 9.0, 1.3), bump_col='#b3a5cf', bump_r=0.25,
                          lens_ring='darkchrome', lens_rise=1.0,
                          lenses=[(-25.0, 163.25 - 15.0, 4.8, 'black'), (-25.0, 163.25 - 29.0, 4.8, 'black'), (-14.0, 163.25 - 15.0, 2.4, 'black')],
                          flash=[(-14.0, 163.25 - 27.0, 1.5)])),
    # ---- POCO M series
    'poco-m4': dict(name='Poco M4', cam_box=[(0.0, 27.2, 74.0, 39.0, 1.5, 0.45)], H=164.0, W=76.1, D=8.9, rc=9.0, re=3.0, frame=PLA('#f0c400'), back='#f4c800', back_r=0.4, back_cc=None,
                    bezel=2.2, cut='drop', cam=dict(band=(-11.0, 164.0 - 20.0, 50.0, 21.0, 0.6), band_rc=5.0, lens_ring='graphite',
                    lenses=[(-28.5, 164.0 - 20.0, 4.6), (-15.5, 164.0 - 20.0, 2.6)], flash_pill=[(-4.0, 164.0 - 20.0, 2.4, 3.6)])),
    'poco-m5': dict(name='Poco M5', cam_box=[(0.0, 27.3, 74.0, 38.8, 1.5, 0.45)], H=164.0, W=76.1, D=8.9, rc=9.0, re=3.0, frame=PLA('#f0c400'), back='#f4c800', back_r=0.4, back_cc=None,
                    bezel=2.2, cut='drop', cam=dict(band=(0, 164.0 - 20.5, 73.0, 23.0, 0.6), band_rc=5.0, lens_ring='graphite',
                    lenses=[(-27.5, 164.0 - 20.5, 4.8), (-14.0, 164.0 - 20.5, 2.6), (-3.0, 164.0 - 20.5, 2.6)], flash_pill=[(8.0, 164.0 - 20.5, 2.4, 3.6)])),
    'poco-m6': dict(name='Poco M6', H=168.6, W=76.3, D=8.3, rc=9.2, re=2.4, frame=PLA('#2a2b2e'), back='#2e2f33', back_r=0.35, back_cc=None,
                    bezel=2.2, cut='drop', cam=dict(lens_ring='darkchrome', lens_rise=1.2,
                    lenses=[(-26.0, 168.6 - 15.5, 6.0, 'darkchrome'), (-26.0, 168.6 - 32.0, 4.6, 'darkchrome')], flash=[(-15.5, 168.6 - 23.5, 1.6)])),
    'poco-m7': dict(name='Poco M7', cam_box=[(-21.0, 33.5, 25.5, 53.6, 12.7, 1.2)], H=169.48, W=80.45, D=8.40, rc=9.4, re=2.4, frame=PLA('#c9cbce'), back='#c3c5c8', back_r=0.4, back_cc=None,
                    bezel=2.2, cut='hole', cam=dict(lenses=[])),
    # ---- vivo X Pro series: the big round camera module centred near the top
    'vivo-x100-pro': dict(name='vivo X100 Pro', cam_lenses=False, cam_box=[(0.0, 35.8, 57.4, 57.4, 28.6, 1.7)], H=164.05, W=75.28, D=8.91, rc=8.6, re=4.0, frame=ALU('#1f2023'), back='#1b1c1f', back_r=0.45, back_cc=None,
                          bezel=1.4, cut='hole', cam=dict(ring=(0.0, 164.05 - 33.0, 26.0, 3.2), ring_mat='darkchrome', lens_rise=0.6, lens_ring='black',
                          lenses=[(-9.5, 164.05 - 26.0, 6.0), (9.5, 164.05 - 26.0, 6.0), (0.0, 164.05 - 43.0, 6.0)],
                          flash=[(0.0, 164.05 - 30.5, 1.4)])),
    'vivo-x200-pro': dict(name='vivo X200 Pro', cam_lenses=False, cam_box=[(0.0, 38.9, 58.5, 58.5, 29.2, 1.6)], H=162.36, W=75.95, D=8.49, rc=8.4, re=3.8, frame=ALU('#8b8d90'), back='#9a9c9f', back_r=0.4, back_cc=None,
                          bezel=1.3, cut='hole', cam=dict(ring=(0.0, 162.36 - 33.0, 26.5, 3.0), ring_mat='steel', lens_rise=0.6, lens_ring='black',
                          lenses=[(-9.8, 162.36 - 26.0, 6.2), (9.8, 162.36 - 26.0, 6.2), (0.0, 162.36 - 43.5, 6.2)],
                          flash=[(0.0, 162.36 - 30.8, 1.4)])),
    'vivo-x300-pro': dict(name='vivo X300 Pro', cam_lenses=False, cam_box=[(-0.4, 37.0, 56.5, 56.5, 28.2, 1.6)], H=161.2, W=75.48, D=7.99, rc=8.4, re=3.6, frame=ALU('#6b5a4a'), back='#7a6756', back_r=0.4, back_cc=None,
                          bezel=1.2, cut='hole', cam=dict(ring=(0.0, 161.2 - 32.5, 26.0, 3.0), ring_mat='darkchrome', lens_rise=0.6, lens_ring='black',
                          lenses=[(-9.6, 161.2 - 25.6, 6.0), (9.6, 161.2 - 25.6, 6.0), (0.0, 161.2 - 42.6, 6.2)],
                          flash=[(0.0, 161.2 - 30.2, 1.4)])),
    # Pixel 6a, Google's spec sheet (152.2 x 71.8 x 8.9 mm) and store images: Sage, black glass camera bar across the
    # back, two lenses on the left, flash on the right
    'pixel-6a': dict(name='Google Pixel 6a', H=152.2, W=71.8, D=8.9, rc=8.2, re=2.6, frame=ALU('#aebba7'), back='#bac6b4', back_r=0.45, back_cc=None,
                     bezel=2.4, cut='hole', cam=dict(visor=(152.2 - 19.8, 14.6, 1.1), visor_mat=('#111214', 0.0, 0.1), window=(-31.0, -2.0), window_h=11.4,
                     lens_ring='black', lens_rise=0.3, lenses=[(-23.4, 152.2 - 19.8, 3.0, 'graphite'), (-11.6, 152.2 - 19.8, 3.0, 'graphite')],
                     flash=[(16.6, 152.2 - 19.8, 1.6)])),
    # Pixel 9a, Google's spec sheet (154.7 x 73.3 x 8.9 mm) and store images: Porcelain, flat back, a black camera pill
    # nearly flush at the top left with two lenses, the flash beside it
    'pixel-9a': dict(name='Google Pixel 9a', cam_lenses=False, cam_box=[(-13.4, 23.3, 30.9, 17.5, 8.7, 0.6)], H=154.7, W=73.3, D=8.9, rc=10.6, re=2.8, frame=ALU('#a4aad6'), back='#aab0dc', back_r=0.45, back_cc=None,
                     bezel=2.2, cut='hole', cam=dict(pill=(-13.5, 154.7 - 23.9, 31.0, 17.0, 0.55, ('#1a1b1d', 0.0, 0.18)), window=(-27.4, 0.4, 15.0),
                     lens_ring='black', lens_rise=0.25, lenses=[(-20.4, 154.7 - 23.9, 3.2, 'graphite'), (-6.8, 154.7 - 23.9, 3.2, 'graphite')],
                     flash=[(9.7, 154.7 - 23.9, 1.6)])),
    # Pixel 8a, Google hardware diagram (support.google.com/pixelphone/answer/7157629), orthographic back view: Bay
    'pixel-8a': dict(name='Google Pixel 8a', cam_lenses=False, cam_box=[(0.0, 22.2, 72.2, 18.2, 1.6, 1.25)], H=152.1, W=72.7, D=8.9, rc=11.8, re=3.2, frame=ALU('#7f9fdc'), back='#8eaee8', back_r=0.5, back_cc=None,
                     bezel=2.4, cut='hole', cam=dict(visor=(152.1 - 21.6, 18.3, 1.25), window=(-26.7, 0.9), window_h=13.8, lens_ring='black', lens_rise=0.35,
                     lenses=[(-19.6, 152.1 - 21.6, 3.0, 'graphite'), (-6.2, 152.1 - 21.6, 3.1, 'graphite')], flash=[(20.4, 152.1 - 21.6, 1.7)])),
    # Pixel 10 Pro XL, store.google.com configurator image: Moonstone, free-standing metal camera island with a black pill window
    'pixel-10-pro-xl': dict(name='Google Pixel 10 Pro XL', cam_lenses=False, cam_box=[(0.15, 25.4, 68.7, 23.2, 11.6, 1.6)], H=162.8, W=76.6, D=8.5, rc=9.2, re=1.8, frame=STEEL('#a3abbd'), back='#8b93a6', back_r=0.6, back_cc=None,
                            bezel=1.4, cut='hole',
                            cam=dict(pill=(-0.2, 162.8 - 27.0, 69.6, 24.1, 2.6, ('#a7afc0', 1.0, 0.22)), window=(-33.9, 17.2, 22.8),
                            lens_ring='black', lens_rise=0.3,
                            lenses=[(-23.8, 162.8 - 27.0, 4.0), (-7.3, 162.8 - 27.0, 5.7), (6.0, 162.8 - 27.0, 3.8, 'sq')],
                            flash=[(24.1, 162.8 - 21.9, 3.0)], grey_dots=[(24.1, 162.8 - 31.6, 3.2)])),
    # Galaxy S23 Ultra, samsung.com 'deviceback' gallery image: Phantom Black, five free-standing lens rings, no bump
    'samsung-s23-ultra': dict(name='Samsung S23 Ultra', H=163.4, W=78.1, D=8.9, rc=5.0, re=1.6, frame=ALU('#2c2d30'), back='#2a2b2e', back_r=0.42, back_cc=None,
                              bezel=1.3, cut='hole', spen=True, cam=dict(lens_ring='onyx', lens_rise=1.6,
                              lenses=[(-24.7, 163.4 - 12.66, 6.6), (-24.7, 163.4 - 30.7, 6.6), (-24.7, 163.4 - 48.8, 6.6), (-7.85, 163.4 - 30.85, 4.2, 'black')],
                              slots=[(-7.85, 163.4 - 12.4, 8.6, 8.6)], flash=[(-7.85, 163.4 - 21.6, 1.5)])),
}


# ================================================================ drones
def prop(parts, x, y, z, R, blades=2, colour='#1b1c1e', ang0=0.0):
    pm = mat(colour, 0.0, 0.45)
    for k in range(blades):
        a = ang0 + 2 * math.pi * k / blades
        b = slab(R * 0.92, 2.2, 1.1, 1.0, 0.5, (R * 0.5, 0, 0), nc=4, nphi=2)   # a blade along +x, lying flat
        b.p = [[p[0], p[1], p[2]] for p in b.p]
        # lay it flat: the slab is W (x) x H (y) x D (z); swap y and z so it is wide in z and thin in y
        b.p = [[p[0], p[2], p[1] * 6.5] for p in b.p]
        b.n = [[n[0], n[2], n[1]] for n in b.n]
        b = fix_winding(b)
        b = rot_y(b, a)
        b.p = [[p[0] + x * MM, p[1] + y * MM, p[2] + z * MM] for p in b.p]
        parts.append(('Propeller blade', pm, b))
    parts.append(('Propeller hub', pm, cyl(4.0 * MM, 3.0 * MM, 'y', [x * MM, (y + 0.5) * MM, z * MM], seg=20)))


def guard(parts, x, y, z, R, h, th, colour):
    gm = mat(colour, 0.0, 0.45)
    parts.append(('Prop guard', gm, lathe([(-h / 2, R), (h / 2, R), (h / 2, R), (h / 2, R + th), (h / 2, R + th), (-h / 2, R + th), (-h / 2, R + th), (-h / 2, R)],
                                          (0, 1, 0), [x * MM, y * MM, z * MM], 64)))


def arm(parts, p0, p1, w, h, m_):
    (x0, y0, z0), (x1, y1, z1) = p0, p1
    L = math.hypot(x1 - x0, z1 - z0)
    a = math.atan2(-(z1 - z0), x1 - x0)
    b = rbox(L * MM, h * MM, w * MM, min(w, h) * 0.3 * MM, [0, 0, 0])
    b = rot_y(b, a)
    b.p = [[p[0] + (x0 + x1) / 2 * MM, p[1] + (y0 + y1) / 2 * MM, p[2] + (z0 + z1) / 2 * MM] for p in b.p]
    parts.append(('Arm', m_, b))


def motor(parts, x, y, z, r, h, colour):
    mm_ = mat(colour, 0.6, 0.35)
    parts.append(('Motor', mm_, lathe([(0, 0), (0, r), (0, r), (h, r * 0.92), (h, r * 0.92), (h, 0)], (0, 1, 0), [x * MM, y * MM, z * MM], 32)))


def gimbal_cam(parts, x, y, z, r, colour, lenses=((0, 0, 4.2),)):
    gm = mat(colour, 0.2, 0.4)
    parts.append(('Gimbal', gm, rbox(2 * r * MM, 2 * r * MM, 2 * r * 1.05 * MM, r * 0.45 * MM, [x * MM, y * MM, z * MM])))
    for dx, dy, lr in lenses:
        parts.append(('Camera ring', mat('#1b1c1f', 0.6, 0.3), lathe([(0, lr + 0.9), (0.8, lr + 0.9), (0.8, lr + 0.9), (0.8, lr), (0.8, lr)],
                                                                      (0, 0, 1), [(x + dx) * MM, (y + dy) * MM, (z + r * 1.05) * MM], 40)))
        parts.append(('Camera lens', LENS, disc(lr, z + r * 1.05 + 0.78, 1, (x + dx, y + dy), 40)))
        parts.append(('Camera coating', COAT, disc(lr * 0.5, z + r * 1.05 + 0.8, 1, (x + dx, y + dy), 28)))


def dmat(c, m=0.0, r=0.5, cc=None):
    """Drone material: double sided (lofted shells are open in places)."""
    k = mat(c, m, r, cc=cc)
    MATS[k]['ds'] = True
    return k


DGLASS = None


def drone_lens_mats():
    return (dmat('#1b1c1f', 0.7, 0.3), dmat('#050608', 0.2, 0.05, cc=1.0), dmat('#17162e', 0.9, 0.15))


def drone_air3():
    """DJI Air 3, from the DJI Store product image (front, from above) and the official spec sheet:
    unfolded 258.8 x 326 x 105.8 mm (L x W x H, without propellers), 8.8-inch two-blade props with orange tips."""
    P = []
    grey, grey_d, black = dmat('#a9acb0', 0.05, 0.5), dmat('#8f9297', 0.05, 0.5), dmat('#141517', 0.1, 0.45)
    LM = drone_lens_mats()
    # fuselage: rounded box, highest over the front shoulders, nose sloping down to the gimbal bay
    P.append(('Body', grey, dp.loft_panels([(-112, 25, 21, 66, 41, 4), (-105, 34, 29, 74, 34, 5), (-60, 39, 33, 80, 30, 5), (20, 42, 35, 82, 30, 5),
                                            (56, 41, 34, 83, 33, 5), (78, 37, 30, 79, 40, 5), (90, 30, 22, 70, 47, 4), (95, 22, 15, 63, 52, 3)])))
    # battery seam across the top and the rear vents
    P.append(('Battery seam', black, dp.loft_panels([(-40.6, 39.4, 33.4, 80.4, 30.4, 5), (-39.4, 39.4, 33.4, 80.4, 30.4, 5)])))
    # two rounded shoulders over the forward vision sensors
    for sx in (-1, 1):
        dp.slab_panel(P, grey, (sx * 23, 79, 65), (24, 14, 38), r=3.2, taper=3)
        dp.lens_front(P, LM, sx * 23, 72, 86.5, 4.4, ring=1.2, normal=(sx * 0.25, 0.1, 1))          # forward fisheye pair
        dp.lens_front(P, LM, sx * 20, 66, -108, 3.6, ring=1.0, normal=(sx * 0.2, 0.1, -1))          # backward pair
        dp.lens_front(P, LM, sx * 18, 29.5, 10, 3.2, ring=0.9, normal=(0, -1, 0))                   # downward pair
    # gimbal bay and the dual camera head (wide on top, tele below)
    dp.slab_panel(P, black, (0, 44, 84), (40, 22, 22), r=4)
    dp.box(P, black, (0, 40, 92), (30, 10, 8), r=3)                 # yoke
    dp.box(P, black, (0, 33, 100), (34, 38, 24), r=7, n=3.2)        # camera head
    dp.lens_front(P, LM, 0, 41, 112, 7.4, ring=1.6)
    dp.lens_front(P, LM, 0, 24.5, 112, 5.4, ring=1.3)
    # arms: front pair low, swinging forward with landing legs; rear pair high, swinging back
    mot_f, mot_r = (150, 60, 96), (138, 66, -142)
    for sx in (-1, 1):
        fx, fy, fz = mot_f; rx, ry, rz = mot_r
        P.append(('Front arm', grey, dp.hard(dp.tube([(sx * 34, 50, 50), (sx * 80, 54, 74), (sx * (fx - 10), fy - 4, fz - 4)], [(7, 6, 8), (6, 5, 8), (6, 5.5, 8)]))))
        P.append(('Front leg', grey, dp.hard(dp.tube([(sx * fx, fy - 6, fz), (sx * (fx - 2), 18, fz + 2), (sx * (fx - 3), 1.5, fz + 3)], [(6.5, 6, 2.6), (5, 5, 2.6), (3.6, 3.6, 2.4)]))))
        P.append(('Rear arm', grey, dp.hard(dp.tube([(sx * 32, 62, -70), (sx * 80, 64, -104), (sx * (rx - 10), ry - 4, rz + 6)], [(7, 6, 8), (6, 5, 8), (6, 5.5, 8)]))))
        for (mx, my, mz) in ((sx * fx, fy, fz), (sx * rx, ry, rz)):
            P.append(('Motor mount', grey, dp.revolve([(15, -8), (15.5, -2), (14, 0)], (mx, my, mz), 40)))
            dp.motor(P, dmat('#3b3d41', 0.6, 0.35), dmat('#2a2b2e', 0.5, 0.4), mx, my, mz, 13, 13)
            dp.propeller(P, dmat('#18191b', 0.0, 0.42), dmat('#f39a1e', 0.0, 0.45), mx, my + 14.5, mz, 111, 2,
                         ang0=(0.35 if sx > 0 else -0.35) + (0.0 if mz > 0 else 1.2), chord=(12, 5.5), twist=(20, 7), tip=9, hub_r=7, hub_mat=dmat('#2a2b2e', 0.4, 0.4))
    # rear feet under the battery
    for sx in (-1, 1):
        dp.slab_panel(P, black, (sx * 22, 28, -80), (12, 4, 30), r=1.8)
    return P


def drone_air2s():
    """DJI Air 2S, from the DJI official spec sheet: unfolded 183 x 253 x 77 mm (L x W x H), 595 g, 7238F props,
    a single 1-inch camera on a three-axis gimbal. Same family layout as the Air 3, scaled to size."""
    P = []
    grey, grey_d, black = dmat('#9a9da2', 0.05, 0.5), dmat('#83868b', 0.05, 0.5), dmat('#141517', 0.1, 0.45)
    LM = drone_lens_mats()
    # fuselage: rounded box, highest over the front shoulders, nose sloping down to the gimbal bay
    P.append(('Body', grey, dp.loft_panels([(-112, 25, 21, 66, 41, 4), (-105, 34, 29, 74, 34, 5), (-60, 39, 33, 80, 30, 5), (20, 42, 35, 82, 30, 5),
                                            (56, 41, 34, 83, 33, 5), (78, 37, 30, 79, 40, 5), (90, 30, 22, 70, 47, 4), (95, 22, 15, 63, 52, 3)])))
    # battery seam across the top and the rear vents
    P.append(('Battery seam', black, dp.loft_panels([(-40.6, 39.4, 33.4, 80.4, 30.4, 5), (-39.4, 39.4, 33.4, 80.4, 30.4, 5)])))
    # two rounded shoulders over the forward vision sensors
    for sx in (-1, 1):
        dp.slab_panel(P, grey, (sx * 23, 79, 65), (24, 14, 38), r=3.2, taper=3)
        dp.lens_front(P, LM, sx * 23, 72, 86.5, 4.4, ring=1.2, normal=(sx * 0.25, 0.1, 1))          # forward fisheye pair
        dp.lens_front(P, LM, sx * 20, 66, -108, 3.6, ring=1.0, normal=(sx * 0.2, 0.1, -1))          # backward pair
        dp.lens_front(P, LM, sx * 18, 29.5, 10, 3.2, ring=0.9, normal=(0, -1, 0))                   # downward pair
    # gimbal bay and the dual camera head (wide on top, tele below)
    dp.slab_panel(P, black, (0, 44, 84), (40, 22, 22), r=4)
    dp.box(P, black, (0, 40, 92), (30, 10, 8), r=3)                 # yoke
    dp.box(P, black, (0, 33, 100), (34, 38, 24), r=7, n=3.2)        # camera head
    dp.lens_front(P, LM, 0, 33, 112, 10.5, ring=2.0)              # single 1-inch camera
    # arms: front pair low, swinging forward with landing legs; rear pair high, swinging back
    mot_f, mot_r = (150, 60, 96), (138, 66, -142)
    for sx in (-1, 1):
        fx, fy, fz = mot_f; rx, ry, rz = mot_r
        P.append(('Front arm', grey, dp.hard(dp.tube([(sx * 34, 50, 50), (sx * 80, 54, 74), (sx * (fx - 10), fy - 4, fz - 4)], [(7, 6, 8), (6, 5, 8), (6, 5.5, 8)]))))
        P.append(('Front leg', grey, dp.hard(dp.tube([(sx * fx, fy - 6, fz), (sx * (fx - 2), 18, fz + 2), (sx * (fx - 3), 1.5, fz + 3)], [(6.5, 6, 2.6), (5, 5, 2.6), (3.6, 3.6, 2.4)]))))
        P.append(('Rear arm', grey, dp.hard(dp.tube([(sx * 32, 62, -70), (sx * 80, 64, -104), (sx * (rx - 10), ry - 4, rz + 6)], [(7, 6, 8), (6, 5, 8), (6, 5.5, 8)]))))
        for (mx, my, mz) in ((sx * fx, fy, fz), (sx * rx, ry, rz)):
            P.append(('Motor mount', grey, dp.revolve([(15, -8), (15.5, -2), (14, 0)], (mx, my, mz), 40)))
            dp.motor(P, dmat('#3b3d41', 0.6, 0.35), dmat('#2a2b2e', 0.5, 0.4), mx, my, mz, 13, 13)
            dp.propeller(P, dmat('#18191b', 0.0, 0.42), dmat('#5b5e63', 0.0, 0.45), mx, my + 14.5, mz, 111, 2,
                         ang0=(0.35 if sx > 0 else -0.35) + (0.0 if mz > 0 else 1.2), chord=(12, 5.5), twist=(20, 7), tip=9, hub_r=7, hub_mat=dmat('#2a2b2e', 0.4, 0.4))
    # rear feet under the battery
    for sx in (-1, 1):
        dp.slab_panel(P, black, (sx * 22, 28, -80), (12, 4, 30), r=1.8)
    # Air 2S is smaller than the Air 3: scale the Air 3 layout to the official unfolded size 183 x 253 x 77 mm
    S = np.array([253 / 326, 77 / 105.8, 183 / 258.8])
    for _, _, m in P:
        m.p = (np.asarray(m.p) * S).tolist()
        n = np.asarray(m.n) / S
        m.n = (n / np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]).tolist()
    return P




def drone_avata2():
    """DJI Avata 2, from the DJI Store front and three-quarter images: 185 x 212 x 64 mm. Four thin guard hoops around
    three-blade props, a narrow central body with the battery standing on top, camera in a grey frame with orange
    strips, heatsink fins under the nose."""
    P = []
    body, dark, hoop = dmat('#3b3d41', 0.05, 0.55), dmat('#202124', 0.05, 0.5), dmat('#3a3c40', 0.05, 0.45)
    LM = drone_lens_mats()
    orange = dmat('#f07a1a', 0.0, 0.4)
    # central body: narrow, deep; battery on top with a glossy black lid
    P.append(('Body', body, dp.loft_panels([(-74, 15, 13, 38, 14, 3), (-66, 19, 17, 42, 12, 4), (30, 20, 18, 44, 12, 4), (58, 19, 17, 44, 14, 4), (68, 16, 14, 42, 18, 3)])))
    P.append(('Battery', dmat('#56595e', 0.05, 0.5), dp.loft_panels([(-62, 11, 10, 63, 40, 2.5), (-59, 13, 12, 64, 40, 3), (50, 13, 12, 64, 40, 3), (55, 11, 10, 62, 42, 2.5)])))
    P.append(('Battery lid', dmat('#121315', 0.1, 0.2, cc=1.0), dp.loft_panels([(-54, 10.5, 10.5, 64.5, 63.6, 0.4), (48, 10.5, 10.5, 64.5, 63.6, 0.4)])))
    P.append(('Battery seam', dark, dp.loft_panels([(-63.4, 13.4, 13.4, 44.4, 41.6, 1), (56.4, 13.4, 13.4, 44.4, 41.6, 1)])))
    # camera frame, orange strips, camera, heatsink
    dp.slab_panel(P, dmat('#4a4c50', 0.05, 0.5), (0, 31, 70), (40, 32, 12), r=4)
    for sx in (-1, 1):
        dp.slab_panel(P, orange, (sx * 18.6, 31, 76.4), (2.8, 26, 1.6), r=0.8)
    dp.slab_panel(P, dmat('#141517', 0.1, 0.4), (0, 31, 76), (30, 28, 10), r=6)
    dp.lens_front(P, LM, 0, 31, 81, 7.6, ring=2.0)
    for k in range(6):                             # heatsink fins under the camera
        dp.slab_panel(P, dark, (0, 15 + k * 2.2, 66), (30, 0.9, 10), r=0.3)
    for sx in (-1, 1):
        dp.lens_front(P, LM, sx * 8, 11.5, 20, 2.4, ring=0.7, normal=(0, -1, 0))
    # frame arms out to the motors, thin hoops, motors, props
    for sx in (-1, 1):
        for sz in (-1, 1):
            cx, cz = sx * 62, sz * 50
            P.append(('Frame arm', dark, dp.hard(dp.tube([(sx * 16, 18, sz * 26), (sx * 40, 17, sz * 40), (cx, 17, cz)], [(6, 3, 8), (5, 2.6, 8), (5, 2.6, 8)]))))
            dp.ring_band(P, hoop, cx, 27, cz, 42.2, 2.0, 7.5)          # guard hoop
            dp.ring_band(P, dark, cx, 18.5, cz, 39.0, 2.0, 2.2)        # lower ring
            for k in range(3):
                a = math.pi / 2 + k * 2 * math.pi / 3 + (0.5 if sx * sz > 0 else -0.5)
                dp.bar(P, dark, (cx + 8 * math.cos(a), 17.5, cz - 8 * math.sin(a)), (cx + 39 * math.cos(a), 18.5, cz - 39 * math.sin(a)), 1.8, 1.3)
                dp.bar(P, hoop, (cx + 39 * math.cos(a + 0.4), 19, cz - 39 * math.sin(a + 0.4)), (cx + 42 * math.cos(a + 0.4), 24, cz - 42 * math.sin(a + 0.4)), 1.2, 1.2)
            dp.motor(P, dmat('#1d1e21', 0.6, 0.35), dark, cx, 17, cz, 10, 9)
            dp.propeller(P, dmat('#1c1d20', 0.0, 0.42), None, cx, 28.5, cz, 38, 3, ang0=sx * sz * 0.4, chord=(10, 7), twist=(24, 12), hub_r=5)
    return P


def drone_neo():
    """DJI Neo, rebuilt from DJI's own product photos (DJI Store front view; dji.com hand-launch shot and prop-guard
    close-up) and the spec sheet: 130 x 157 x 48.5 mm. Front is +z. Guards 29.5 mm in radius, centred 49 mm out
    and 35.5 mm fore and aft (measured on the front photo).
    Body: a low, rounded shell, widest round the camera and narrowing towards the tail, gently domed; the nose is a
    hood round a large dark camera opening with the lens in it; on the flat ahead of the dome, a row of four green
    status lights over the mode button. Guards: a solid outer wall with a rounded lip, a flat top grille (inner
    ring, V bars to the lip making diamond windows), spokes under the motor, joined to the body by smooth arms."""
    P = []
    body = dmat('#cdd0cf', 0.0, 0.42)
    guard = dmat('#c6c9c8', 0.0, 0.48)
    groove = dmat('#9a9d9e', 0.0, 0.55)
    black = dmat('#141517', 0.1, 0.4)
    bay = dmat('#08090a', 0.0, 0.25, cc=1.0)
    led = dmat('#5fe68a', 0.0, 0.2)
    prop_m = dmat('#3a3c3f', 0.0, 0.42)
    motor_m = dmat('#1d1e21', 0.5, 0.38)
    LM = drone_lens_mats()

    # body: rear -> front (z, half width, top, bottom, squareness)
    P.append(('Body', body, dp.loft_z([(-60, 6, 31, 15, 2.4), (-57, 11, 35, 10, 2.5), (-48, 14.5, 38, 7.5, 2.6),
                                      (-20, 17, 41, 6, 2.6), (12, 20, 42.5, 5.5, 2.6), (36, 22.5, 42, 5.2, 2.7),
                                      (50, 23.5, 40.5, 5.2, 2.9), (58, 23, 37.5, 5.8, 3.1), (63, 21, 34, 7.0, 3.2),
                                      (65, 18.5, 31, 9.0, 3.2)], 72)))
    # camera opening in the nose hood and the lens in it
    dp.slab_panel(P, bay, (0, 19.5, 63.6), (30.0, 19.0, 3.6), r=6.0)
    dp.slab_panel(P, black, (0, 19.0, 62.8), (26.0, 16.0, 3.0), r=5.0)
    dp.lens_front(P, (dmat('#3a3c40', 0.7, 0.32), LM[1], LM[2]), -1.5, 18.2, 64.6, 6.2, ring=1.2, depth=1.4)
    dp.lens_front(P, (dmat('#1e1f22', 0.6, 0.3), LM[1], LM[2]), -1.5, 18.2, 65.2, 4.6, ring=0.9, depth=1.4)
    # status lights and mode button on the flat ahead of the dome (it slopes down to the nose)
    for k in range(4):
        dp.box(P, led, (-6.0 + k * 4.0, 41.0, 48.5), (2.2, 1.2, 1.6), r=0.5)
    dp.box(P, groove, (0, 39.0, 54.0), (12.5, 1.2, 4.6), r=0.5)
    dp.box(P, dmat('#e3e5e4', 0.0, 0.35), (0, 39.4, 54.0), (11.5, 1.2, 3.8), r=0.5)
    for k, x in enumerate((-8.5, -4.5, 4.5, 8.5)):           # small mode icons beside the lights
        dp.box(P, groove, (x, 41.2, 44.0), (1.4, 1.0, 1.4), r=0.4)
    # parting line round the shell
    P.append(('Shell seam', groove, dp.loft_z([(-56, 11.6, 23.6, 22.4, 2.5), (-48, 14.85, 23.6, 22.4, 2.6), (36, 22.85, 23.6, 22.4, 2.7), (50, 23.85, 23.6, 22.4, 2.9)], 72)))
    # feet
    for sx in (-1, 1):
        for zz in (46.0, -44.0):
            dp.box(P, groove, (sx * 10.0, 3.0, zz), (5.0, 6.0, 7.0), r=2.2)

    R, CX, CZ = 29.5, 49.0, 35.5
    for sx in (-1, 1):
        for sz in (-1, 1):
            cx, cz = sx * CX, sz * CZ
            y0, y1 = 16.0, 30.0                               # guard wall bottom / top
            P.append(('Guard wall', guard, dp.revolve([(R + 0.3, 0.0), (R + 0.9, 1.2), (R + 0.9, y1 - y0 - 2.0), (R + 1.5, y1 - y0 - 0.6),
                                                       (R + 1.0, y1 - y0), (R - 1.6, y1 - y0), (R - 1.8, y1 - y0 - 1.2), (R - 0.9, y1 - y0 - 2.4),
                                                       (R - 0.9, 0.8), (R - 0.4, 0.0), (R + 0.3, 0.0)], (cx, y0, cz), 120)))
            ring = lambda rr, yy, n=72: [(cx + rr * math.cos(2 * math.pi * j / n), yy, cz - rr * math.sin(2 * math.pi * j / n)) for j in range(n + 1)]
            ri = R * 0.55
            P.append(('Guard inner ring', guard, dp.tube(ring(ri, y1 + 0.2), [(0.9, 0.9, 2.4)] * 73, 12)))
            for k in range(4):                                # V bars: lip -> inner ring, forming diamond windows
                a = math.pi / 4 + k * math.pi / 2
                for da in (-0.55, 0.55):
                    p0 = (cx + (R - 1.2) * math.cos(a), y1 - 0.2, cz - (R - 1.2) * math.sin(a))
                    p1 = (cx + ri * math.cos(a + da), y1 + 0.2, cz - ri * math.sin(a + da))
                    dp.bar(P, guard, p0, p1, 0.85, 0.85)
                b_ = a + math.pi / 4                          # straight spokes between the Vs
                dp.bar(P, guard, (cx + (R - 1.2) * math.cos(b_), y1 - 0.2, cz - (R - 1.2) * math.sin(b_)),
                       (cx + ri * math.cos(b_), y1 + 0.2, cz - ri * math.sin(b_)), 0.75, 0.75)
                # spokes under the motor
                dp.bar(P, guard, (cx + (R - 0.8) * math.cos(a), y0 + 0.6, cz - (R - 0.8) * math.sin(a)),
                       (cx + 6.0 * math.cos(a), y0 - 1.0, cz - 6.0 * math.sin(a)), 1.2, 1.0)
            P.append(('Motor mount', guard, dp.revolve([(7.0, 0.0), (7.0, 1.6), (6.0, 2.2), (0.0, 2.2)], (cx, y0 - 2.2, cz), 48)))
            dp.motor(P, motor_m, black, cx, y0, cz, 6.4, 8.0)
            dp.propeller(P, prop_m, None, cx, y0 + 9.6, cz, 26.0, 2, ang0=0.4 * sx * sz, chord=(8.5, 4.0), twist=(18, 8), hub_r=3.6)
            # arm from the body side to the wall, swept smoothly
            d = np.array([-sx * CX, -sz * CZ], float); d /= np.linalg.norm(d)
            bx, bz = cx + d[0] * (R - 0.6), cz + d[1] * (R - 0.6)
            P.append(('Guard arm', guard, dp.tube([(sx * 15.0, 22.0, sz * 26.0), ((sx * 15.0 + bx) / 2, 21.0, (sz * 26.0 + bz) / 2), (bx, 21.0, bz)],
                                                   [(5.0, 3.6, 3.0), (4.2, 3.0, 3.0), (5.0, 3.6, 3.0)], 24)))
    return P


def drone_anafi():
    """Parrot ANAFI, from Parrot's support imagery and spec sheet: 175 x 240 x 65 mm unfolded, slim body, nose gimbal
    that tilts 180 degrees, folding carbon-look arms, two-blade props, motors with exposed copper windings."""
    P = []
    body, dark, carbon = dmat('#62666b', 0.05, 0.45), dmat('#2b2d30', 0.1, 0.45), dmat('#1d1e20', 0.2, 0.4)
    LM = drone_lens_mats()
    P.append(('Body', body, dp.loft_panels([(-92, 14, 11, 46, 30, 3), (-85, 20, 16, 52, 26, 4), (-30, 23, 18, 56, 24, 4), (30, 22, 17, 56, 26, 4), (62, 18, 13, 52, 30, 4), (74, 12, 8, 46, 34, 3)])))
    for k in range(6):                              # grip ridges on the battery
        z = -80 + k * 8
        P.append(('Battery ridge', dark, dp.loft_panels([(z, 20.6, 16.6, 52.6, 25.4, 4), (z + 3, 20.6, 16.6, 52.6, 25.4, 4)])))
    # nose gimbal pod
    dp.slab_panel(P, dark, (0, 40, 78), (20, 18, 12), r=4)
    P.append(('Gimbal pod', dmat('#242528', 0.2, 0.4), dp.tube([(-11, 40, 90), (11, 40, 90)], [(11, 11, 2), (11, 11, 2)], 40)))
    dp.lens_front(P, LM, 0, 40, 100.5, 5.0, ring=1.4)
    for sx in (-1, 1):
        fx, fy, fz = sx * 104, 52, 70
        rx, ry, rz = sx * 98, 40, -92
        P.append(('Front arm', carbon, dp.hard(dp.tube([(sx * 18, 52, 40), (sx * 60, 52, 58), (fx - sx * 9, fy - 3, fz)], [(5, 3.4, 8), (4.4, 3, 8), (4, 3, 8)]))))
        P.append(('Rear arm', carbon, dp.hard(dp.tube([(sx * 18, 34, -50), (sx * 60, 36, -74), (rx - sx * 9, ry - 3, rz)], [(5, 3.4, 8), (4.4, 3, 8), (4, 3, 8)]))))
        for (mx, my, mz) in ((fx, fy, fz), (rx, ry, rz)):
            P.append(('Motor mount', carbon, dp.revolve([(11, -6), (11, -1), (10, 0)], (mx, my, mz), 32)))
            P.append(('Foot', carbon, dp.tube([(mx, my - 6, mz), (mx, my - 26 if mz < 0 else my - 30, mz)], [(3, 3, 2.4), (2.4, 2.4, 2.4)], 16)))
            dp.motor(P, dmat('#1f2023', 0.6, 0.35), carbon, mx, my, mz, 9, 9, mat_coil=dmat('#c4702e', 1.0, 0.35), fins=8)
            dp.propeller(P, dmat('#2b2d30', 0.0, 0.45), None, mx, my + 10.5, mz, 75, 2, ang0=0.6 if sx > 0 else -0.6, chord=(10, 5), twist=(20, 8), hub_r=5)
    return P


def shift(m, dx, dy, dz):
    m.p = [[q[0] + dx * MM, q[1] + dy * MM, q[2] + dz * MM] for q in m.p]
    return m


DRONES = {
    'dji-air-2s': dict(name='DJI Air 2S', build=drone_air2s, dims='180 × 97 × 77 mm（折疊）／ 183 × 253 × 77 mm（展開）'),
    'dji-air-3s': dict(name='DJI Air 3S', build=drone_air3, dims='214.19 × 100.63 × 89.17 mm（折疊）／ 266.11 × 325.47 × 106.00 mm（展開）'),
    'dji-avata-2': dict(name='DJI Avata 2', build=drone_avata2, dims='185 × 212 × 64 mm'),
    'dji-neo': dict(name='DJI Neo', build=drone_neo, dims='130 × 157 × 48.5 mm'),
    'parrot-anafi': dict(name='Parrot Anafi', build=drone_anafi, dims='175 × 240 × 65 mm（展開）'),
}


# ================================================================ AirPods Pro 2, AirTag
def airpods():
    parts, white, gloss = [], mat('#f4f4f2', 0.0, 0.22, cc=0.6), mat('#f7f7f5', 0.0, 0.12, cc=1.0)
    W, H, D = 60.6, 45.2, 21.7                    # lying on its back like on a desk: x width, z height, y thickness
    split = 0.28                                  # the lid line, as a fraction of the height above centre
    v_s = math.asin(split ** (1 / 0.45))
    parts.append(('Case', white, superq(W / 2, H / 2, D / 2, 0.45, 0.35, (0, H / 2, 0), v1=v_s - 0.01)))
    parts.append(('Lid', gloss, superq(W / 2, H / 2, D / 2, 0.45, 0.35, (0, H / 2, 0), v0=v_s + 0.012)))
    parts.append(('Lid seam', mat('#a9aaa8', 0.0, 0.5), superq(W / 2 - 0.25, H / 2 - 0.25, D / 2 - 0.25, 0.45, 0.35, (0, H / 2, 0), v0=v_s - 0.03, v1=v_s + 0.03, nv=4)))
    parts.append(('Status light', mat('#3fd17a', 0.0, 0.3), disc(0.7, D / 2 + 0.02, 1, (0, H * 0.36))))
    parts.append(('USB-C port', PORT, rbox(8.6 * MM, 1.0 * MM, 3.0 * MM, 0.4 * MM, [0, 0.3 * MM, 0])))
    for k in (-1, 1):
        parts.append(('Speaker hole', PORT, cyl(0.5 * MM, 0.5 * MM, 'y', [k * 9 * MM, 0.5 * MM, 0], seg=12)))
    parts.append(('Lanyard loop', mat('#c8cacb', 1.0, 0.2), lathe([(-1.6, 2.2), (1.6, 2.2), (1.6, 2.2), (1.6, 1.4), (1.6, 1.4), (-1.6, 1.4), (-1.6, 1.4), (-1.6, 2.2)],
                                                                  (1, 0, 0), [(W / 2 - 0.6) * MM, H * 0.45 * MM, 0], 24)))
    for sx in (-1, 1):                            # the two earbuds in front of the case
        bx = sx * 18
        parts.append(('Earbud head', gloss, superq(9.5, 10.5, 8.5, 0.8, 0.9, (bx, 10.5, 32))))
        parts.append(('Ear tip', mat('#f0f0ee', 0.0, 0.6), superq(7.5, 6.5, 7.5, 0.9, 0.9, (bx + sx * 7, 12, 32))))
        parts.append(('Earbud stem', gloss, rbox(6.5 * MM, 5.5 * MM, 30 * MM, 2.6 * MM, [bx * MM, 3.0 * MM, 48 * MM])))
        parts.append(('Stem mesh', mat('#2b2c2e', 0.3, 0.6), rbox(2.6 * MM, 0.4 * MM, 4.0 * MM, 0.3 * MM, [bx * MM, 5.8 * MM, 60 * MM])))
    return parts


def airtag():
    parts = []
    R = 31.9 / 2
    parts.append(('Front', mat('#f6f6f4', 0.0, 0.15, cc=1.0), lathe([(5.2, R), (6.0, 15.6), (7.0, 14.2), (7.6, 11.0), (7.9, 6.0), (8.0, 0)],
                                                                 (0, 1, 0), [0, 0, 0], 72)))
    parts.append(('Back', mat('#d4d6d8', 1.0, 0.12), lathe([(0, 0), (0.6, R - 8.0), (1.6, R - 4.0), (3.0, R - 1.6), (4.4, R - 0.2), (5.2, R)],
                                                           (0, 1, 0), [0, 0, 0], 72)))
    return parts


OTHERS = {
    'airpods-pro-2': dict(name='AirPods Pro 2', build=airpods, dims='充電盒 45.2 × 60.6 × 21.7 mm'),
    'airtag-2': dict(name='AirTag 2', build=airtag, dims='Ø 31.9 × 8.0 mm'),
}


def from_sketchfab(key):
    """True when models/devices/<key>.glb was made by tools/prep_sketchfab.py: a real model, not to be overwritten."""
    f = os.path.join(OUT, f'{key}.glb')
    if not os.path.exists(f):
        return False
    head = open(f, 'rb').read(4096)
    with open(f, 'rb') as fh:
        fh.seek(12)
        ln = int.from_bytes(fh.read(4), 'little')
        fh.read(4)
        return b'prep_sketchfab' in fh.read(ln)


PHOTO_BUILT = {'dji-neo'}                       # tools/build_neo.py

if __name__ == '__main__':
    os.makedirs(OUT, exist_ok=True)
    only = set(sys.argv[1:])                      # optional: build only these ids
    index = {}
    for key, spec in PHONES.items():
        if not from_sketchfab(key) and (not only or key in only):
            spec['key'] = key
            write_glb(os.path.join(OUT, f'{key}.glb'), spec['name'], phone(spec), IMAGES)
        index[key] = dict(name=spec['name'], kind='phone', dims=f"{spec['H']} × {spec['W']} × {spec['D']} mm")
    for group, kind in ((DRONES, 'drone'), (OTHERS, 'accessory')):
        for key, spec in group.items():
            if key in PHOTO_BUILT:                # built from the lab's photos by its own script
                pass
            elif not from_sketchfab(key) and (not only or key in only):
                write_glb(os.path.join(OUT, f'{key}.glb'), spec['name'], spec['build'](), {})
            index[key] = dict(name=spec['name'], kind=kind, dims=spec['dims'])
    json.dump(index, open(os.path.join(OUT, 'index.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(len(index), 'devices ->', OUT)
