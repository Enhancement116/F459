"""Builds the 3D models of the lab's hardware as glTF binaries (.glb), in metres, Y up.

    python tools/build_models.py        ->  models/usrp-b210.glb, models/yagi-printed.glb

Every part is its own named node, so the files open in Blender (File > Import > glTF 2.0) for further editing.
Needs numpy and Pillow. The textures (traces, pads, silkscreen, chip markings, copper, fibreglass) are painted
here too and packed into the files with their normal and roughness maps.

    USRP B210  · built by tools/build_b210.py from the lab's own photos of its board (tools/b210_photo/);
                 b210() below is the earlier version from NI's drawing and a traced photo, kept for reference.
    Yagi-Uda   · the lab's printed antenna, with the geometry the System page draws (antenna-3d.js): bare FR4,
                 copper on both faces, an end-launch SMA on the feed edge.
"""
import io
import json, json, math, os, struct
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

MM = 1e-3
RNG = np.random.default_rng(459)
FONT_DIR = os.path.join(os.environ.get('WINDIR', 'C:/Windows'), 'Fonts')


def font(size, bold=False, mono=False):
    name = ('consolab.ttf' if bold else 'consola.ttf') if mono else ('arialbd.ttf' if bold else 'arial.ttf')
    try:
        return ImageFont.truetype(os.path.join(FONT_DIR, name), size)
    except OSError:
        return ImageFont.load_default(size)


# ================================================================ meshes
class Mesh:
    def __init__(self):
        self.p, self.n, self.i, self.uv = [], [], [], []

    def add(self, pos, nor, idx, uv=None):
        base = len(self.p)
        self.p += [list(map(float, v)) for v in pos]
        self.n += [list(map(float, v)) for v in nor]
        self.uv += [list(map(float, t)) for t in uv] if uv is not None else [[0.0, 0.0]] * len(pos)
        self.i += [base + k for k in idx]
        return self

    def merge(self, other):
        return self.add(other.p, other.n, other.i, other.uv)

    def planar_uv(self, x0, z0, x1, z1, rect=(0, 0, 1, 1), side=None, only_up=False):
        """Top-down projection of x/z onto the texture rectangle; faces not looking up get `side` if given."""
        u0, v0, u1, v1 = rect
        for k, (p, n) in enumerate(zip(self.p, self.n)):
            if only_up and n[1] < 0.5:
                if side is not None:
                    self.uv[k] = list(side)
                continue
            self.uv[k] = [u0 + (p[0] - x0) / (x1 - x0) * (u1 - u0), v0 + (p[2] - z0) / (z1 - z0) * (v1 - v0)]
        return self


def _quad_idx(q, n):
    cr = np.cross(np.subtract(q[1], q[0]), np.subtract(q[2], q[0]))
    return [0, 1, 2, 0, 2, 3] if np.dot(cr, n) >= 0 else [0, 2, 1, 0, 3, 2]


def fix_winding(m):
    """Flip every triangle if the first non-degenerate one winds against its normals."""
    for k in range(0, len(m.i), 3):
        a, b, c = (np.array(m.p[m.i[k + j]]) for j in range(3))
        cr = np.cross(b - a, c - a)
        if np.linalg.norm(cr) > 1e-14:
            if np.dot(cr, np.array(m.n[m.i[k]]) + m.n[m.i[k + 1]] + m.n[m.i[k + 2]]) < 0:
                m.i = [m.i[t + o] for t in range(0, len(m.i), 3) for o in (0, 2, 1)]
            break
    return m


def rbox(sx, sy, sz, r=0.0, at=(0, 0, 0), n=None):
    """A box with rounded edges and corners (radius r), smooth normals on the rounds. Small rounds get fewer steps."""
    h = np.array([sx, sy, sz], float) / 2
    r = min(r, h.min() * 0.98)
    if n is None:
        n = 1 if r < 0.12 * MM else 2 if r < 0.4 * MM else 3
    inner = h - r
    c = np.array(at, float)
    m = Mesh()

    def grid(hi):
        if r <= 0:
            return [-hi, hi]
        g = [hi + r * math.tan(math.radians(45 * k / n)) for k in range(1, n + 1)]
        mid = [-hi, hi] if hi > 1e-9 else [0.0]
        return [-x for x in g[::-1]] + mid + g

    for a in range(3):
        u, v = [(1, 2), (2, 0), (0, 1)][a]
        for s in (-1, 1):
            gu, gv = grid(inner[u]), grid(inner[v])
            pts, nor = [], []
            for x in gu:
                for y in gv:
                    p = np.zeros(3); p[a] = s * h[a]; p[u] = x; p[v] = y
                    if r > 0:
                        q = np.clip(p, -inner, inner); d = p - q; d /= np.linalg.norm(d)
                        pts.append(c + q + d * r); nor.append(d)
                    else:
                        nn = np.zeros(3); nn[a] = s
                        pts.append(c + p); nor.append(nn)
            idx, W = [], len(gv)
            nrm = np.zeros(3); nrm[a] = s
            for i in range(len(gu) - 1):
                for j in range(W - 1):
                    q = [i * W + j, (i + 1) * W + j, (i + 1) * W + j + 1, i * W + j + 1]
                    idx += [q[k] for k in _quad_idx([pts[t] for t in q], nrm)]
            m.add(pts, nor, idx)
    return m


def lathe(profile, axis, origin, seg=40, rot=0.0):
    """Revolve a profile of (t along the axis, radius) points. Repeat a point to make a hard edge."""
    a = np.array(axis, float); a /= np.linalg.norm(a)
    t0 = np.array([1, 0, 0]) if abs(a[0]) < 0.9 else np.array([0, 1, 0])
    e1 = np.cross(a, t0); e1 /= np.linalg.norm(e1); e2 = np.cross(a, e1)
    o = np.array(origin, float)
    P = [np.array(p, float) for p in profile]
    m = Mesh(); pts, nor, idx = [], [], []
    for k in range(len(P)):
        if k + 1 < len(P) and np.allclose(P[k + 1], P[k]):
            d = P[k] - P[k - 1]
        elif k > 0 and np.allclose(P[k - 1], P[k]):
            d = P[min(k + 1, len(P) - 1)] - P[k]
        else:
            d = P[min(k + 1, len(P) - 1)] - P[max(k - 1, 0)]
        nt, nr = -d[1], d[0]
        ln = math.hypot(nt, nr) or 1; nt, nr = nt / ln, nr / ln
        t, r = P[k]
        for j in range(seg + 1):
            ang = 2 * math.pi * j / seg + rot
            radial = math.cos(ang) * e1 + math.sin(ang) * e2
            pts.append(o + a * t + radial * r); nor.append(radial * nr + a * nt)
    W = seg + 1
    for k in range(len(P) - 1):
        for j in range(seg):
            q = k * W + j
            idx += [q, q + 1, q + W + 1, q, q + W + 1, q + W]
    return fix_winding(m.add(pts, nor, idx))


def cyl(r, h, axis, at, seg=32):
    a = {'x': (1, 0, 0), 'y': (0, 1, 0), 'z': (0, 0, 1)}[axis] if isinstance(axis, str) else axis
    o = np.array(at, float) - np.array(a, float) * h / 2
    return lathe([(0, 0), (0, r), (0, r), (h, r), (h, r), (h, 0)], a, o, seg)


def ellipsoid(rx, ry, rz, at, seg=16):
    m = Mesh(); pts, nor, idx = [], [], []
    c = np.array(at, float)
    for i in range(seg + 1):
        th = math.pi * i / seg
        for j in range(seg * 2 + 1):
            ph = math.pi * j / seg
            d = np.array([math.sin(th) * math.cos(ph), math.cos(th), math.sin(th) * math.sin(ph)])
            pts.append(c + d * [rx, ry, rz]); nn = d / [rx, ry, rz]; nor.append(nn / np.linalg.norm(nn))
    W = seg * 2 + 1
    for i in range(seg):
        for j in range(seg * 2):
            q = i * W + j
            idx += [q, q + W, q + W + 1, q, q + W + 1, q + 1]
    return fix_winding(m.add(pts, nor, idx))


def hole_outline(h, n):
    """n points round a hole, counter-clockwise in (x, z): a circle (r) or a slot (half widths hx, hz, rounded ends)."""
    out = []
    for k in range(n):
        t = 2 * math.pi * k / n
        c, s_ = math.cos(t), math.sin(t)
        if 'r' in h:
            out.append((h['x'] + h['r'] * c, h['z'] + h['r'] * s_))
            continue
        hx, hz = h['hx'], h['hz']
        lo, hi = 0.0, max(hx, hz) * 1.5          # bisect along the ray for the stadium boundary
        for _ in range(40):
            mid = (lo + hi) / 2
            px, pz = mid * c, mid * s_
            if hz >= hx:
                d = math.hypot(px, pz - max(-(hz - hx), min(hz - hx, pz)))
            else:
                d = math.hypot(px - max(-(hx - hz), min(hx - hz, px)), pz)
            lo, hi = (mid, hi) if d < min(hx, hz) else (lo, mid)
        out.append((h['x'] + lo * c, h['z'] + lo * s_))
    return out


def holed_face(W, L, y, ny, holes, uvf, n_of):
    """A flat board face (normal 0, ny, 0) of W x L mm centred on the origin, with each hole cut out of its own cell.
    holes: dicts with x, z, cell half sizes cx, cz and r or hx / hz; uvf(x, z) -> uv. Coordinates in mm."""
    m = Mesh()
    xs = sorted({-W / 2, W / 2} | {h['x'] + s * h['cx'] for h in holes for s in (-1, 1)})
    zs = sorted({-L / 2, L / 2} | {h['z'] + s * h['cz'] for h in holes for s in (-1, 1)})
    inside = lambda x, z: any(abs(x - h['x']) < h['cx'] and abs(z - h['z']) < h['cz'] for h in holes)

    def quad(pts):
        base = len(m.p)
        for x, z in pts:
            m.p.append([x * MM, y * MM, z * MM]); m.n.append([0, ny, 0]); m.uv.append(list(uvf(x, z)))
        m.i += [base, base + 1, base + 2, base, base + 2, base + 3]
    for j in range(len(zs) - 1):                  # the board outside the hole cells, merged into runs per row
        z0, z1 = zs[j], zs[j + 1]
        i = 0
        while i < len(xs) - 1:
            if inside((xs[i] + xs[i + 1]) / 2, (z0 + z1) / 2):
                i += 1
                continue
            k = i
            while k + 1 < len(xs) - 1 and not inside((xs[k + 1] + xs[k + 2]) / 2, (z0 + z1) / 2):
                k += 1
            quad([(xs[i], z0), (xs[k + 1], z0), (xs[k + 1], z1), (xs[i], z1)])
            i = k + 1
    for h in holes:                               # each cell: its rectangle joined to the hole outline by a ring of quads
        n = n_of(h)
        angs = sorted({2 * math.pi * k / n for k in range(n)} |
                      {math.atan2(sz * h['cz'], sx * h['cx']) % (2 * math.pi) for sx in (-1, 1) for sz in (-1, 1)})
        inner = hole_outline(h, 720)
        for a0, a1 in zip(angs, angs[1:] + [angs[0] + 2 * math.pi]):
            pts = []
            for a in (a0, a1):
                c, s_ = math.cos(a), math.sin(a)
                t = min(h['cx'] / max(abs(c), 1e-9), h['cz'] / max(abs(s_), 1e-9))
                ix, iz = inner[int(round((a % (2 * math.pi)) / (2 * math.pi) * 720)) % 720]
                pts.append(((h['x'] + t * c, h['z'] + t * s_), (ix, iz)))
            quad([pts[0][0], pts[1][0], pts[1][1], pts[0][1]])
    return fix_winding(m)


def hole_wall(h, y0, y1, n):
    """The inside wall of a hole from y0 to y1 (mm), facing the hole's axis."""
    m = Mesh()
    pts = hole_outline(h, n)
    for k in range(n):
        (xa, za), (xb, zb) = pts[k], pts[(k + 1) % n]
        base = len(m.p)
        for x, z, yy in ((xa, za, y0), (xb, zb, y0), (xb, zb, y1), (xa, za, y1)):
            d = np.array([h['x'] - x, 0, h['z'] - z]); d /= max(np.linalg.norm(d), 1e-9)
            m.p.append([x * MM, yy * MM, z * MM]); m.n.append(list(d))
        m.i += [base, base + 1, base + 2, base, base + 2, base + 3]
    return fix_winding(m)


