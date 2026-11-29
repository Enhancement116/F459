"""Geometry for the drone models in tools/build_devices.py: lofted fuselages, tapered arms, bell motors,
twisted two/three-blade propellers with an airfoil section, ducts and guard grilles, gimbal cameras, vision sensors.

All inputs are millimetres; meshes come out in metres (MM). Axes: x to the right, y up, z forward (nose at +z).
"""
import math

import numpy as np

from build_models import MM, Mesh


def smooth(m, crease=None):
    """Vertex normals from the faces around each vertex (area weighted)."""
    P = np.array(m.p, float)
    I = np.array(m.i, int).reshape(-1, 3)
    fn = np.cross(P[I[:, 1]] - P[I[:, 0]], P[I[:, 2]] - P[I[:, 0]])
    N = np.zeros_like(P)
    for k in range(3):
        np.add.at(N, I[:, k], fn)
    N /= np.maximum(np.linalg.norm(N, axis=1), 1e-12)[:, None]
    m.n = N.tolist()
    return m


def grid_mesh(rings, closed=True, cap0=True, cap1=True):
    """rings: list of (k, 3) arrays in mm, same k; skins them, optional end caps; outward winding from ring order
    (rings must run counter-clockwise when seen from the end the list runs towards)."""
    m = Mesh()
    k = len(rings[0])
    for r in rings:
        m.p += (np.asarray(r) * MM).tolist()
    for a in range(len(rings) - 1):
        for j in range(k if closed else k - 1):
            j2 = (j + 1) % k
            q0, q1 = a * k + j, a * k + j2
            m.i += [q0, q1 + k, q1, q0, q0 + k, q1 + k]
    for cap, ring_i, flip in ((cap0, 0, True), (cap1, len(rings) - 1, False)):
        if not cap:
            continue
        c = np.asarray(rings[ring_i]).mean(0)
        ci = len(m.p)
        m.p.append((c * MM).tolist())
        base = ring_i * k
        for j in range(k):
            j2 = (j + 1) % k
            m.i += ([ci, base + j2, base + j] if flip else [ci, base + j, base + j2])
    m.n = [[0, 1, 0]] * len(m.p)
    m.uv = [[0.0, 0.0]] * len(m.p)
    return smooth(m)


def sect(hw, yt, yb, n=3.0, seg=48, xc=0.0):
    """Superellipse cross-section in the x-y plane: half width hw, top yt, bottom yb, squareness n."""
    yc, hh = (yt + yb) / 2, (yt - yb) / 2
    out = []
    for j in range(seg):
        a = 2 * math.pi * j / seg
        c, s = math.cos(a), math.sin(a)
        out.append((xc + hw * math.copysign(abs(c) ** (2 / n), c), yc + hh * math.copysign(abs(s) ** (2 / n), s)))
    return out


def loft_z(stations, seg=48, n=3.0):
    """Fuselage from stations (z, half width, y top, y bottom[, n]) running rear -> front."""
    rings = []
    for st in stations:
        z, hw, yt, yb = st[:4]
        nn = st[4] if len(st) > 4 else n
        rings.append([(x, y, z) for x, y in sect(hw, yt, yb, nn, seg)])
    return grid_mesh(rings)


def frame_from(d):
    d = np.asarray(d, float); d /= np.linalg.norm(d)
    up = np.array([0, 1, 0]) if abs(d[1]) < 0.9 else np.array([1, 0, 0])
    u = np.cross(up, d); u /= np.linalg.norm(u)
    v = np.cross(d, u)
    return d, u, v


def tube(path, sections, seg=24):
    """Sweep along a polyline path [(x, y, z)], sections [(half width, half height, n)] per point.
    Width runs horizontally (perpendicular to the path in plan), height vertically."""
    P = [np.asarray(p, float) for p in path]
    rings = []
    for i, p in enumerate(P):
        d = (P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)])
        d, u, v = frame_from(d)
        hw, hh, n = sections[i]
        ring = []
        for j in range(seg):
            a = 2 * math.pi * j / seg
            c, s = math.cos(a), math.sin(a)
            x = hw * math.copysign(abs(c) ** (2 / n), c)
            y = hh * math.copysign(abs(s) ** (2 / n), s)
            ring.append(p + u * x + v * y)
        rings.append(ring)
    return grid_mesh(rings)