def sma_front(origin, d, parts, tag):
    """The outside of an SMA jack along unit direction d from `origin`: hex, 1/4-36 thread, PTFE and socket."""
    mm = MM
    prof = [(0, 0), (0, 3.6 * mm), (0, 3.6 * mm), (0.6 * mm, 3.6 * mm), (0.6 * mm, 3.6 * mm), (0.6 * mm, 3.1 * mm), (0.6 * mm, 3.1 * mm)]
    t, pitch = 0.6 * mm, 0.706 * mm
    while t < 7.4 * mm:                          # thread crests and roots
        prof += [(t + pitch * 0.35, 3.17 * mm), (t + pitch * 0.65, 3.17 * mm), (t + pitch, 2.93 * mm)]
        t += pitch
    end = t
    E = end + 0.25 * mm                           # the mating face: an annulus, then the bore wall back to the PTFE
    prof += [(E, 2.98 * mm), (E, 2.98 * mm), (E, 2.08 * mm), (E, 2.08 * mm), (E - 0.25 * mm, 2.08 * mm)]
    parts.append((f'{tag} thread', 'gold', lathe(prof, d, origin, 48)))
    o = np.array(origin, float); dd = np.array(d, float)
    parts.append((f'{tag} hex', 'gold', lathe([(0, 0), (0, 4.5 * mm), (0, 4.5 * mm), (1.6 * mm, 4.5 * mm), (1.6 * mm, 4.5 * mm), (1.6 * mm, 0)],
                                                 d, o - dd * 1.6 * mm, 6, rot=math.pi / 6)))
    # white PTFE dielectric a little behind the face, the female centre contact further in, its pin hole dark at the bottom
    parts.append((f'{tag} PTFE', 'ptfe', lathe([(0, 2.08 * mm), (0, 2.08 * mm), (0, 0.62 * mm), (0, 0.62 * mm), (-1.5 * mm, 0.62 * mm), (-1.5 * mm, 0)],
                                                d, o + dd * (E - 0.25 * mm), 40)))
    parts.append((f'{tag} socket', 'gold', lathe([(0, 0.6 * mm), (0, 0.6 * mm), (0, 0.3 * mm), (0, 0.3 * mm), (-0.9 * mm, 0.3 * mm)],
                                                  d, o + dd * (E - 0.35 * mm), 24)))
    parts.append((f'{tag} socket bore', 'dark', lathe([(-0.9 * mm, 0.3 * mm), (-0.9 * mm, 0)], d, o + dd * (E - 0.35 * mm), 16)))


# ================================================================ texture painting helpers
def to_bytes(img, q=90):
    b = io.BytesIO()
    img.save(b, 'JPEG', quality=q)
    return b.getvalue(), 'image/jpeg'


def normal_from_height(h, strength):
    a = np.asarray(h, np.float32) / 255.0
    gx = (np.roll(a, -1, 1) - np.roll(a, 1, 1)) * strength
    gy = (np.roll(a, -1, 0) - np.roll(a, 1, 0)) * strength
    n = np.dstack([-gx, gy, np.ones_like(a)])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    return Image.fromarray(((n * 0.5 + 0.5) * 255).astype(np.uint8), 'RGB')


def noise(w, h, sigma, blur):
    a = RNG.normal(0, sigma, (h // 4 + 1, w // 4 + 1)).astype(np.float32)
    img = Image.fromarray(np.clip(a * 40 + 128, 0, 255).astype(np.uint8), 'L').resize((w, h), Image.BICUBIC)
    if blur:
        img = img.filter(ImageFilter.GaussianBlur(blur))
    return (np.asarray(img, np.float32) - 128) / 40


class Canvas:
    """Paints the base colour, roughness, metalness and height of a board face at `s` pixels per mm.
    px(x, z) gives the pixel of a board point: image x follows x from x0; image y follows +z from z0, which reads
    the right way round from above (Y up, Z towards the viewer), or -z when the face is seen from below."""

    def __init__(self, w_mm, h_mm, s, colour, rough, x0=0.0, z0=0.0, from_below=False):
        self.s, self.x0, self.z0, self.below, self.hmm = s, x0, z0, from_below, h_mm
        self.W, self.H = int(round(w_mm * s)), int(round(h_mm * s))
        self.base = Image.new('RGB', (self.W, self.H), colour)
        self.rough = Image.new('L', (self.W, self.H), rough)
        self.metal = Image.new('L', (self.W, self.H), 0)
        self.height = Image.new('L', (self.W, self.H), 0)
        self.ao_s = Image.new('L', (self.W, self.H), 0)
        self.ao_b = Image.new('L', (self.W, self.H), 0)
        self.redraw()

    def redraw(self):
        self.d = [ImageDraw.Draw(i) for i in (self.base, self.rough, self.metal, self.height)]

    def px(self, x, z):
        y = (self.z0 + self.hmm - z) if self.below else (z - self.z0)
        return ((x - self.x0) * self.s, y * self.s)

    def _apply(self, fn, vals):
        for d, v in zip(self.d, vals):
            if v is not None:
                fn(d, v)

    def rect(self, x0, z0, x1, z1, col, rough=None, metal=None, height=None, outline=False, width=1.0):
        a, b = self.px(x0, z1), self.px(x1, z0)
        box = [min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])]
        if outline:
            self._apply(lambda d, v: d.rectangle(box, outline=v, width=max(1, int(width * self.s))), (col, rough, metal, height))
        else:
            self._apply(lambda d, v: d.rectangle(box, fill=v), (col, rough, metal, height))

    def circle(self, x, z, r, col, rough=None, metal=None, height=None):
        cx, cy = self.px(x, z); R = r * self.s
        self._apply(lambda d, v: d.ellipse([cx - R, cy - R, cx + R, cy + R], fill=v), (col, rough, metal, height))

    def line(self, pts, w, col, rough=None, metal=None, height=None):
        P = [self.px(x, z) for x, z in pts]
        self._apply(lambda d, v: d.line(P, fill=v, width=max(1, int(w * self.s)), joint='curve'), (col, rough, metal, height))

    def text(self, x, z, txt, size_mm, col, rough=None, height=None, angle=0, bold=True, mono=False, fit_w=None):
        f = font(max(6, int(size_mm * self.s)), bold, mono)
        bb = f.getbbox(txt)
        mask = Image.new('L', (bb[2] - bb[0] + 8, bb[3] - bb[1] + 8), 0)
        ImageDraw.Draw(mask).text((4 - bb[0], 4 - bb[1]), txt, font=f, fill=255)
        if fit_w:                                 # squeeze or stretch the line to the width it has on the board
            mask = mask.resize((max(4, int(fit_w * self.s) + 8), mask.height), Image.LANCZOS)
        if angle:
            mask = mask.rotate(angle, expand=True, resample=Image.BICUBIC)
        cx, cy = self.px(x, z)
        pos = (int(cx - mask.width / 2), int(cy - mask.height / 2))
        for img, v in zip((self.base, self.rough, self.height), (col, rough, height)):
            if v is not None:
                img.paste(Image.new(img.mode, mask.size, v), pos, mask)

    def paint_mask(self, mask, col, rough=None, metal=None, height=None):
        for img, v in zip((self.base, self.rough, self.metal, self.height), (col, rough, metal, height)):
            if v is not None:
                img.paste(Image.new(img.mode, mask.size, tuple(v) if isinstance(v, (list, tuple)) else v), (0, 0), mask)

    def shadow(self, x0, z0, x1, z1, h):
        """Where a part of height h (mm) stands: the board around it darkens, wider for taller parts."""
        a, b = self.px(x0, z0), self.px(x1, z1)
        box = [min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])]
        layer = self.ao_b if h >= 1.5 else self.ao_s
        ImageDraw.Draw(layer).rectangle(box, fill=int(min(255, 150 + h * 14)))

    def finish(self, grain=6.0, nstrength=3.0, blur_h=0.6):
        b = np.asarray(self.base, np.float32)
        a_s = np.asarray(self.ao_s.filter(ImageFilter.GaussianBlur(0.45 * self.s)), np.float32) / 255
        a_b = np.asarray(self.ao_b.filter(ImageFilter.GaussianBlur(2.2 * self.s)), np.float32) / 255
        b = b * np.clip(1 - 0.55 * a_s - 0.6 * a_b, 0.25, 1)[..., None]
        b = b * (1 + noise(self.W, self.H, 1, 2)[..., None] * grain / 64)
        base = Image.fromarray(np.clip(b, 0, 255).astype(np.uint8), 'RGB')
        mr = Image.merge('RGB', (Image.new('L', (self.W, self.H), 255), self.rough, self.metal))
        nrm = normal_from_height(self.height.filter(ImageFilter.GaussianBlur(max(0.5, blur_h * self.s / 4))), nstrength)
        return base, mr, nrm


# ================================================================ materials
# c: base colour (sRGB), m/r: metallic/roughness factors; tex/mr/nrm: texture keys;
# cc/ccr: clearcoat; tr: transmission, th: thickness (m), att: attenuation colour
MATS = {
    'gold':      dict(c='#cfa04a', m=1.0, r=0.2),
    'tinplate':  dict(c='#c3c6c5', m=1.0, r=0.32),
    'tin':       dict(c='#b9bcbd', m=0.85, r=0.5),
    'nickel':    dict(c='#cfd3d8', m=1.0, r=0.26),
    'steel':     dict(c='#a9aeb4', m=1.0, r=0.3),
    'ptfe':      dict(c='#f1efe8', m=0.0, r=0.45),
    'plastic':   dict(c='#141516', m=0.0, r=0.55),
    'nylon':     dict(c='#e9e4d6', m=0.0, r=0.5),
    'blue':      dict(c='#1d5fd6', m=0.0, r=0.35),
    'usbblue':   dict(c='#1f6fe0', m=0.0, r=0.45),
    'usbshell_in': dict(c='#1c1e22', m=0.2, r=0.75),
    'usbhousing': dict(c='#1a4fc0', m=0.0, r=0.5),
    'white':     dict(c='#f2f2ee', m=0.0, r=0.4),
    'dark':      dict(c='#050506', m=0.0, r=0.9),
    'mlcc':      dict(c='#9c8d78', m=0.0, r=0.65),
    'mlcc2':     dict(c='#7c6c5a', m=0.0, r=0.55),
    'resistor':  dict(c='#1b1b1c', m=0.0, r=0.45),
    'substrate': dict(c='#3a3526', m=0.0, r=0.5),
    'ledg':      dict(c='#bff5d4', m=0.0, r=0.15),
    'ledr':      dict(c='#ffb8ae', m=0.0, r=0.15),
    'solder':    dict(c='#dfe3e6', m=1.0, r=0.18),
    'mold':      dict(c='#ffffff', m=0.0, r=0.5, tex='chips'),
    'tantalum':  dict(c='#eab23a', m=0.0, r=0.5),
    'tantalum_band': dict(c='#b8801c', m=0.0, r=0.5),
    'ind_grey':  dict(c='#9a9a95', m=0.15, r=0.7),
    'ind_dark':  dict(c='#4a4c4c', m=0.1, r=0.6),
    'inductor':  dict(c='#ffffff', m=0.0, r=0.75, tex='chips'),
    'label':     dict(c='#ffffff', m=0.0, r=0.75, tex='chips'),
    'pcbtop':    dict(c='#ffffff', m=1.0, r=1.0, tex='b210_base', mr='b210_mr', nrm='b210_nrm', cc=0.3, ccr=0.3),
    'pcbbot':    dict(c='#ffffff', m=1.0, r=1.0, tex='b210b_base', mr='b210b_mr', nrm='b210b_nrm', cc=0.3, ccr=0.3),
    'pcbedge':   dict(c='#3d5034', m=0.0, r=0.8),
    'fr4top':    dict(c='#ffffff', m=0.0, r=1.0, tex='fr4t_base', mr='fr4t_mr', nrm='fr4_nrm', tr=0.18, th=1.6e-3, att='#9a9a40'),
    'fr4':       dict(c='#ffffff', m=0.0, r=1.0, tex='fr4_base', mr='fr4_mr', nrm='fr4_nrm', tr=0.18, th=1.6e-3, att='#9a9a40'),
    'fr4edge':   dict(c='#cdbf86', m=0.0, r=0.8),
    'copper':    dict(c='#ffffff', m=1.0, r=1.0, tex='cu_base', mr='cu_mr', nrm='cu_nrm'),
}


def rgb(h):
    h = h.lstrip('#')
    return [((int(h[i:i + 2], 16) / 255) ** 2.2) for i in (0, 2, 4)]  # sRGB -> linear


# ================================================================ writer
def write_glb(path, root_name, parts, images):
    used = []
    for _, k, _ in parts:
        if k not in used:
            used.append(k)
    mi = {k: i for i, k in enumerate(used)}
    gl = {'asset': {'version': '2.0', 'generator': 'F459 tools/build_models.py'},
          'scene': 0, 'scenes': [{'nodes': [0]}],
          'nodes': [{'name': root_name, 'children': list(range(1, len(parts) + 1))}],
          'meshes': [], 'accessors': [], 'bufferViews': [], 'buffers': [], 'materials': []}
    ext = set()
    blob = bytearray()

    def view(data, target=None):
        while len(blob) % 4:
            blob.append(0)
        v = {'buffer': 0, 'byteOffset': len(blob), 'byteLength': len(data)}
        if target:
            v['target'] = target
        gl['bufferViews'].append(v)
        blob.extend(data)
        return len(gl['bufferViews']) - 1

    tex_index = {}

    def tex(key):
        if key not in tex_index:
            data, mime = images[key]
            gl.setdefault('images', []).append({'name': key, 'bufferView': view(data), 'mimeType': mime})
            gl.setdefault('samplers', [{'magFilter': 9729, 'minFilter': 9987, 'wrapS': 33071, 'wrapT': 33071}])
            gl.setdefault('textures', []).append({'source': len(gl['images']) - 1, 'sampler': 0})
            tex_index[key] = len(gl['textures']) - 1
        return {'index': tex_index[key]}

    for k in used:
        d = MATS[k]
        pbr = {'baseColorFactor': rgb(d['c']) + [d.get('a', 1)], 'metallicFactor': d['m'], 'roughnessFactor': d['r']}
        mt = {'name': k, 'pbrMetallicRoughness': pbr}
        if d.get('a', 1) < 1:
            mt['alphaMode'] = 'BLEND'
        if d.get('ds'):
            mt['doubleSided'] = True
        if 'tex' in d:
            pbr['baseColorTexture'] = tex(d['tex'])
        if 'mr' in d:
            pbr['metallicRoughnessTexture'] = tex(d['mr'])
        if 'nrm' in d:
            mt['normalTexture'] = tex(d['nrm'])
        exts = {}
        if 'cc' in d:
            exts['KHR_materials_clearcoat'] = {'clearcoatFactor': d['cc'], 'clearcoatRoughnessFactor': d['ccr']}
        if 'spec' in d:                           # weaker dielectric reflection (a satin coating)
            exts['KHR_materials_specular'] = {'specularFactor': d['spec']}
        if 'tr' in d:
            exts['KHR_materials_transmission'] = {'transmissionFactor': d['tr']}
            exts['KHR_materials_volume'] = {'thicknessFactor': d['th'], 'attenuationColor': rgb(d['att']), 'attenuationDistance': 0.004}
        if exts:
            mt['extensions'] = exts
            ext |= set(exts)
        gl['materials'].append(mt)

    for name, mat, mesh in parts:
        P = np.array(mesh.p, np.float32); N = np.array(mesh.n, np.float32)
        N /= np.maximum(np.linalg.norm(N, axis=1), 1e-9)[:, None]
        I = np.array(mesh.i, np.uint32)
        acc = len(gl['accessors'])
        attrs = {'POSITION': acc, 'NORMAL': acc + 1}
        gl['accessors'] += [
            {'bufferView': view(P.tobytes(), 34962), 'componentType': 5126, 'count': len(P), 'type': 'VEC3',
             'min': P.min(0).tolist(), 'max': P.max(0).tolist()},
            {'bufferView': view(N.tobytes(), 34962), 'componentType': 5126, 'count': len(N), 'type': 'VEC3'}]
        if 'tex' in MATS[mat]:
            T = np.array(mesh.uv, np.float32)
            attrs['TEXCOORD_0'] = len(gl['accessors'])
            gl['accessors'].append({'bufferView': view(T.tobytes(), 34962), 'componentType': 5126, 'count': len(T), 'type': 'VEC2'})
        ia = len(gl['accessors'])
        gl['accessors'].append({'bufferView': view(I.tobytes(), 34963), 'componentType': 5125, 'count': len(I), 'type': 'SCALAR'})
        gl['meshes'].append({'name': name, 'primitives': [{'attributes': attrs, 'indices': ia, 'material': mi[mat]}]})
        gl['nodes'].append({'name': name, 'mesh': len(gl['meshes']) - 1})
    if ext:
        gl['extensionsUsed'] = sorted(ext)
    while len(blob) % 4:
        blob.append(0)
    gl['buffers'] = [{'byteLength': len(blob)}]
    js = json.dumps(gl, separators=(',', ':')).encode()
    js += b' ' * (-len(js) % 4)
    out = struct.pack('<III', 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(blob))
    out += struct.pack('<II', len(js), 0x4E4F534A) + js + struct.pack('<II', len(blob), 0x004E4942) + bytes(blob)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, 'wb').write(out)
    print(f'{os.path.normpath(path)}: {len(parts)} parts, {len(out) / 1024:.0f} KB')


# ================================================================ chip markings (one atlas, 4 x 4 tiles)
ATLAS_TILES = 4


def tile(i, inset=0.06):
    x, y = i % ATLAS_TILES, i // ATLAS_TILES
    s = 1 / ATLAS_TILES
    return (x * s + inset * s, y * s + inset * s, (x + 1) * s - inset * s, (y + 1) * s - inset * s)