def revolve(profile, centre, seg=48, axis='y'):
    """Lathe a (r, h) profile about a vertical axis through centre (mm); profile runs bottom -> top, outside first."""
    cx, cy, cz = centre
    rings = []
    for r, h in profile:
        ring = []
        for j in range(seg):
            a = 2 * math.pi * j / seg
            ring.append((cx + r * math.cos(a), cy + h, cz - r * math.sin(a)))
        rings.append(ring)
    return grid_mesh(rings, cap0=profile[0][0] > 0.01, cap1=profile[-1][0] > 0.01)


def blade(R, chord_root, chord_tip, twist_root, twist_tip, thick=0.08, r0=6.0, nr=14, nc=10, sweep=0.0):
    """One propeller blade along +x from r0 to R, lying flat in x-z, with a cambered thin airfoil, chord taper
    (widest at 30% span), twist (degrees, root -> tip) and a rounded tip. Returns rings for grid_mesh."""
    rings = []
    for i in range(nr + 1):
        t = i / nr
        r = r0 + (R - r0) * t
        # chord: grows to a max near 30 % span, then tapers, rounded at the very tip
        cmax = chord_root * 1.25
        if t < 0.3:
            c = chord_root + (cmax - chord_root) * (t / 0.3)
        else:
            c = cmax + (chord_tip - cmax) * ((t - 0.3) / 0.7)
        if t > 0.92:
            c *= math.sqrt(max(0.05, 1 - ((t - 0.92) / 0.08) ** 2))
        tw = math.radians(twist_root + (twist_tip - twist_root) * t)
        th = max(0.35, thick * c)
        ring = []
        for j in range(nc):                          # around the airfoil: upper surface front->back, lower back->front
            a = 2 * math.pi * j / nc
            xc = 0.5 * math.cos(a)                    # -0.5 .. 0.5 along the chord
            camber = 0.04 * c * (1 - (2 * xc) ** 2)
            yc = (th / 2) * math.sin(a) * (1 - 0.6 * (xc + 0.5)) + camber
            zc = xc * c - sweep * t * c
            # twist about the quarter chord, lifting the leading edge
            zr = zc * math.cos(tw) - yc * math.sin(tw)
            yr = zc * math.sin(tw) + yc * math.cos(tw)
            ring.append((r, yr, zr))
        rings.append(ring)
    return rings


def propeller(parts, mat_blade, mat_tip, x, y, z, R, blades=2, ang0=0.0, chord=(9, 4), twist=(22, 8), tip=0.0, hub_r=5.0, hub_mat=None):
    """Propeller centred at (x, y, z): `blades` twisted blades and a domed hub; tip > 0 paints that length orange."""
    for k in range(blades):
        a = ang0 + 2 * math.pi * k / blades
        rings = blade(R, chord[0], chord[1], twist[0], twist[1], r0=hub_r * 0.8)
        ca, sa = math.cos(a), math.sin(a)
        rot = lambda q: (x + q[0] * ca + q[2] * sa, y + q[1], z - q[0] * sa + q[2] * ca)
        if tip > 0:
            cut = next(i for i, rg in enumerate(rings) if rg[0][0] >= R - tip)
            body, end = rings[:cut + 1], rings[cut:]
            parts.append(('Propeller blade', mat_blade, grid_mesh([[rot(q) for q in rg] for rg in body], cap1=False)))
            parts.append(('Propeller tip', mat_tip, grid_mesh([[rot(q) for q in rg] for rg in end], cap0=False)))
        else:
            parts.append(('Propeller blade', mat_blade, grid_mesh([[rot(q) for q in rg] for rg in rings])))
    parts.append(('Propeller hub', hub_mat or mat_blade, revolve([(hub_r, -1.6), (hub_r, 1.0), (hub_r * 0.75, 2.2), (hub_r * 0.3, 2.8), (0.0, 2.9)], (x, y, z), 32)))


def motor(parts, mat_bell, mat_cap, x, y, z, r, h, mat_coil=None, fins=10):
    """Outrunner motor standing on (x, y, z): a bell with ventilation slots (dark gaps), a cap on top; if mat_coil
    is given, copper windings show through the slots."""
    parts.append(('Motor base', mat_cap, revolve([(r * 0.9, 0), (r * 0.95, 0.8), (r * 0.95, 1.6)], (x, y, z), 40)))
    if mat_coil:
        parts.append(('Motor windings', mat_coil, revolve([(r * 0.82, 1.4), (r * 0.82, h * 0.7), (0.0, h * 0.7)], (x, y, z), 40)))
    gap = 2 * math.pi / fins
    for k in range(fins):                            # bell skirt as separate panels, leaving slots between them
        a0, a1 = k * gap + gap * 0.18, (k + 1) * gap - gap * 0.18
        ring_lo, ring_hi = [], []
        for j in range(5):
            a = a0 + (a1 - a0) * j / 4
            ring_lo.append((x + r * math.cos(a), y + h * 0.45, z - r * math.sin(a)))
            ring_hi.append((x + r * math.cos(a), y + h * 0.82, z - r * math.sin(a)))
        inner_lo = [(x + (r - 0.8) * math.cos(a0 + (a1 - a0) * j / 4), y + h * 0.45, z - (r - 0.8) * math.sin(a0 + (a1 - a0) * j / 4)) for j in range(5)]
        m = grid_mesh([ring_lo, ring_hi], closed=False, cap0=False, cap1=False)
        parts.append(('Motor bell', mat_bell, m))
    parts.append(('Motor bell', mat_bell, revolve([(r, h * 0.82), (r, h * 0.92), (r * 0.82, h), (r * 0.35, h + 0.3), (0.0, h + 0.3)], (x, y, z), 48)))
    parts.append(('Motor bell', mat_bell, revolve([(r, h * 0.3), (r, h * 0.45)], (x, y, z), 48)))


def duct(parts, m_, x, y, z, r_in, r_out, h, lip=2.0):
    """Ducted prop guard: a ring with a rounded top lip flaring outwards (Avata style)."""
    prof = [(r_out - 0.6, -h / 2), (r_out, -h / 2 + 1.0), (r_out, h / 2 - lip), (r_out + 0.6, h / 2 - lip * 0.4),
            (r_out - 0.5, h / 2), (r_in + lip, h / 2), (r_in, h / 2 - lip * 0.6), (r_in, -h / 2 + 0.6), (r_in + 0.6, -h / 2), (r_out - 0.6, -h / 2)]
    parts.append(('Duct', m_, revolve(prof, (x, y, z), 96)))


def ring_band(parts, m_, x, y, z, r, w, h, seg=96):
    prof = [(r + w / 2, -h / 2), (r + w / 2, h / 2), (r - w / 2, h / 2), (r - w / 2, -h / 2), (r + w / 2, -h / 2)]
    parts.append(('Guard ring', m_, revolve(prof, (x, y, z), seg)))


def bar(parts, m_, p0, p1, hw, hh, n=2.4):
    parts.append(('Rib', m_, tube([p0, p1], [(hw, hh, n), (hw, hh, n)], 12)))


def lens_front(parts, mats, x, y, z, r, ring=1.0, depth=1.2, normal=(0, 0, 1)):
    """Camera / vision lens facing `normal`: ring, dark glass, coated element, cover."""
    ring_m, glass_m, coat_m = mats
    n = np.asarray(normal, float); n /= np.linalg.norm(n)
    d, u, v = frame_from(n)
    def circle(rr, off, seg=40):
        return [tuple(np.array([x, y, z]) + n * off + u * rr * math.cos(2 * math.pi * j / seg) + v * rr * math.sin(2 * math.pi * j / seg)) for j in range(seg)]
    parts.append(('Lens ring', ring_m, grid_mesh([circle(r + ring, 0), circle(r + ring, depth * 0.4), circle(r + ring * 0.4, depth * 0.6), circle(r, depth * 0.5), circle(r, 0)], cap0=False, cap1=False)))
    parts.append(('Lens glass', glass_m, grid_mesh([circle(r, 0.05), circle(r * 0.7, 0.35), circle(r * 0.2, 0.5)], cap0=False, cap1=True)))
    parts.append(('Lens element', coat_m, grid_mesh([circle(r * 0.55, 0.38), circle(r * 0.3, 0.45)], cap0=False, cap1=True)))


def box(parts, m_, c, size, r=1.0, n=4.0):
    """Rounded box centred at c, size (w, h, d), as a loft along z."""
    x, y, z = c
    w, h, d = size
    st = [(z - d / 2, w / 2 - r, y + h / 2 - r, y - h / 2 + r, n), (z - d / 2 + r * 0.3, w / 2 - r * 0.3, y + h / 2 - r * 0.3, y - h / 2 + r * 0.3, n),
          (z - d / 2 + r, w / 2, y + h / 2, y - h / 2, n), (z + d / 2 - r, w / 2, y + h / 2, y - h / 2, n),
          (z + d / 2 - r * 0.3, w / 2 - r * 0.3, y + h / 2 - r * 0.3, y - h / 2 + r * 0.3, n), (z + d / 2, w / 2 - r, y + h / 2 - r, y - h / 2 + r, n)]
    m = loft_z(st, 40)
    m.p = [[q[0] + x * MM, q[1], q[2]] for q in m.p]
    parts.append(('Housing', m_, m))