def tile_side(i=0):
    return ((i % ATLAS_TILES + 0.06) / ATLAS_TILES, (i // ATLAS_TILES + 0.06) / ATLAS_TILES)   # a plain corner of tile i


def paint_atlas():
    T = 256
    img = Image.new('RGB', (T * ATLAS_TILES, T * ATLAS_TILES), (46, 49, 52))
    a = np.asarray(img, np.float32) * (1 + noise(img.width, img.height, 1, 1)[..., None] * 0.05)
    img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(img)
    mark = (150, 153, 154)

    def chip(i, lines, dot=True, size=30):
        x0, y0 = (i % ATLAS_TILES) * T, (i // ATLAS_TILES) * T
        if dot:
            d.ellipse([x0 + 34, y0 + 34, x0 + 52, y0 + 52], fill=(30, 32, 34))
        y = y0 + T * 0.5 - len(lines) * size * 0.62
        for k, t in enumerate(lines):
            f = font(int(size * (1.15 if k == 0 else 1)), bold=(k == 0), mono=True)
            d.text((x0 + (T - f.getlength(t)) / 2, y), t, font=f, fill=mark)
            y += size * 1.3

    def label(i, rows):
        x0, y0 = (i % ATLAS_TILES) * T, (i // ATLAS_TILES) * T
        d.rectangle([x0, y0, x0 + T, y0 + T], fill=(238, 238, 232))
        x, rng = x0 + 18, np.random.default_rng(i)
        while x < x0 + T - 22:                    # barcode
            w = int(rng.integers(2, 7))
            d.rectangle([x, y0 + 26, x + w - 1, y0 + 120], fill=(20, 20, 20)); x += w + int(rng.integers(2, 6))
        f = font(26, mono=True)
        for k, t in enumerate(rows):
            d.text((x0 + 18, y0 + 136 + k * 34), t, font=f, fill=(30, 30, 30))

    t1 = Image.new('RGB', (T, T), (46, 49, 52))               # Spartan-6 face: the logo runs up the right side
    d1 = ImageDraw.Draw(t1)
    f1, f2 = font(40, bold=True), font(17, mono=True)
    d1.text((26, 196), 'SPARTAN', font=f1, fill=(176, 180, 182)); d1.text((196, 196), '-6', font=f1, fill=(176, 180, 182))
    for k, t_ in enumerate(['XC6SLX150', 'FGG484AGQ', 'D4562871A', '2C']):
        d1.text((26, 150 - k * 26), t_, font=f2, fill=mark)
    d1.ellipse([28, 24, 44, 40], fill=(30, 32, 34))
    img.paste(t1.rotate(90), ((1 % ATLAS_TILES) * T, (1 // ATLAS_TILES) * T))
    chip(2, ['AD9361', 'BBCZ', '#1845  3172'], size=30)
    chip(3, ['CYUSB3014', 'BZXC', '1846'], size=28)
    chip(4, ['N25Q128', 'A13ESE'], size=30)
    chip(5, ['ADF4001', 'BRUZ'], size=30)
    chip(6, ['LTC3', '6TG'], size=40)
    chip(7, ['TPS7A', '47X'], size=40)
    chip(8, ['HMC', '849A'], size=40, dot=False)
    t9 = Image.new('RGB', (T * 2, T), (240, 240, 236))   # serial sticker, drawn wide and squeezed to the tile
    d9, rng9, x9 = ImageDraw.Draw(t9), np.random.default_rng(9), 30
    while x9 < 2 * T - 34:
        w9 = int(rng9.integers(2, 8)); d9.rectangle([x9, 22, x9 + w9 - 1, 140], fill=(18, 18, 18)); x9 += w9 + int(rng9.integers(2, 7))
    f9 = font(84)
    d9.text(((2 * T - f9.getlength('23000633')) / 2, 150), '23000633', font=f9, fill=(28, 28, 28))
    img.paste(t9.resize((T, T), Image.LANCZOS), ((9 % ATLAS_TILES) * T, (9 // ATLAS_TILES) * T))
    label(10, ['MAC 00:80:2F', 'ASSY 156333'])
    x0, y0 = (11 % 4) * T, (11 // 4) * T          # inductor top: grey ferrite with a code
    d.rectangle([x0, y0, x0 + T, y0 + T], fill=(76, 78, 78))
    d.text((x0 + 50, y0 + 70), '3R3', font=font(90, bold=True, mono=True), fill=(150, 152, 150))
    x0, y0 = (12 % 4) * T, (12 // 4) * T          # the lighter grey inductors
    d.rectangle([x0, y0, x0 + T, y0 + T], fill=(150, 150, 146))
    d.text((x0 + 50, y0 + 70), '4R7', font=font(90, bold=True, mono=True), fill=(64, 64, 62))
    for i in range(ATLAS_TILES * ATLAS_TILES):     # every marking reads with the RF edge at the top, as on the board
        box = ((i % ATLAS_TILES) * T, (i // ATLAS_TILES) * T, (i % ATLAS_TILES + 1) * T, (i // ATLAS_TILES + 1) * T)
        img.paste(img.crop(box).rotate(180), box[:2])
    return img


# ================================================================ USRP B210
def b210():
    # mm; x across, z along (front, the RF edge, at +z), y up. Outline, connectors, frames, holes and the big
    # packages follow the NI dimensional drawing of the B210 board (100 x 154.7 x 1.6 mm).
    W, L, T = 100.0, 154.7, 1.6
    top = T
    parts, passives, used, tall = [], [], [], []
    REAR, FRONT = -L / 2, L / 2

    # -------- layout
    front_sma = [('TX/RX', 'A', -33.3), ('RX2', 'A', -13.0), ('RX2', 'B', 12.5), ('TX/RX', 'B', 32.7)]
    rear_sma = [('PPS', -20.9), ('10MHz', 15.8), ('GPS ANT', 35.8)]
    USB_X, DC_X = -1.7, -39.4
    holes = [(-46.85, -62.95), (46.85, -62.95), (-46.85, 57.35), (46.85, 57.35)]
    slots = [(x, 64.05) for x in (43.9, 36.8, 23.7, 16.5, -1.8, -8.9, -22.1, -29.3)] + \
            [(x, -63.95) for x in (31.7, 24.6, -24.9, -32.1)]                  # 2 x 3 mm plated slots
    pegs = [(44.2, 22.85), (-44.1, 22.85), (45.9, 66.15), (-45.8, 66.15), (13.9, 7.55), (-20.4, 7.55),
            (14.0, -50.75), (-20.4, -50.75), (16.7, -14.05), (-41.4, -15.05)]  # small holes for shield-can pegs
    FW = 1.4
    frames = [((16.1, -19.35, 46.7, 10.35), [(18.0, 19.9), (25.7, 27.5)], []),
              ((-21.1, -57.45, 14.7, 10.35), [(-6.4, 0.3)], []),
              ((-46.6, 21.95, 46.7, 76.35), [], [(27.1, 38.4), (6.8, 18.2), (-18.6, -7.3), (-39.1, -29.8)])]

    def cut(a, b, gaps):
        out, s = [], a
        for g0, g1 in sorted(gaps):
            if g0 > s:
                out.append((s, g0))
            s = max(s, g1)
        if s < b:
            out.append((s, b))
        return out

    fence_segs = []                               # copper strips of the shield frames (no cans fitted)
    for (x0, z0, x1, z1), g_rear, g_front in frames:
        fence_segs += [(a, z0 - FW / 2, b, z0 + FW / 2) for a, b in cut(x0, x1, g_rear)]
        fence_segs += [(a, z1 - FW / 2, b, z1 + FW / 2) for a, b in cut(x0, x1, g_front)]
        fence_segs += [(x0 - FW / 2, z0 - FW / 2, x0 + FW / 2, z1 + FW / 2), (x1 - FW / 2, z0 - FW / 2, x1 + FW / 2, z1 + FW / 2)]

    # chips, inductors, tantalums, small parts and the copper / gold / silkscreen artwork are traced from a
    # straight-down photo of the board (tools/trace_b210.py writes tools/b210_trace/)
    TR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'b210_trace')
    trace = json.load(open(os.path.join(TR, 'trace.json')))
    ics, extras = [], []
    others = iter([5, 6, 7, 8, 4, 5, 6, 7, 8] * 8)
    for k, f in enumerate(trace['parts']):
        x, z, sx, sz = f['x'], f['z'], f['sx'], f['sz']
        if f['kind'] != 'ic':
            extras.append(f)
            continue
        square = max(sx, sz) <= 1.25 * min(sx, sz)
        if square and min(sx, sz) > 8 and z > 20:
            ics.append(('RF transceiver', x, z, 10.0, 10.0, 1.3, 2, 'bga'))
        elif square and min(sx, sz) > 8:
            ics.append(('FX3 USB controller', x, z, 10.0, 10.0, 1.2, 3, 'bga'))
        elif max(sx, sz) >= 3.5 and not square:
            a = sx > sz                            # SOIC: the leads add to the outline the photo shows
            ics.append((f'IC {k}', x, z, sx - (1.6 if a else 0), sz - (0 if a else 1.6), 1.4, 4, 'soic' if a else 'soicz'))
        else:
            ics.append((f'IC {k}', x, z, sx, sz, f['h'], next(others), 'qfn'))
    FPGA = (-4.75, -10.3)
    PITCH = 2.65
    GPSDO = [(-31.3, 33.25, 8), (-54.5, 31.9, 7)]            # z, centre x, pins: round-pin sockets for the GPSDO
    JTAG = (-28.9, -9.0)                                     # 2 x 7, 2 mm pitch, shrouded, along z
    BUTTONS = [(27.75, -59.15, 'side'), (-15.6, -64.2, 'round')]
    STICKER = (-1.9, 13.2, 18.6, 8.6)
    BCONN = (-40.4, 0.05, 7.0, 25.4)                         # the connector on the underside: x, z, sx, sz
    open_th = [(x, z) for x in (-26.75, -29.35) for z in np.linspace(12.73, 2.33, 5)] + \
              [(-33.0, 12.1), (-33.0, 9.6)] + [(-40.9, z) for z in np.linspace(9.2, -1.0, 5)] + \
              [(-26.5, -33.0), (-29.4, -33.0), (-25.25, -49.8), (-28.4, -49.8), (-38.75, -49.8), (-41.5, -49.8),
               (-25.6, 29.2), (-25.6, 26.1), (9.75, 5.5), (9.75, 3.6), (9.75, 1.7)]   # empty through-hole footprints

    def keep(x0, z0, x1, z1, pad=0.8):
        used.append((min(x0, x1) - pad, min(z0, z1) - pad, max(x0, x1) + pad, max(z0, z1) + pad))

    for nm, x in rear_sma:
        keep(x - 3.5, REAR, x + 3.5, REAR + 6.5)
    for _, _, x in front_sma:
        keep(x - 3.5, FRONT - 6.5, x + 3.5, FRONT)
    for x, z in holes:
        keep(x - 3.4, z - 3.4, x + 3.4, z + 3.4, 0)
    for x, z in slots:
        keep(x - 1.6, z - 2.1, x + 1.6, z + 2.1, 0)
    for x, z in pegs:
        keep(x - 1.2, z - 1.2, x + 1.2, z + 1.2, 0)
    keep(-W / 2, REAR, -W / 2 + 2.6, FRONT, 0); keep(W / 2 - 2.6, REAR, W / 2, FRONT, 0)   # edge rails
    keep(USB_X - 6.5, REAR, USB_X + 6.5, REAR + 15.5)
    keep(DC_X - 5.0, REAR, DC_X + 5.0, REAR + 12.2)
    keep(FPGA[0] - 11.5, FPGA[1] - 11.5, FPGA[0] + 11.5, FPGA[1] + 11.5, 1.5)
    for r in fence_segs:
        keep(*r, pad=0.5)
    for nm, x, z, sx, sz, h, t, k in ics:
        keep(x - sx / 2, z - sz / 2, x + sx / 2, z + sz / 2, 1.0)
    for z, cx, n in GPSDO:
        keep(cx - n * 1.27 - 0.5, z - 1.8, cx + n * 1.27 + 0.5, z + 1.8)
    keep(-12, 14.3, 12, 18.2)                                # silkscreen title
    for _, _, x in front_sma:
        keep(x - 4, FRONT - 10.6, x + 4, FRONT - 6.6)        # port names
        keep(x - 1.8, 54.0, x + 1.8, 56.0); keep(x - 5.0, 51.4, x - 3.0, 52.6)   # balun, filter

    passives = [tuple(p_) for p_ in trace['passives']]
    wraw = json.load(open(os.path.join(TR, 'words_raw.json')))
    wset = json.load(open(os.path.join(TR, 'words.json')))
    boxes = []                                    # parts the tracer put on top of a designator: the text was the bright spot
    for w in wraw:
        if str(w['id']) in wset:
            hw, hz = ((w['across'], w['along']) if w['vertical'] else (w['along'], w['across']))
            boxes.append((w['x'] - hw / 2 - 0.3, w['z'] - hz / 2 - 0.3, w['x'] + hw / 2 + 0.3, w['z'] + hz / 2 + 0.3))
    passives = [q for q in passives if not any(b[0] < q[0] < b[2] and b[1] < q[1] < b[3] for b in boxes)]


    # -------- the top texture (16 px per mm)
    cv = Canvas(W, L, 16, (12, 72, 48), 105, -W / 2, REAR)
    mask_lt = (24, 90, 62)
    gold = dict(col=(232, 212, 112), rough=105, metal=255, height=70)   # gold (ENIG) finish on pads, frames and edges
    silk = dict(col=(236, 238, 234), rough=190, height=120)
    hole = dict(col=(6, 6, 6), rough=255, metal=0, height=0)
    def trace_mask(name):
        return Image.open(os.path.join(TR, name)).convert('L').resize((cv.W, cv.H), Image.BILINEAR).filter(ImageFilter.GaussianBlur(1.2))
    cv.paint_mask(trace_mask('copper.png'), (17, 79, 53), height=12)          # copper under the mask
    vias = [(RNG.uniform(-46, 46), RNG.uniform(-75, 75)) for k in range(140)]
    for x0, z0, x1, z1 in fence_segs:             # stitching beside every frame strip
        if x1 - x0 > z1 - z0:
            vias += [(x, z0 - 0.9) for x in np.arange(x0 + 0.8, x1, 1.8)]
        else:
            vias += [(x0 - 0.9, z) for z in np.arange(z0 + 0.8, z1, 1.8)]
    for x, z in vias:
        cv.circle(x, z, 0.3, (28, 88, 62), height=150)
        cv.circle(x, z, 0.12, (8, 52, 34), height=60)
    cv.paint_mask(trace_mask('gold.png'), gold['col'], rough=gold['rough'], metal=255, height=70)
    cv.rect(-W / 2, REAR, W / 2, FRONT, outline=True, width=0.7, **gold)      # plated edge
    cv.rect(-W / 2, REAR, -W / 2 + 1.9, FRONT, **gold)                       # the rails the case slides on
    cv.rect(W / 2 - 1.9, REAR, W / 2, FRONT, **gold)
    for r in fence_segs:
        cv.rect(*r, **gold)
    for x, z in holes:
        cv.circle(x, z, 3.0, **gold)
        cv.circle(x, z, 1.6, **hole)
    for x, z in slots:
        cv.rect(x - 1.3, z - 1.8, x + 1.3, z + 1.8, **gold)
        cv.rect(x - 1.0, z - 1.5, x + 1.0, z + 1.5, **hole)
    for x, z in pegs:
        cv.circle(x, z, 0.75, **hole)
    for _, _, x in front_sma:                     # straddle-mount pads: two legs and the centre pin
        for dx in (-2.4, 2.4):
            cv.rect(x + dx - 0.7, FRONT - 5.8, x + dx + 0.7, FRONT, **gold)
        cv.rect(x - 0.45, FRONT - 3.2, x + 0.45, FRONT, **gold)
    for _, x in rear_sma:
        for dx in (-2.4, 2.4):
            cv.rect(x + dx - 0.7, REAR, x + dx + 0.7, REAR + 5.8, **gold)
        cv.rect(x - 0.45, REAR, x + 0.45, REAR + 3.2, **gold)
    for x, z, kind in BUTTONS:
        for sx_ in (-1, 1):
            for sz_ in (-1, 1):
                cv.rect(x + sx_ * 2.4 - 0.5, z + sz_ * 2.2 - 0.6, x + sx_ * 2.4 + 0.5, z + sz_ * 2.2 + 0.6, **gold)
    for nm, x, z, sx, sz, h, t, k in ics:         # pads peeking out from under the packages
        if k in ('qfn', 'soic', 'soicz'):
            for f in np.linspace(-0.4, 0.4, max(3, int(sx / 0.5) - 2)):
                for sgn in (-1, 1):
                    if k != 'soicz':
                        cv.rect(x + sgn * (sx / 2 + 0.1), z + f * sz - 0.14, x + sgn * (sx / 2 + (1.0 if k == 'soic' else -0.3)), z + f * sz + 0.14, **gold)
                    if k != 'soic':
                        cv.rect(x + f * sx - 0.14, z + sgn * (sz / 2 + 0.1), x + f * sx + 0.14, z + sgn * (sz / 2 + (1.0 if k == 'soicz' else -0.3)), **gold)
    fillet = dict(col=(170, 172, 168), rough=120, metal=200, height=80)
    for x, z, sx, sz, kind, az in passives:
        for sgn in (-1, 1):
            if az:
                cv.rect(x - sx / 2, z + sgn * sz / 2 - 0.12, x + sx / 2, z + sgn * sz / 2 + 0.12, **fillet)
            else:
                cv.rect(x + sgn * sx / 2 - 0.12, z - sz / 2, x + sgn * sx / 2 + 0.12, z + sz / 2, **fillet)
    for x, z in open_th:                          # empty footprints: plated rings round open holes
        cv.circle(x, z, 0.85, **gold)
        cv.circle(x, z, 0.45, **hole)
    for x, z, r_ in trace['holes']:
        cv.circle(x, z, max(0.35, r_), **hole)
    cv.circle(-40.75, 15.6, 1.4, **gold); cv.circle(-40.75, 15.6, 0.95, **hole)
    labels = [('RF B:TX/RX', 33.5, 69.7, 0), ('RF B:RX2', 10.5, 69.7, 0), ('RF A:RX2', -13.1, 69.7, 0), ('RF A:TX/RX', -35.4, 69.7, 0),
              ('GPS ANT', 41.25, -66.6, 90), ('10MHz', 24.4, -73.4, 90), ('PPS', -13.1, -72.1, 90)]
    silk_m = trace_mask('silk.png')
    dm = ImageDraw.Draw(silk_m)
    for t_, x, z, ang in labels:                  # the photo's port names, set again in a clean face
        w_, h_ = (len(t_) * 1.0 + 1.0, 2.4) if ang == 0 else (2.4, len(t_) * 1.0 + 1.0)
        a_, b_ = cv.px(x - w_ / 2, z + h_ / 2), cv.px(x + w_ / 2, z - h_ / 2)
        dm.rectangle([min(a_[0], b_[0]), min(a_[1], b_[1]), max(a_[0], b_[0]), max(a_[1], b_[1])], fill=0)
    # designators read off the photo (tools/b210_trace/words.json), set as crisp type where the blurred trace was
    raw = {str(w['id']): w for w in json.load(open(os.path.join(TR, 'words_raw.json')))}
    wj = json.load(open(os.path.join(TR, 'words.json')))
    words = [(raw[k], v) for k, v in wj.items() if k in raw]
    for w in [raw[str(i)] for i in wj.get('_erase', []) if str(i) in raw] + [w for w, _ in words]:
        hw, hz = ((w['across'], w['along']) if w['vertical'] else (w['along'], w['across']))
        a_, b_ = cv.px(w['x'] - hw / 2 - 0.2, w['z'] + hz / 2 + 0.2), cv.px(w['x'] + hw / 2 + 0.2, w['z'] - hz / 2 - 0.2)
        dm.rectangle([min(a_[0], b_[0]), min(a_[1], b_[1]), max(a_[0], b_[0]), max(a_[1], b_[1])], fill=0)
    cv.paint_mask(silk_m, silk['col'], rough=silk['rough'], height=silk['height'])
    for t_, x, z, ang in labels:
        cv.text(x, z, t_, 1.45, angle=ang + 180, bold=False, **silk)
    for w, v in words:
        ang = {'h': 180, 'up': 270, 'down': 90}[v['dir']]
        cv.text(w['x'], w['z'], v['text'], 1.1, angle=ang, bold=True, **silk)   # one height for every designator, as printed


    # -------- geometry (metres)
    m = lambda *v: [c * MM for c in v]

    def comp(name, mat, sx, sy, sz, x, z, r=0.15, y0=None, tile_i=None, shade=True):
        y0 = top if y0 is None else y0
        mesh = rbox(sx * MM, sy * MM, sz * MM, r * MM, m(x, y0 + sy / 2, z))
        if tile_i is not None:
            mesh.planar_uv((x - sx / 2) * MM, (z - sz / 2) * MM, (x + sx / 2) * MM, (z + sz / 2) * MM,
                           tile(tile_i), side=tile_side(tile_i if tile_i in (11, 12) else 0), only_up=True)
        parts.append((name, mat, mesh))
        if shade and y0 >= top - 0.01:
            tall.append((x - sx / 2, z - sz / 2, x + sx / 2, z + sz / 2, y0 - top + sy))

    # every hole goes right through: (hole, plated?)
    cut = [(dict(x=x, z=z, r=1.6), True) for x, z in holes]
    cut += [(dict(x=x, z=z, hx=1.0, hz=1.5), True) for x, z in slots]
    cut += [(dict(x=x, z=z, r=0.75), False) for x, z in pegs]
    cut += [(dict(x=x, z=z, r=0.45), True) for x, z in open_th]
    cut += [(dict(x=-40.75, z=15.6, r=0.95), True)]
    cut += [(dict(x=x, z=z, r=max(0.35, r_)), True) for x, z, r_ in trace['holes']]
    cells = []
    for h, plated in cut:                         # a square cell round each, dropped if it would touch another
        h['cx'], h['cz'] = h.get('hx', h.get('r')) + 0.35, h.get('hz', h.get('r')) + 0.35
        if abs(h['x']) + h['cx'] > W / 2 - 0.05 or abs(h['z']) + h['cz'] > L / 2 - 0.05:
            continue
        if any(abs(h['x'] - o['x']) < h['cx'] + o['cx'] and abs(h['z'] - o['z']) < h['cz'] + o['cz'] for o, _ in cells):
            continue
        cells.append((h, plated))
    hs = [h for h, _ in cells]
    n_of = lambda h: 40 if h.get('r', 0) >= 1.2 else (28 if 'hx' in h else 20)
    parts.append(('PCB top', 'pcbtop', holed_face(W, L, top, 1, hs, lambda x, z: ((x + W / 2) / W, (z - REAR) / L), n_of)))
    parts.append(('PCB bottom', 'pcbbot', holed_face(W, L, 0, -1, hs, lambda x, z: ((x + W / 2) / W, (FRONT - z) / L), n_of)))
    edge = Mesh()                                 # the board's four cut edges: bare fibreglass
    for (xa, za), (xb, zb), nn in (((-W / 2, FRONT), (W / 2, FRONT), (0, 0, 1)), ((W / 2, REAR), (-W / 2, REAR), (0, 0, -1)),
                                    ((W / 2, FRONT), (W / 2, REAR), (1, 0, 0)), ((-W / 2, REAR), (-W / 2, FRONT), (-1, 0, 0))):
        q = [m(xa, 0, za), m(xb, 0, zb), m(xb, T, zb), m(xa, T, za)]
        edge.merge(Mesh().add(q, [nn] * 4, _quad_idx(q, nn)))
    parts.append(('PCB edge', 'pcbedge', edge))
    barrels, bare = Mesh(), Mesh()
    for h, plated in cells:                       # plated barrels in gold; peg holes show the fibreglass
        (barrels if plated else bare).merge(hole_wall(h, -0.03 if plated else 0.0, T + (0.03 if plated else 0.0), n_of(h)))
    parts.append(('Plated hole barrels', 'gold', barrels))
    parts.append(('Unplated hole walls', 'pcbedge', bare))

    AX = top + 0.35                               # straddle-mount SMA: the axis just above the top copper

    def board_sma(tag, x, edge, d):
        parts.append((f'{tag} flange', 'gold', rbox(6.35 * MM, 6.35 * MM, 1.6 * MM, 0.3 * MM, m(x, AX, edge + d * 0.8))))
        for dx in (-2.4, 2.4):                    # legs over both faces of the board
            parts.append((f'{tag} leg', 'gold', rbox(1.0 * MM, 0.75 * MM, 5.4 * MM, 0.12 * MM, m(x + dx, top + 0.38, edge - d * 2.7))))
            parts.append((f'{tag} leg', 'gold', rbox(1.0 * MM, 0.75 * MM, 5.4 * MM, 0.12 * MM, m(x + dx, -0.38, edge - d * 2.7))))
            for y_ in (top + 0.05, -0.05):
                parts.append((f'{tag} solder', 'solder', ellipsoid(0.75 * MM, 0.22 * MM, 2.8 * MM, m(x + dx, y_, edge - d * 2.9), 10)))
        parts.append((f'{tag} pin', 'gold', rbox(0.5 * MM, 0.25 * MM, 3.0 * MM, 0.05 * MM, m(x, top + 0.12, edge - d * 1.5))))
        parts.append((f'{tag} pin solder', 'solder', ellipsoid(0.5 * MM, 0.2 * MM, 1.5 * MM, m(x, top + 0.05, edge - d * 1.5), 8)))
        sma_front(m(x, AX, edge + d * 3.2), (0, 0, d), parts, tag)
        tall.append((x - 3.2, edge - d * 5.8, x + 3.2, edge, 4.2) if d > 0 else (x - 3.2, edge, x + 3.2, edge + 5.8, 4.2))

    for name, ch, x in front_sma:
        board_sma(f'{name} {ch}', x, FRONT, 1)
    for name, x in rear_sma:
        board_sma(name, x, REAR, -1)

    # USB 3.0 Type-B receptacle, mating face towards the rear edge (-z): stamped steel shell in the stepped USB 3.0 B
    # outline, opening of the same shape, blue USB 2.0 tongue with contacts top and bottom, USB 3.0 tongue above it
    ux, uz0, depth = USB_X, REAR - 2.9, 17.7
    outer = [(-5.65, 0), (5.65, 0), (5.65, 8.6), (4.2, 10.0), (4.2, 12.5), (-4.2, 12.5), (-4.2, 10.0), (-5.65, 8.6)]
    inner = [(-4.22, 1.4), (4.22, 1.4), (4.22, 8.0), (3.1, 9.2), (3.1, 11.6), (-3.1, 11.6), (-3.1, 9.2), (-4.22, 8.0)]
    P3 = lambda x, y, z: [(ux + x) * MM, (top + y) * MM, z * MM]

    def poly_walls(pts, z0, z1, inward):
        w = Mesh()
        n = len(pts)
        for k in range(n):
            (xa, ya), (xb, yb) = pts[k], pts[(k + 1) % n]
            ex, ey = xb - xa, yb - ya
            nx, ny = (ey, -ex) if not inward else (-ey, ex)        # CCW outline: (ey, -ex) points outwards
            ln = math.hypot(nx, ny) or 1
            nn = (nx / ln, ny / ln, 0)
            q = [P3(xa, ya, z0), P3(xb, yb, z0), P3(xb, yb, z1), P3(xa, ya, z1)]
            w.merge(Mesh().add(q, [nn] * 4, _quad_idx(q, nn)))
        return w
    mid = [(-5.3, 0.35), (5.3, 0.35), (5.3, 8.45), (3.85, 9.85), (3.85, 12.15), (-3.85, 12.15), (-3.85, 9.85), (-5.3, 8.45)]

    def ring(a_, b_, z):                          # the face between two outlines with matching corners
        f = Mesh()
        for k in range(len(a_)):
            k2 = (k + 1) % len(a_)
            q = [P3(*a_[k], z), P3(*a_[k2], z), P3(*b_[k2], z), P3(*b_[k], z)]
            f.merge(Mesh().add(q, [(0, 0, -1)] * 4, _quad_idx(q, (0, 0, -1))))
        return f
    parts.append(('USB shell edge', 'nickel', ring(outer, mid, uz0)))           # the steel shell's thin front edge
    parts.append(('USB housing face', 'usbhousing', ring(mid, inner, uz0 + 0.25)))   # blue SuperSpeed housing, set back
    parts.append(('USB housing lip', 'usbhousing', poly_walls(mid, uz0, uz0 + 0.25, True)))
    parts.append(('USB shell', 'nickel', poly_walls(outer, uz0, uz0 + depth, False)))
    cap = Mesh()                                  # the closed back of the shell, in two convex pieces
    for piece in ([(-5.65, 0), (5.65, 0), (5.65, 8.6), (4.2, 10.0), (-4.2, 10.0), (-5.65, 8.6)],
                  [(-4.2, 10.0), (4.2, 10.0), (4.2, 12.5), (-4.2, 12.5)]):
        pts = [P3(x, y, uz0 + depth) for x, y in piece]
        for k in range(1, len(pts) - 1):
            q = [pts[0], pts[k], pts[k + 1], pts[k + 1]]
            cap.merge(Mesh().add(q, [(0, 0, 1)] * 4, _quad_idx(q, (0, 0, 1))))
    parts.append(('USB shell back', 'nickel', cap))
    parts.append(('USB opening walls', 'usbshell_in', poly_walls(inner, uz0 + 0.25, uz0 + depth - 2.0, True)))
    back = Mesh()                                 # the housing floor at the back of the opening
    bp = [P3(x, y, uz0 + depth - 2.0) for x, y in inner]
    for k in range(1, len(inner) - 1):
        q = [bp[0], bp[k], bp[k + 1], bp[k + 1]]
        back.merge(Mesh().add(q, [(0, 0, -1)] * 4, _quad_idx(q, (0, 0, -1))))
    parts.append(('USB housing', 'dark', back))
    tl = depth - 3.2                              # tongues stand out from the housing floor, recessed from the face
    tz = uz0 + 1.2 + tl / 2
    parts.append(('USB 2.0 tongue', 'usbblue', rbox(5.6 * MM, 3.0 * MM, tl * MM, 0.3 * MM, P3(0, 4.9, tz))))
    parts.append(('USB 3.0 tongue', 'usbblue', rbox(4.6 * MM, 1.0 * MM, tl * MM, 0.2 * MM, P3(0, 10.25, tz))))
    for x in (-1.25, 1.25):                       # USB 2.0 contacts: two on top of the tongue, two underneath
        for y in (6.42, 3.38):
            parts.append(('USB contact', 'gold', rbox(1.0 * MM, 0.08 * MM, (tl - 2.0) * MM, 0.02 * MM, P3(x, y, tz + 0.6))))
    for k in range(5):                            # SuperSpeed contacts under the upper tongue
        parts.append(('USB SS contact', 'gold', rbox(0.5 * MM, 0.08 * MM, (tl - 2.5) * MM, 0.02 * MM, P3(-1.8 + k * 0.9, 9.72, tz + 0.8))))
    for x, y, sx, sy in ((-2.2, 12.55, 1.4, 0.12), (2.2, 12.55, 1.4, 0.12)):   # spring tabs pressed out of the shell
        parts.append(('USB spring tab', 'nickel', rbox(sx * MM, sy * MM, 3.2 * MM, 0.05 * MM, P3(x, y, uz0 + 4.0))))
    for sgn in (-1, 1):
        parts.append(('USB spring tab', 'nickel', rbox(0.12 * MM, 1.6 * MM, 3.2 * MM, 0.05 * MM, P3(sgn * 5.71, 4.4, uz0 + 4.0))))
        parts.append(('USB tab', 'nickel', rbox(1.4 * MM, 2.2 * MM, 0.4 * MM, 0, m(ux + sgn * 5.9, top + 0.6, uz0 + 9))))
    parts.append(('USB shell seam', 'usbshell_in', rbox(0.08 * MM, 0.06 * MM, depth * MM, 0, P3(0, 12.53, uz0 + depth / 2))))
    tall.append((ux - 5.7, REAR, ux + 5.7, uz0 + depth, 12.5))
    # DC barrel jack: a 6.3 mm bore lined with a metal sleeve, the 2 mm centre pin standing in it
    jf = REAR + 4.3 - 7.4                         # the jack's front face; the first 4 mm are a shell round the bore
    parts.append(('DC jack body', 'plastic', rbox(9.0 * MM, 11.2 * MM, 10.8 * MM, 0.5 * MM, m(DC_X, top + 5.6, jf + 9.4))))
    for nm, sx, sy, cx, cy in (('top', 9.0, 0.5, 0, 10.95), ('bottom', 9.0, 0.5, 0, 0.25), ('left', 0.5, 11.2, -4.25, 5.6), ('right', 0.5, 11.2, 4.25, 5.6)):
        parts.append((f'DC jack {nm}', 'plastic', rbox(sx * MM, sy * MM, 4.05 * MM, 0.1 * MM, m(DC_X + cx, top + cy, jf + 2.0))))
    jface = holed_face(9.0, 11.2, 0, 1, [dict(x=0.0, z=0.8, r=3.15, cx=4.49, cz=4.0)], lambda x_, z_: (0.5, 0.5), lambda h: 40)
    jface.p = [[DC_X * MM + q[0], (top + 5.6) * MM + q[2], jf * MM - q[1]] for q in jface.p]
    jface.n = [[q[0], q[2], -q[1]] for q in jface.n]
    jface.uv = []
    parts.append(('DC jack face', 'plastic', jface))
    parts.append(('DC jack bore', 'dark', lathe([(0, 3.15 * MM), (-4.0 * MM, 3.15 * MM), (-4.0 * MM, 3.15 * MM), (-4.0 * MM, 0)],
                                               (0, 0, -1), m(DC_X, top + 6.4, jf), 32)))
    parts.append(('DC jack rim', 'nickel', lathe([(0, 3.6 * MM), (0, 3.6 * MM), (0, 3.15 * MM)], (0, 0, -1), m(DC_X, top + 6.4, jf - 0.01), 32)))
    parts.append(('DC jack pin', 'nickel', lathe([(0, 1.0 * MM), (3.2 * MM, 1.0 * MM), (3.2 * MM, 1.0 * MM), (3.4 * MM, 0.75 * MM), (3.4 * MM, 0)],
                                                (0, 0, -1), m(DC_X, top + 6.4, jf + 4.0), 20)))
    tall.append((DC_X - 4.5, jf, DC_X + 4.5, jf + 14.8, 11.2))

    # the FPGA: package substrate, mould cap with its markings, balls at the edge
    comp('FPGA substrate', 'substrate', 23.0, 0.55, 23.0, *FPGA, r=0.2, y0=top + 0.25)
    comp('FPGA', 'mold', 19.0, 1.3, 19.0, *FPGA, r=0.6, y0=top + 0.8, tile_i=1)
    for k in range(48):
        a = k / 48 * 4
        side, f = int(a), a % 1
        px, pz = [(-11 + f * 22, -11), (11, -11 + f * 22), (11 - f * 22, 11), (-11, 11 - f * 22)][side]
        parts.append(('BGA ball', 'solder', ellipsoid(0.3 * MM, 0.14 * MM, 0.3 * MM, m(FPGA[0] + px, top + 0.13, FPGA[1] + pz), 6)))
    terms = Mesh()
    for nm, x, z, sx, sz, h, t, k in ics:
        if k == 'bga':
            comp(f'{nm} substrate', 'substrate', sx, 0.4, sz, x, z, r=0.15, shade=False)
            comp(nm, 'mold', sx - 1.2, h - 0.4, sz - 1.2, x, z, r=0.5, y0=top + 0.4, tile_i=t)
        else:
            comp(nm, 'mold', sx, h, sz, x, z, r=0.2, tile_i=t)
            if k == 'qfn':                        # QFN terminals: tinned pads showing round the foot of the package
                for side in range(4):
                    span = sx if side < 2 else sz
                    n_ = max(3, int((span - 0.8) / 0.6))
                    for f in np.linspace(-(n_ - 1) / 2, (n_ - 1) / 2, n_) * min(0.6, (span - 0.8) / max(n_ - 1, 1)):
                        if side < 2:
                            terms.merge(rbox(0.28 * MM, 0.16 * MM, 0.3 * MM, 0, m(x + f, top + 0.08, z + (1 if side else -1) * (sz / 2 - 0.12))))
                        else:
                            terms.merge(rbox(0.3 * MM, 0.16 * MM, 0.28 * MM, 0, m(x + (1 if side == 3 else -1) * (sx / 2 - 0.12), top + 0.08, z + f)))
        if k in ('soic', 'soicz'):               # gull-wing leads
            for f in np.linspace(-0.38, 0.38, 4):
                for sgn in (-1, 1):
                    if k == 'soic':
                        parts.append((f'{nm} lead', 'tin', rbox(1.2 * MM, 0.2 * MM, 0.4 * MM, 0.05 * MM, m(x + sgn * (sx / 2 + 0.4), top + 0.2, z + f * sx))))
                    else:
                        parts.append((f'{nm} lead', 'tin', rbox(0.4 * MM, 0.2 * MM, 1.2 * MM, 0.05 * MM, m(x + f * sx, top + 0.2, z + sgn * (sz / 2 + 0.4)))))
    parts.append(('QFN terminals', 'tin', terms))
    for f in extras:                              # traced inductors, tantalums and other blocks
        x, z, sx, sz = f['x'], f['z'], f['sx'], f['sz']
        if f['kind'] == 'inductor':
            dark = sum(f['col']) < 300            # shielded power inductor: printed value on top, metal terminals at two sides
            comp('Power inductor', 'inductor', sx, f['h'], sz, x, z, r=0.6, tile_i=11 if dark else 12)
            for sgn in (-1, 1):
                comp('Power inductor terminal', 'tin', sx * 0.7, 0.9, 0.35, x, z + sgn * (sz / 2 + 0.05), r=0.05, shade=False)
        elif f['kind'] == 'tantalum':
            along_x = sx >= sz
            comp('Tantalum capacitor', 'tantalum', sx * (0.84 if along_x else 1), f['h'], sz * (1 if along_x else 0.84), x, z, r=0.25)
            comp('Tantalum stripe', 'tantalum_band', sx * (0.12 if along_x else 1.01), f['h'] + 0.01, sz * (1.01 if along_x else 0.12),
                 x + (sx * 0.3 if along_x else 0), z + (0 if along_x else sz * 0.3), r=0.1, shade=False)
            for sgn in (-1, 1):
                comp('Tantalum lead', 'tin', sx * 0.1 if along_x else sx * 0.6, 0.12, sz * 0.6 if along_x else sz * 0.1,
                     x + (sgn * sx * 0.46 if along_x else 0), z + (0 if along_x else sgn * sz * 0.46), r=0.03, shade=False)
        else:
            c = f['col']
            mt = 'white' if min(c) > 150 else ('ind_grey' if max(c) - min(c) < 40 and min(c) > 90 else ('plastic' if max(c) < 90 else 'mlcc'))
            comp('Component', mt, sx * 0.9, f['h'], sz * 0.9, x, z, r=0.2)
    for z, cx, n in GPSDO:                        # round-pin sockets: black strip, a plated cup in every position
        sw, sd = n * PITCH, 2.5                   # moulded strip: solid base, side walls, a top with an opening per pin
        comp('GPSDO socket base', 'plastic', sw, 1.9, sd, cx, z, r=0.2)
        for wx, wz, ww, wd in ((cx, z - sd / 2 + 0.15, sw, 0.3), (cx, z + sd / 2 - 0.15, sw, 0.3),
                               (cx - sw / 2 + 0.15, z, 0.3, sd), (cx + sw / 2 - 0.15, z, 0.3, sd)):
            comp('GPSDO socket wall', 'plastic', ww, 1.1, wd, wx, wz, r=0.1, y0=top + 1.9, shade=False)
        tops = [dict(x=-(n - 1) * PITCH / 2 + k * PITCH, z=0.0, r=0.66, cx=PITCH / 2 - 0.001, cz=sd / 2 - 0.001) for k in range(n)]
        lid = holed_face(sw, sd, top + 3.0, 1, tops, lambda x_, z_: (0.5, 0.5), lambda h: 20)
        lid.p = [[q[0] + cx * MM, q[1], q[2] + z * MM] for q in lid.p]
        lid.uv = []
        parts.append(('GPSDO socket top', 'plastic', lid))
        tall.append((cx - sw / 2, z - sd / 2, cx + sw / 2, z + sd / 2, 3.0))
        for k in range(n):
            px_ = cx - (n - 1) * PITCH / 2 + k * PITCH
            cup = lathe([(0, 0.66 * MM), (0, 0.66 * MM), (-0.25 * MM, 0.42 * MM), (-0.25 * MM, 0.42 * MM), (-1.1 * MM, 0.3 * MM)],
                        (0, 1, 0), m(px_, top + 3.02, z), 20)
            cup.n = [[-a for a in nn] for nn in cup.n]     # the inside of the funnel faces the viewer
            cup.i = [cup.i[t + o] for t in range(0, len(cup.i), 3) for o in (0, 2, 1)]
            parts.append(('GPSDO socket cup', 'gold', cup))
            parts.append(('GPSDO socket collar', 'gold', lathe([(0, 0.88 * MM), (0, 0.88 * MM), (0.03 * MM, 0.88 * MM), (0.03 * MM, 0.88 * MM), (0.03 * MM, 0.62 * MM)],
                                                                (0, 1, 0), m(px_, top + 3.0, z), 24)))
            parts.append(('GPSDO socket contact', 'dark', cyl(0.3 * MM, 0.02 * MM, 'y', m(px_, top + 1.92, z), seg=16)))
    jx, jz = JTAG                                 # 2 x 7, 2 mm pitch shrouded header, long side along z
    for sx, sz, cx, cz in ((7.0, 0.8, 0, -8.5), (7.0, 0.8, 0, 8.5), (0.8, 17.0, -3.1, 0), (0.8, 17.0, 3.1, 0)):
        comp('JTAG shroud', 'plastic', sx, 6.4, sz, jx + cx, jz + cz, r=0.12)
    comp('JTAG polarising slot', 'pcbedge', 0.82, 4.0, 3.0, jx + 3.1, jz, r=0, y0=top + 2.6, shade=False)
    comp('JTAG floor', 'plastic', 7.0, 1.2, 17.0, jx, jz, r=0.1, shade=False)
    for i in range(7):
        for j in (-1, 1):
            comp('JTAG pin', 'gold', 0.5, 4.6, 0.5, jx + j * 1.0, jz - 6.0 + i * 2.0, r=0.06, y0=top + 1.2, shade=False)
    for k, (x, z, kind) in enumerate(BUTTONS):   # tact switches: steel frame, black plunger
        if kind == 'side':
            comp(f'Button {k + 1} body', 'nickel', 3.8, 1.6, 6.0, x, z, r=0.3)
            comp(f'Button {k + 1}', 'plastic', 2.4, 0.6, 3.4, x, z, r=0.9, y0=top + 1.6)
        else:
            comp(f'Button {k + 1} body', 'nickel', 5.0, 1.4, 5.0, x, z, r=0.3)
            parts.append((f'Button {k + 1}', 'plastic', cyl(1.75 * MM, 0.8 * MM, 'y', m(x, top + 1.8, z), seg=28)))
        for sx_ in (-1, 1):
            for sz_ in (-1, 1):
                comp(f'Button {k + 1} lead', 'nickel', 1.0, 0.25, 0.8, x + sx_ * 2.4, z + sz_ * 2.2, r=0.05, shade=False)
    sx_, sz_ = STICKER[2], STICKER[3]
    lab = rbox(sx_ * MM, 0.1 * MM, sz_ * MM, 0.4 * MM, m(STICKER[0], top + 0.05, STICKER[1]))
    lab.planar_uv((STICKER[0] - sx_ / 2) * MM, (STICKER[1] - sz_ / 2) * MM, (STICKER[0] + sx_ / 2) * MM, (STICKER[1] + sz_ / 2) * MM,
                  tile(9, inset=0.0), side=tile_side(9), only_up=True)
    parts.append(('Serial label', 'label', lab))

    bodies, caps = {'mlcc': Mesh(), 'mlcc2': Mesh(), 'resistor': Mesh(), 'white': Mesh()}, Mesh()      # passives: body plus tinned end caps
    for x, z, sx, sz, kind, az in passives:
        h = 0.55 if max(sx, sz) < 1.2 else 0.8
        bodies[kind].merge(rbox(sx * MM, h * MM, sz * MM, 0, m(x, top + h / 2, z)))
        for sgn in (-1, 1):
            if az:
                caps.merge(rbox(sx * 1.04 * MM, h * 1.04 * MM, sz * 0.22 * MM, 0, m(x, top + h / 2, z + sgn * sz * 0.39)))
            else:
                caps.merge(rbox(sx * 0.22 * MM, h * 1.04 * MM, sz * 1.04 * MM, 0, m(x + sgn * sx * 0.39, top + h / 2, z)))
    parts += [('Capacitors', 'mlcc', bodies['mlcc']), ('Capacitors (X7R)', 'mlcc2', bodies['mlcc2']), ('Resistors', 'resistor', bodies['resistor']),
              ('Ceramic parts', 'white', bodies['white']), ('Terminations', 'tin', caps)]

    # contact shadows on the top texture, then finish it
    for x, z, sx, sz, kind, az in passives:
        cv.shadow(x - sx / 2, z - sz / 2, x + sx / 2, z + sz / 2, 0.6)
    for r in tall:
        cv.shadow(*r)
    base, mr, nrm = cv.finish(grain=1.5, nstrength=2.2)
    images = {'b210_base': to_bytes(base, 88), 'b210_mr': to_bytes(mr, 92), 'b210_nrm': to_bytes(nrm, 92),
              'chips': to_bytes(paint_atlas(), 90)}

    # ================= the underside: almost bare, vias everywhere, one connector =================
    th = []                                       # pins that come through: (x, z, pin radius, joint radius)
    th += [(ux - 3.75 + k * 2.5, REAR + 12.5, 0.35, 0.7) for k in range(4)] + [(ux - 3.6 + k * 1.8, REAR + 9.5, 0.3, 0.6) for k in range(5)]
    th += [(ux + sgn * 5.9, REAR + 6.1, 0.7, 1.4) for sgn in (-1, 1)]
    th += [(DC_X, REAR + 1.5, 0.8, 1.6), (DC_X, REAR + 7.5, 0.8, 1.6), (DC_X - 4.0, REAR + 4.5, 0.8, 1.6)]
    for z, cx, n in GPSDO:
        th += [(cx - (n - 1) * PITCH / 2 + k * PITCH, z, 0.32, 0.75) for k in range(n)]
    th += [(jx + j * 1.0, jz - 6.0 + i * 2.0, 0.3, 0.6) for i in range(7) for j in (-1, 1)]

    bv = Canvas(W, L, 16, (12, 72, 48), 105, -W / 2, REAR, from_below=True)
    for (x0, z0, x1, z1), _, _ in frames:
        bv.rect(x0, z0, x1, z1, (16, 80, 54), height=25)
    for k in range(120):                          # routing
        x, z = RNG.uniform(-45, 45), RNG.uniform(-73, 73)
        dx, dz = (RNG.uniform(-30, 30), 0) if RNG.random() < 0.5 else (0, RNG.uniform(-30, 30))
        bv.line([(x, z), (x + dx, z + dz), (x + dx + RNG.uniform(-5, 5), z + dz + RNG.uniform(-5, 5))], float(RNG.choice([0.15, 0.2, 0.35])), mask_lt, height=90)

    def via(x, z, r=0.3):
        bv.circle(x, z, r, (28, 88, 62), height=150)
        bv.circle(x, z, r * 0.4, (8, 52, 34), height=60)

    clear = [(x - 3.4, z - 3.4, x + 3.4, z + 3.4) for x, z in holes] + \
            [(BCONN[0] - BCONN[2] / 2 - 1.5, BCONN[1] - BCONN[3] / 2 - 1.5, BCONN[0] + BCONN[2] / 2 + 1.5, BCONN[1] + BCONN[3] / 2 + 1.5),
             (-17, -34, 1, -26), (8, 28, 42, 44)]
    free = lambda x, z: not any(a <= x <= c and b <= z <= d for a, b, c, d in clear)
    for cx, cz, half, pitch in ((FPGA[0], FPGA[1], 11.0, 1.0), (0.1, 34.65, 4.8, 0.8), (-3.1, -46.95, 4.8, 0.8)):
        for gx in np.arange(cx - half, cx + half + 0.01, pitch):        # BGA breakouts in four blocks
            for gz in np.arange(cz - half, cz + half + 0.01, pitch):
                if abs(gx - cx) > pitch * 0.9 and abs(gz - cz) > pitch * 0.9 and RNG.random() < 0.8:
                    via(gx, gz, 0.2)
    for x0, z0, x1, z1 in fence_segs:             # stitching under every frame strip
        if x1 - x0 > z1 - z0:
            for x in np.arange(x0 + 0.8, x1, 1.6):
                via(x, (z0 + z1) / 2)
        else:
            for z in np.arange(z0 + 0.8, z1, 1.6):
                via((x0 + x1) / 2, z)
    for z in np.arange(REAR + 2.5, FRONT - 2.5, 2.0):     # rows along both long edges
        via(-W / 2 + 1.3, z, 0.22); via(W / 2 - 1.3, z, 0.22)
    n_ = 0
    while n_ < 1100:                              # the rest of the board: scattered fan-out vias, often in short runs
        x, z = RNG.uniform(-46, 46), RNG.uniform(-74, 74)
        run = int(RNG.integers(1, 6)) if RNG.random() < 0.3 else 1
        dx, dz = (1.0, 0) if RNG.random() < 0.5 else (0, 1.0)
        for i in range(run):
            if free(x + dx * i, z + dz * i):
                via(x + dx * i, z + dz * i, float(RNG.choice([0.2, 0.25, 0.3]))); n_ += 1
    bv.rect(-W / 2, REAR, W / 2, FRONT, outline=True, width=0.7, **gold)
    for x, z in holes:
        bv.circle(x, z, 3.0, **gold)
        bv.circle(x, z, 1.6, **hole)
    for x, z in slots:
        bv.rect(x - 1.3, z - 1.8, x + 1.3, z + 1.8, **gold)
        bv.rect(x - 1.0, z - 1.5, x + 1.0, z + 1.5, **hole)
    for x, z in pegs:
        bv.circle(x, z, 0.75, **hole)
    for x, z, pr, jr in th:                       # annular rings of the through-holes
        bv.circle(x, z, jr + 0.25, **gold)
    for _, _, x in front_sma:                     # the lower SMA legs
        for dx in (-2.4, 2.4):
            bv.rect(x + dx - 0.7, FRONT - 5.8, x + dx + 0.7, FRONT, **gold)
    for _, x in rear_sma:
        for dx in (-2.4, 2.4):
            bv.rect(x + dx - 0.7, REAR, x + dx + 0.7, REAR + 5.8, **gold)
    bx, bz, bsx, bsz = BCONN                      # the connector's two pad rows and its hold-downs
    for i in range(40):
        zz = bz - 9.75 + i * 0.5
        for sgn in (-1, 1):
            bv.rect(bx + sgn * 2.6 - 0.6, zz - 0.13, bx + sgn * 2.6 + 0.6, zz + 0.13, **gold)
    for sgn in (-1, 1):
        bv.rect(bx - 1.6, bz + sgn * 11.7 - 0.9, bx + 1.6, bz + sgn * 11.7 + 0.9, **gold)
    bv.rect(bx - bsx / 2 - 0.5, bz - bsz / 2 - 0.5, bx + bsx / 2 + 0.5, bz + bsz / 2 + 0.5, outline=True, width=0.15, **silk)
    for name, ch, x in front_sma:
        bv.text(x, FRONT - 8.5, f'{name} {ch}', 1.2, **silk)
    for name, x in rear_sma:
        bv.text(x, REAR + 8.5, name, 1.2, **silk)
    bv.text(25, 40, 'USRP B210', 3.0, **silk)
    bv.text(25, 36.5, '2x2 MIMO   70 MHz - 6 GHz', 1.4, bold=False, **silk)
    bv.text(25, 32.5, 'PCB 156333  REV 6', 1.3, **silk)
    bv.text(25, 30.0, 'ASSEMBLED IN USA', 1.1, bold=False, **silk)
    bv.text(bx + 5.0, bz, 'J5', 1.0, **silk)
    for x, z, pr, jr in th:
        bv.shadow(x - jr * 0.7, z - jr * 0.7, x + jr * 0.7, z + jr * 0.7, 1.2)
    bv.shadow(bx - bsx / 2, bz - bsz / 2, bx + bsx / 2, bz + bsz / 2, 3.2)
    bb, bm, bn = bv.finish(grain=1.5, nstrength=2.2)
    images.update({'b210b_base': to_bytes(bb, 88), 'b210b_mr': to_bytes(bm, 92), 'b210b_nrm': to_bytes(bn, 92)})

    # -------- underside geometry: everything hangs below y = 0
    joints = Mesh()
    for x, z, pr, jr in th:                       # a solder cone round each pin, the clipped pin end
        joints.merge(lathe([(0, jr * MM), (0, jr * MM), (0.35 * MM, jr * 0.8 * MM), (0.9 * MM, pr * 1.25 * MM),
                            (1.3 * MM, pr * MM), (1.3 * MM, pr * MM), (1.7 * MM, pr * MM), (1.75 * MM, 0)],
                           (0, -1, 0), m(x, 0, z), 16))
    parts.append(('Solder joints', 'solder', joints))
    for x, z in holes:
        parts.append(('Mount ring bottom', 'gold', lathe([(0, 3.0 * MM), (0, 3.0 * MM), (0.03 * MM, 3.0 * MM), (0.03 * MM, 3.0 * MM), (0.03 * MM, 1.6 * MM)],
                                                         (0, -1, 0), m(x, 0, z), 32)))
    # the board-to-board receptacle: moulded body, a slot down the middle, contact rows, metal hold-downs
    parts.append(('Bottom connector', 'plastic', rbox(bsx * MM, 3.2 * MM, bsz * MM, 0.3 * MM, m(bx, -1.6, bz))))
    parts.append(('Bottom connector slot', 'dark', rbox(2.2 * MM, 0.05 * MM, (bsz - 4.0) * MM, 0, m(bx, -3.22, bz))))
    for i in range(40):
        zz = bz - 9.75 + i * 0.5
        for sgn in (-1, 1):
            parts.append(('Bottom connector lead', 'gold', rbox(0.9 * MM, 0.12 * MM, 0.22 * MM, 0, m(bx + sgn * 3.75, -0.06, zz))))
    for sgn in (-1, 1):
        parts.append(('Bottom connector hold-down', 'nickel', rbox(2.8 * MM, 2.4 * MM, 0.5 * MM, 0.08 * MM, m(bx, -1.2, bz + sgn * (bsz / 2 + 0.1)))))
    label = rbox(16 * MM, 0.08 * MM, 6 * MM, 0, m(-8, -0.04, -30))
    u0, v0, u1, v1 = tile(9)
    label.uv = [[u0 + (pp[0] / MM + 16) / 16 * (u1 - u0), v0 + (-27 - pp[2] / MM) / 6 * (v1 - v0)] for pp in label.p]
    parts.append(('Assembly label', 'label', label))
    return [q for q in parts if len(q[2].p)], images


# ================================================================ the lab's printed Yagi-Uda (the one on the System page)
def printed_yagi():
    """The geometry of antenna-3d.js (rebuilt there from the HFSS structure figure): a 320 mm board, 184 mm wide
    at the feed end and tapering after 100 mm to 72 mm at the tip; the ground plane on the top face is a crescent
    at the feed end; a 10 mm feed strip; eight arm pairs, one arm on each face. In that file x is across the
    board, y along it towards the beam, z up; here y becomes -Z (the beam points along -Z) and z becomes Y."""
    LEN, T, CU = 320.0, 1.6, 0.05
    half_w = lambda y: 92 if y < 100 else 92 - (y - 100) / (LEN - 100) * 56
    ground_edge = lambda x: 100 - 78 * math.sqrt(max(0.0, 1 - (x / 92) ** 2))
    top, bot = T / 2, -T / 2
    parts = []
    uvmap = lambda X, Z: [(X / MM + 92) / 184, (-Z / MM) / LEN]

    def slab(name, mat, rows, y0, y1, along_y=True, faces='all'):
        """A flat piece between heights y0..y1 (mm); rows are (t, lo, hi) outlines.
        along_y: t runs along the board and lo/hi across it; otherwise t runs across and lo/hi along."""
        mesh = Mesh()
        P = (lambda t, u, h: (u * MM, h * MM, -t * MM)) if along_y else (lambda t, u, h: (t * MM, h * MM, -u * MM))
        for h, up in ((y1, 1), (y0, -1)):
            if (faces == 'top' and up < 0) or (faces == 'bottom' and up > 0) or faces == 'sides':
                continue
            for (t0, l0, h0), (t1, l1, h1) in zip(rows[:-1], rows[1:]):
                q = [P(t0, l0, h), P(t1, l1, h), P(t1, h1, h), P(t0, h0, h)]
                mesh.add(q, [(0, up, 0)] * 4, _quad_idx(q, (0, up, 0)), [uvmap(v[0], v[2]) for v in q])
        if faces in ('all', 'sides'):
            ring = [(t, lo) for t, lo, hi in rows] + [(t, hi) for t, lo, hi in rows[::-1]]
            ctr = np.mean([P(t, u, 0) for t, u in ring], axis=0)
            for (ta, ua), (tb, ub) in zip(ring, ring[1:] + ring[:1]):
                a, b = np.array(P(ta, ua, 0)), np.array(P(tb, ub, 0))
                if np.allclose(a, b):
                    continue
                n = np.array([b[2] - a[2], 0, a[0] - b[0]])
                if np.dot(n, (a + b) / 2 - ctr) < 0:
                    n = -n
                n /= np.linalg.norm(n)
                q = [(a[0], y0 * MM, a[2]), (b[0], y0 * MM, b[2]), (b[0], y1 * MM, b[2]), (a[0], y1 * MM, a[2])]
                mesh.add(q, [n] * 4, _quad_idx(q, n), [uvmap(v[0], v[2]) for v in q])
        parts.append((name, mat, mesh))

    ys = sorted(set(list(np.arange(0, LEN + 0.1, 5)) + [100]))
    outline = [(y, -half_w(y), half_w(y)) for y in ys]
    slab('Substrate top', 'fr4top', outline, bot, top, faces='top')
    slab('Substrate bottom', 'fr4', outline, bot, top, faces='bottom')
    slab('Substrate edge', 'fr4edge', outline, bot, top, faces='sides')
    xs = np.linspace(-92, 92, 93)
    slab('Ground plane', 'copper', [(x, 0, ground_edge(x)) for x in xs], top, top + CU, along_y=False)
    slab('Feed strip', 'copper', [(ground_edge(0) - 1, -5, 5), (62, -5, 5)], top, top + CU)
    for i in range(8):
        y, arm = 62 + i * 34, 44 - i * 2
        slab(f'Arm {i + 1} top', 'copper', [(y, -arm, 0), (y + 8, -arm, 0)], top, top + CU)
        slab(f'Arm {i + 1} bottom', 'copper', [(y, 0, arm), (y + 8, 0, arm)], bot - CU, bot)

    # -------- textures (5 px per mm; the feed edge at the top of the image): fibreglass weave, silkscreen, copper
    s = 5
    feed_px = lambda self, x, y: ((x + 92) * s, y * s)

    def fr4_canvas(with_silk):
        cv = Canvas(184, LEN, s, (206, 194, 128), 150)
        cv.px = feed_px.__get__(cv)
        yy, xx = np.mgrid[0:cv.H, 0:cv.W] / s
        wv = 0.5 + 0.25 * np.sin(xx * 2 * math.pi / 0.9) * np.sign(np.sin(yy * 2 * math.pi / 1.8)) \
                 + 0.25 * np.sin(yy * 2 * math.pi / 0.9) * np.sign(np.sin(xx * 2 * math.pi / 1.8))
        b = np.asarray(cv.base, np.float32) * (0.93 + 0.07 * wv[..., None])
        cv.base = Image.fromarray(np.clip(b, 0, 255).astype(np.uint8))
        cv.height = Image.fromarray(np.clip(wv * 70, 0, 255).astype(np.uint8))
        cv.redraw()
        if with_silk:
            silk = dict(col=(240, 240, 236), rough=200, height=200)
            cv.text(30, 185, 'GNSS  L1 / B1I   YAGI-UDA', 7, angle=-90, **silk)
            cv.text(42, 185, '1561 - 1576 MHz   10 dBi', 5, angle=-90, bold=False, **silk)
            cv.text(-60, 8.5, 'F459', 4.5, **silk)
            cv.text(18, 45, 'FEED', 3.5, **silk)
        return cv

    tb, tm, tn = fr4_canvas(True).finish(grain=3, nstrength=1.6, blur_h=0.2)
    bb, bm, _ = fr4_canvas(False).finish(grain=3, nstrength=1.6, blur_h=0.2)
    cu = Canvas(184, LEN, s, (196, 120, 76), 80)
    n1, n2 = noise(cu.W, cu.H, 1, 6), noise(cu.W, cu.H, 1, 1)
    b = np.asarray(cu.base, np.float32) * (1 + 0.06 * n2[..., None]) + np.clip(n1 * 0.5, -1, 1)[..., None] * np.array([-18, -14, -6])
    cu.base = Image.fromarray(np.clip(b, 0, 255).astype(np.uint8))
    cu.rough = Image.fromarray(np.clip(80 + n1 * 22 + n2 * 8, 30, 160).astype(np.uint8))
    cu.height = Image.fromarray(np.clip(128 + n2 * 30, 0, 255).astype(np.uint8))
    cb, cm, cn = cu.finish(grain=2, nstrength=0.8, blur_h=0.4)
    images = {'fr4t_base': to_bytes(tb, 88), 'fr4t_mr': to_bytes(tm, 90), 'fr4_nrm': to_bytes(tn, 90),
              'fr4_base': to_bytes(bb, 88), 'fr4_mr': to_bytes(bm, 90),
              'cu_base': to_bytes(cb, 88), 'cu_mr': to_bytes(cm, 90), 'cu_nrm': to_bytes(cn, 90)}

    # -------- end-launch SMA on the feed edge (y = 0), its pin soldered onto the feed strip
    m = lambda x, y, z: [x * MM, y * MM, z * MM]
    parts.append(('SMA body', 'gold', rbox(9.5 * MM, 9.5 * MM, 2.0 * MM, 0.3 * MM, m(0, 0, 1.0))))
    parts.append(('SMA collar', 'gold', rbox(6.4 * MM, 6.4 * MM, 1.6 * MM, 0.3 * MM, m(0, 0, 2.8))))
    sma_front(m(0, 0, 5.2), (0, 0, 1), parts, 'SMA')
    for sgn in (-1, 1):
        for lx in (-2.8, 2.8):
            parts.append(('SMA leg', 'gold', rbox(1.2 * MM, 0.6 * MM, 5.0 * MM, 0.1 * MM, m(lx, sgn * (T / 2 + 0.3), -2.5))))
            parts.append(('SMA leg solder', 'solder', ellipsoid(1.0 * MM, 0.4 * MM, 3.0 * MM, m(lx, sgn * (T / 2 + 0.25), -2.6), 10)))
    parts.append(('SMA pin', 'gold', rbox(1.0 * MM, 0.35 * MM, 5.0 * MM, 0.15 * MM, m(0, top + 0.2, -2.5))))
    parts.append(('SMA pin solder', 'solder', ellipsoid(1.4 * MM, 0.5 * MM, 3.2 * MM, m(0, top + 0.25, -3.0), 12)))

    # -------- two M3 screws with nylon washers and nuts at the feed end (where it mounts on its bracket)
    for x in (-70, 70):
        z = -8.0
        parts.append(('Screw head', 'steel', lathe([(0, 0), (0, 2.75 * MM), (0, 2.75 * MM), (0.6 * MM, 2.7 * MM), (1.4 * MM, 2.2 * MM), (1.8 * MM, 1.2 * MM), (1.9 * MM, 0)],
                                                   (0, 1, 0), m(x, top + CU, z), 32)))
        parts.append(('Screw recess', 'dark', rbox(2.6 * MM, 0.1 * MM, 0.6 * MM, 0, m(x, top + CU + 1.88, z))))
        parts.append(('Screw recess', 'dark', rbox(0.6 * MM, 0.1 * MM, 2.6 * MM, 0, m(x, top + CU + 1.88, z))))
        parts.append(('Nylon washer', 'nylon', lathe([(0, 1.7 * MM), (0, 1.7 * MM), (0, 3.6 * MM), (0, 3.6 * MM), (-0.8 * MM, 3.6 * MM), (-0.8 * MM, 3.6 * MM), (-0.8 * MM, 1.7 * MM)],
                                                     (0, 1, 0), m(x, bot, z), 32)))
        parts.append(('Nut', 'steel', lathe([(0, 1.6 * MM), (0, 1.6 * MM), (0, 3.15 * MM), (0, 3.15 * MM), (-2.4 * MM, 3.15 * MM), (-2.4 * MM, 3.15 * MM), (-2.4 * MM, 1.6 * MM)],
                                            (0, 1, 0), m(x, bot - 0.8, z), 6, rot=math.pi / 6)))
        parts.append(('Screw tail', 'steel', cyl(1.5 * MM, 3.4 * MM, 'y', m(x, bot - 2.4, z), 20)))
    return parts, images


if __name__ == '__main__':
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'models')
    import build_b210                             # the B210 is built from the lab's own photos (tools/build_b210.py)
    p, im = build_b210.b210()
    write_glb(os.path.join(out, 'usrp-b210.glb'), 'USRP B210', p, im)
    import build_yagi                             # the antenna is built from the lab's own photos (tools/build_yagi.py)
    p, im = build_yagi.yagi()
    write_glb(os.path.join(out, 'yagi-printed.glb'), 'Printed Yagi-Uda', p, im)