# ---------------------------------------------------------------- hard-surface shells (flat panels, crisp edges)
def hard(m, crease=32.0):
    """Unweld and give each corner the average normal of only those faces within `crease` degrees of its own face,
    so flat panels stay flat and edges stay sharp."""
    P = np.array(m.p, float)
    I = np.array(m.i, int).reshape(-1, 3)
    fn = np.cross(P[I[:, 1]] - P[I[:, 0]], P[I[:, 2]] - P[I[:, 0]])
    area = np.linalg.norm(fn, axis=1)
    fu = fn / np.maximum(area, 1e-12)[:, None]
    cos_c = math.cos(math.radians(crease))
    vf = [[] for _ in range(len(P))]
    for f, tri in enumerate(I):
        for v in tri:
            vf[v].append(f)
    out = Mesh()
    for f, tri in enumerate(I):
        for v in tri:
            acc = np.zeros(3)
            for g in vf[v]:
                if np.dot(fu[g], fu[f]) >= cos_c:
                    acc += fn[g]
            ln = np.linalg.norm(acc)
            out.p.append(P[v].tolist())
            out.n.append((acc / ln if ln > 1e-12 else fu[f]).tolist())
            out.uv.append([0.0, 0.0])
        b = len(out.p) - 3
        out.i += [b, b + 1, b + 2]
    return out


def sect_panel(hw_bot, hw_top, yt, yb, r=2.0, rseg=3):
    """Trapezoid section (wider at the bottom or top) with small rounded corners: straight flat sides."""
    r = max(0.2, min(r, (yt - yb) / 2 - 0.05, hw_top - 0.05, hw_bot - 0.05))
    corners = [(hw_bot, yb), (hw_top, yt), (-hw_top, yt), (-hw_bot, yb)]          # CCW seen from +z
    pts = []
    n = len(corners)
    for k in range(n):
        p0, p1, p2 = (np.array(corners[k - 1], float), np.array(corners[k], float), np.array(corners[(k + 1) % n], float))
        a, b = p0 - p1, p2 - p1
        a /= np.linalg.norm(a); b /= np.linalg.norm(b)
        half = math.acos(max(-1, min(1, float(np.dot(a, b))))) / 2
        dcen = r / math.sin(half)
        bis = (a + b) / np.linalg.norm(a + b)
        c = p1 + bis * dcen
        t0 = p1 + a * (r / math.tan(half))
        t1 = p1 + b * (r / math.tan(half))
        a0 = math.atan2(*(t0 - c)[::-1]); a1 = math.atan2(*(t1 - c)[::-1])
        da = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
        for j in range(rseg + 1):
            ang = a0 + da * j / rseg
            pts.append((c[0] + r * math.cos(ang), c[1] + r * math.sin(ang)))
    # start on the bottom edge so ring indices line up between stations
    return pts


def loft_panels(stations, crease=32.0, rseg=3):
    """Hard-surface fuselage from stations (z, hw_bottom, hw_top, y_top, y_bottom, corner r), rear -> front."""
    rings = []
    for z, hb, ht, yt, yb, r in stations:
        rings.append([(x, y, z) for x, y in sect_panel(hb, ht, yt, yb, r, rseg)])
    return hard(grid_mesh(rings), crease)


def slab_panel(parts, m_, c, size, r=1.2, taper=0.0, crease=32.0):
    """A crisp box (w, h, d) centred at c, top narrowed by `taper` mm per side."""
    x, y, z = c
    w, h, d = size
    st = [(z - d / 2, w / 2 - r, w / 2 - taper - r, y + h / 2 - r, y - h / 2 + r, r * 0.6),
          (z - d / 2 + r, w / 2, w / 2 - taper, y + h / 2, y - h / 2, r),
          (z + d / 2 - r, w / 2, w / 2 - taper, y + h / 2, y - h / 2, r),
          (z + d / 2, w / 2 - r, w / 2 - taper - r, y + h / 2 - r, y - h / 2 + r, r * 0.6)]
    m = loft_panels(st, crease)
    m.p = [[q[0] + x * MM, q[1], q[2]] for q in m.p]
    parts.append(('Panel', m_, m))
