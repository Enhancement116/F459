"""The lab's own USRP B210, rebuilt from its two photos (tools/b210_photo/, made by tools/b210_photo.py).

    python -I tools/build_b210.py        ->  models/usrp-b210.glb

Board 100 x 154.7 x 1.6 mm. Both faces carry the lab's photos, rectified to the outline at 12 px per mm, so every
trace, pad, designator, label and sticker is the board's own. Parts stand on their own picture: positions of the
connectors, sockets, headers, buttons and the big packages were measured on the rectified photos, the small parts
were found on them by tools/b210_photo.py, and the top face of every low part shows the photo of that part (its
marking, its colour), while the sides get a material of the part's colour. Mesh helpers, the SMA jack and the
glTF writer come from tools/build_models.py.
"""
import io
import json
import math
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_models as bm
from build_models import MM, Mesh, rbox, lathe, cyl, ellipsoid, holed_face, hole_wall, sma_front, _quad_idx

HERE = os.path.dirname(os.path.abspath(__file__))
PH = os.path.join(HERE, 'b210_photo')
W, L, T = 100.0, 154.7, 1.6
REAR, FRONT = -L / 2, L / 2
top = T

bm.MATS.update({
    'pcbtop': dict(c='#ffffff', m=1.0, r=1.0, tex='b210_base', mr='b210_mr', nrm='b210_nrm', spec=0.35),
    'pcbbot': dict(c='#ffffff', m=1.0, r=1.0, tex='b210b_base', mr='b210b_mr', nrm='b210b_nrm', spec=0.35),
    'labelside': dict(c='#eef0ec', m=0.0, r=0.6),
    'stickergreen': dict(c='#bfe6d2', m=0.0, r=0.6),
    'mlccside': dict(c='#a8987e', m=0.0, r=0.6),
    'chipside': dict(c='#161618', m=0.0, r=0.5),
    'greyside': dict(c='#8d8f8e', m=0.2, r=0.6),
    'brownside': dict(c='#6e5640', m=0.0, r=0.6),
    'ledside': dict(c='#e8e4da', m=0.0, r=0.3),
    'ind_wire': dict(c='#7a5a3c', m=0.3, r=0.5),
    'rubber': dict(c='#0d0d0e', m=0.0, r=0.7),
    'gold': dict(c='#e2b961', m=1.0, r=0.3),
    'nickel': dict(c='#dfe2e5', m=1.0, r=0.3),
    'nickel_in': dict(c='#7c8086', m=1.0, r=0.45),
    'jack': dict(c='#1b1b1d', m=0.0, r=0.4),
    'button': dict(c='#2b63c6', m=0.0, r=0.4),
    'usbhousing': dict(c='#1d4296', m=0.0, r=0.5),
    'usbblue': dict(c='#2552a8', m=0.0, r=0.45),
    'solder': dict(c='#8e9397', m=0.6, r=0.5),          # tin-lead joints: duller than polished metal
    'redcap': dict(c='#c4161c', m=0.0, r=0.45),
})


def m(*v):
    return [c * MM for c in v]


def uv_top(p):
    return [(p[0] / MM + W / 2) / W, (p[2] / MM - REAR) / L]


def uv_bot(p):
    return [(p[0] / MM + W / 2) / W, (FRONT - p[2] / MM) / L]


def split_photo(mesh, side):
    """Faces looking straight out of the board's face get the photo (planar UVs), the rest stays as it is."""
    up = 1 if side == 'top' else -1
    ph, rest = Mesh(), Mesh()
    for t in range(0, len(mesh.i), 3):
        ids = mesh.i[t:t + 3]
        face = all(mesh.n[k][1] * up > 0.85 for k in ids)
        dst = ph if face else rest
        base = len(dst.p)
        for k in ids:
            dst.p.append(mesh.p[k]); dst.n.append(mesh.n[k])
            dst.uv.append((uv_top if side == 'top' else uv_bot)(mesh.p[k]) if face else mesh.uv[k])
        dst.i += [base, base + 1, base + 2]
    return ph, rest


def side_mat(col):
    r, g, b = col
    if max(col) - min(col) < 28:
        return 'greyside' if min(col) > 95 else 'chipside'
    if r > 150 and g > 140 and b > 120:
        return 'ledside'
    if r > b + 25 and r > 110:
        return 'mlccside' if r > 140 else 'brownside'
    return 'chipside'


def b210():
    parts = []
    photo_top, photo_bot = [], []                 # meshes whose outward faces take the photo

    def box(name, mat, sx, sy, sz, x, z, y0=None, r=0.12, photo=True, below=False):
        """a part standing on the top (or hanging under the bottom) face; photo: its outer face shows the picture"""
        if below:
            y0 = 0.0 if y0 is None else y0
            mesh = rbox(sx * MM, sy * MM, sz * MM, r * MM, m(x, y0 - sy / 2, z))
        else:
            y0 = top if y0 is None else y0
            mesh = rbox(sx * MM, sy * MM, sz * MM, r * MM, m(x, y0 + sy / 2, z))
        if photo:
            (photo_bot if below else photo_top).append((name, mat, mesh))
        else:
            parts.append((name, mat, mesh))

    # -------- the board: both faces photographed, holes through it
    holes = [(-46.85, -63.75), (46.85, -62.95), (-46.85, 57.35), (46.85, 57.35)]      # ring centres on the photo
    slots = [(44.28, 64.2), (37.18, 64.22), (24.08, 64.27), (16.89, 64.3), (-1.54, 64.41), (-8.76, 64.42),
             (-21.75, 64.4), (-29.36, 64.52)]                                            # plated ovals beside the LEDs
    cut = [(dict(x=x, z=z, r=1.6), True) for x, z in holes] + [(dict(x=x, z=z, hx=1.0, hz=1.5), True) for x, z in slots]
    for h, _ in cut:
        h['cx'], h['cz'] = h.get('hx', h.get('r')) + 0.35, h.get('hz', h.get('r')) + 0.35
    hs = [h for h, _ in cut]
    n_of = lambda h: 40 if h.get('r', 0) >= 1.2 else 28
    parts.append(('PCB top', 'pcbtop', holed_face(W, L, top, 1, hs, lambda x, z: ((x + W / 2) / W, (z - REAR) / L), n_of)))
    parts.append(('PCB bottom', 'pcbbot', holed_face(W, L, 0, -1, hs, lambda x, z: ((x + W / 2) / W, (FRONT - z) / L), n_of)))
    edge = Mesh()
    for (xa, za), (xb, zb), nn in (((-W / 2, FRONT), (W / 2, FRONT), (0, 0, 1)), ((W / 2, REAR), (-W / 2, REAR), (0, 0, -1)),
                                    ((W / 2, FRONT), (W / 2, REAR), (1, 0, 0)), ((-W / 2, REAR), (-W / 2, FRONT), (-1, 0, 0))):
        q = [m(xa, 0, za), m(xb, 0, zb), m(xb, T, zb), m(xa, T, za)]
        edge.merge(Mesh().add(q, [nn] * 4, _quad_idx(q, nn)))
    parts.append(('PCB edge (plated)', 'gold', edge))
    barrels = Mesh()
    for h, _ in cut:
        barrels.merge(hole_wall(h, -0.03, T + 0.03, n_of(h)))
    parts.append(('Plated hole barrels', 'gold', barrels))

    # -------- SMA jacks, straddling the board edge
    AX = top + 0.35
    front_sma = [('RF A TX/RX', -33.5), ('RF A RX2', -12.8), ('RF B RX2', 12.75), ('RF B TX/RX', 33.1)]   # measured on the photo
    rear_sma = [('PPS', -20.9), ('10MHz', 15.8), ('GPS ANT', 35.8)]

    def board_sma(tag, x, edge_z, d):
        # end-launch jack as on the photo: a 9.5 mm flange at the edge, flat legs 4.4 mm either side of the pin
        parts.append((f'{tag} flange', 'gold', rbox(9.5 * MM, 6.4 * MM, 1.6 * MM, 0.3 * MM, m(x, AX, edge_z + d * 0.8))))
        for dx in (-4.4, 4.4):
            for yy in (top + 0.32, -0.32):
                parts.append((f'{tag} leg', 'gold', rbox(1.8 * MM, 0.64 * MM, 5.6 * MM, 0.12 * MM, m(x + dx, yy, edge_z - d * 2.8))))
            for y_ in (top + 0.03, -0.03):
                parts.append((f'{tag} solder', 'solder', ellipsoid(1.0 * MM, 0.16 * MM, 2.9 * MM, m(x + dx, y_, edge_z - d * 3.0), 10)))
        parts.append((f'{tag} pin', 'gold', rbox(0.5 * MM, 0.25 * MM, 3.0 * MM, 0.05 * MM, m(x, top + 0.12, edge_z - d * 1.5))))
        parts.append((f'{tag} pin solder', 'solder', ellipsoid(0.5 * MM, 0.2 * MM, 1.5 * MM, m(x, top + 0.05, edge_z - d * 1.5), 8)))
        sma_front(m(x, AX, edge_z + d * 3.2), (0, 0, d), parts, tag)

    for name, x in front_sma:
        board_sma(name, x, FRONT, 1)
    for name, x in rear_sma:
        board_sma(name, x, REAR, -1)

    # -------- USB 3.0 Type-B receptacle (J701), opening towards the rear edge: a stamped steel shell (sheet bent
    # with rounded corners, an embossed panel and two latch slits on top), the blue SuperSpeed housing set back in
    # the opening, the USB 2.0 tongue with its contacts, the USB 3.0 tongue above it
    ux, uz0, depth = -1.7, REAR - 2.9, 17.7
    P3 = lambda x, y, z: [(ux + x) * MM, (top + y) * MM, z * MM]

    def fillet(pts, r, n=5):
        """round every corner of an outline with radius r (n points per corner, so outlines keep matching counts)"""
        out = []
        N = len(pts)
        for k in range(N):
            p0, p1, p2 = np.array(pts[k - 1], float), np.array(pts[k], float), np.array(pts[(k + 1) % N], float)
            a_, b_ = p0 - p1, p2 - p1
            la, lb = np.linalg.norm(a_), np.linalg.norm(b_)
            a_, b_ = a_ / la, b_ / lb
            ang = math.acos(np.clip(np.dot(a_, b_), -1, 1))
            t = min(r / math.tan(ang / 2), la * 0.45, lb * 0.45)
            s0, s1 = p1 + a_ * t, p1 + b_ * t
            for j in range(n):                      # quadratic Bezier through the corner
                u = j / (n - 1)
                out.append(tuple((1 - u) ** 2 * s0 + 2 * (1 - u) * u * p1 + u * u * s1))
        return out

    def walls(pts, z0, z1, inward):
        """the side of an extruded outline, smooth across the rounded corners"""
        w = Mesh()
        N = len(pts)
        P = np.array(pts, float)
        en = []
        for k in range(N):
            e = P[(k + 1) % N] - P[k]
            nn = np.array([e[1], -e[0]]) * (-1 if inward else 1)
            en.append(nn / (np.linalg.norm(nn) or 1))
        vn = []
        for k in range(N):
            a_, b_ = en[k - 1], en[k]
            vn.append((a_ + b_) / (np.linalg.norm(a_ + b_) or 1) if np.dot(a_, b_) > 0.6 else None)
        for k in range(N):
            k2 = (k + 1) % N
            na = vn[k] if vn[k] is not None else en[k]
            nb = vn[k2] if vn[k2] is not None else en[k]
            q = [P3(*P[k], z0), P3(*P[k2], z0), P3(*P[k2], z1), P3(*P[k], z1)]
            nrm = [(na[0], na[1], 0), (nb[0], nb[1], 0), (nb[0], nb[1], 0), (na[0], na[1], 0)]
            w.merge(Mesh().add(q, nrm, _quad_idx(q, (en[k][0], en[k][1], 0))))
        return w

    def ring(a_, b_, z, nz=-1):
        f = Mesh()
        for k in range(len(a_)):
            k2 = (k + 1) % len(a_)
            q = [P3(*a_[k], z), P3(*a_[k2], z), P3(*b_[k2], z), P3(*b_[k], z)]
            f.merge(Mesh().add(q, [(0, 0, nz)] * 4, _quad_idx(q, (0, 0, nz))))
        return f

    def fan(pts, z, nz):
        f = Mesh()
        P = [P3(x, y, z) for x, y in pts]
        c = P3(float(np.mean([p_[0] for p_ in pts])), float(np.mean([p_[1] for p_ in pts])), z)
        for k in range(len(P)):
            q = [c, P[k], P[(k + 1) % len(P)], P[(k + 1) % len(P)]]
            f.merge(Mesh().add(q, [(0, 0, nz)] * 4, _quad_idx(q, (0, 0, nz))))
        return f
    outer = fillet([(-5.65, 0), (5.65, 0), (5.65, 8.6), (4.2, 10.0), (4.2, 12.5), (-4.2, 12.5), (-4.2, 10.0), (-5.65, 8.6)], 0.7)
    lip = fillet([(-5.35, 0.3), (5.35, 0.3), (5.35, 8.45), (3.9, 9.85), (3.9, 12.2), (-3.9, 12.2), (-3.9, 9.85), (-5.35, 8.45)], 0.45)
    inner = fillet([(-4.22, 1.4), (4.22, 1.4), (4.22, 8.0), (3.1, 9.2), (3.1, 11.6), (-3.1, 11.6), (-3.1, 9.2), (-4.22, 8.0)], 0.3)
    parts.append(('USB shell', 'nickel', walls(outer, uz0, uz0 + depth, False)))
    parts.append(('USB shell front edge', 'nickel', ring(outer, lip, uz0)))
    parts.append(('USB shell inside', 'nickel_in', walls(lip, uz0, uz0 + 1.2, True)))
    parts.append(('USB housing face', 'usbhousing', ring(lip, inner, uz0 + 1.2)))
    parts.append(('USB opening walls', 'usbshell_in', walls(inner, uz0 + 1.2, uz0 + depth - 2.0, True)))
    parts.append(('USB housing floor', 'dark', fan(inner, uz0 + depth - 2.0, -1)))
    parts.append(('USB shell back', 'nickel', fan(outer, uz0 + depth, 1)))
    tl = depth - 4.0
    tz = uz0 + 2.0 + tl / 2
    parts.append(('USB 2.0 tongue', 'usbblue', rbox(5.6 * MM, 3.0 * MM, tl * MM, 0.35 * MM, P3(0, 4.9, tz))))
    parts.append(('USB 3.0 tongue', 'usbblue', rbox(4.6 * MM, 1.0 * MM, tl * MM, 0.25 * MM, P3(0, 10.25, tz))))
    for x in (-1.25, 1.25):
        for y in (6.42, 3.38):
            parts.append(('USB contact', 'gold', rbox(1.0 * MM, 0.08 * MM, (tl - 2.0) * MM, 0.02 * MM, P3(x, y, tz + 0.6))))
    for k in range(5):
        parts.append(('USB SS contact', 'gold', rbox(0.5 * MM, 0.08 * MM, (tl - 2.5) * MM, 0.02 * MM, P3(-1.8 + k * 0.9, 9.72, tz + 0.8))))
    zc = uz0 + depth * 0.55                        # stamped details on top: embossed panel, two latch slits
    parts.append(('USB shell emboss', 'nickel', rbox(6.4 * MM, 0.16 * MM, 8.0 * MM, 0.12 * MM, P3(0, 12.5 + 0.06, zc))))
    for sx_ in (-2.3, 2.3):
        parts.append(('USB latch slit', 'usbshell_in', rbox(0.35 * MM, 0.04 * MM, 3.4 * MM, 0.0, P3(sx_, 12.5 + 0.15, uz0 + 3.2))))
    for sgn in (-1, 1):                            # pressed ribs on the shoulders, the legs into the board
        parts.append(('USB shell rib', 'nickel', rbox(0.14 * MM, 4.0 * MM, 9.0 * MM, 0.06 * MM, P3(sgn * 5.69, 4.6, zc))))
        for zz in (uz0 + 5.5, uz0 + 13.5):
            parts.append(('USB shell leg', 'nickel', rbox(0.3 * MM, 2.6 * MM, 1.6 * MM, 0.08 * MM, m(ux + sgn * 5.5, top - 1.0, zz))))

    # -------- DC barrel jack (J600): black moulding with soft edges, a raised collar round the 6.3 mm bore, the
    # body stepping down behind it, the centre pin standing in the bore
    DC_X = -39.4
    jf = REAR + 4.3 - 7.4
    # the front block is open at the bore: a face with the hole cut, four soft-edged walls round it
    jface = holed_face(9.0, 11.0, 0, 1, [dict(x=0.0, z=0.7, r=3.15, cx=4.49, cz=4.2)], lambda x_, z_: (0.5, 0.5), lambda h: 48)
    jface.p = [[DC_X * MM + q[0], (top + 5.5) * MM + q[2], (jf + 0.4) * MM - q[1]] for q in jface.p]
    jface.n = [[q[0], q[2], -q[1]] for q in jface.n]
    parts.append(('DC jack face', 'jack', jface))
    for nm_, sx, sy, cx, cy in (('top', 9.0, 0.9, 0, 10.55), ('bottom', 9.0, 1.3, 0, 0.65), ('left', 0.9, 11.0, -4.05, 5.5), ('right', 0.9, 11.0, 4.05, 5.5)):
        parts.append((f'DC jack {nm_} wall', 'jack', rbox(sx * MM, sy * MM, 5.6 * MM, 0.35 * MM, m(DC_X + cx, top + cy, jf + 3.2))))
    parts.append(('DC jack body', 'jack', rbox(9.0 * MM, 9.6 * MM, 9.6 * MM, 0.8 * MM, m(DC_X, top + 4.8, jf + 9.6))))
    for sgn in (-1, 1):
        parts.append(('DC jack rib', 'jack', rbox(0.6 * MM, 7.0 * MM, 8.0 * MM, 0.25 * MM, m(DC_X + sgn * 4.6, top + 4.2, jf + 9.6))))
    parts.append(('DC jack collar', 'jack', lathe([(0, 4.1 * MM), (0, 4.1 * MM), (-0.5 * MM, 4.1 * MM), (-0.8 * MM, 3.8 * MM), (-0.8 * MM, 3.15 * MM)],
                                                 (0, 0, 1), m(DC_X, top + 6.2, jf + 0.4), 48)))
    parts.append(('DC jack bore', 'dark', lathe([(0, 3.15 * MM), (6.0 * MM, 3.15 * MM), (6.0 * MM, 3.15 * MM), (6.0 * MM, 0)],
                                               (0, 0, 1), m(DC_X, top + 6.2, jf - 0.4), 40)))
    parts.append(('DC jack sleeve', 'nickel_in', lathe([(0, 3.1 * MM), (5.0 * MM, 3.1 * MM)], (0, 0, 1), m(DC_X, top + 6.2, jf + 0.2), 40)))
    parts.append(('DC jack pin', 'nickel', lathe([(0, 0), (0, 0.9 * MM), (0.15 * MM, 1.0 * MM), (4.6 * MM, 1.0 * MM), (4.6 * MM, 1.0 * MM)],
                                                (0, 0, 1), m(DC_X, top + 6.2, jf + 0.9), 24)))

    # -------- big packages, measured on the photo: the top of each shows its own marking
    def bga(name, x, z, s_sub, s_mold, h_mold, sub_mat='substrate'):
        box(f'{name} substrate', sub_mat, s_sub[0], 0.45, s_sub[1], x, z, r=0.15)
        box(name, 'chipside', s_mold[0], h_mold, s_mold[1], x, z, y0=top + 0.45, r=0.35)
    bga('FPGA (U1, Spartan-6)', -4.2, -9.05, (22.8, 23.0), (19.2, 19.2), 1.3)
    bga('USB 3.0 controller (U3, FX3)', -3.05, -47.65, (10.5, 10.5), (9.6, 9.6), 0.75)
    bga('RF transceiver (U300, AD9361)', 0.0, 34.7, (10.2, 10.2), (9.4, 9.4), 0.8)
    box('Flash (U700)', 'chipside', 4.0, 1.5, 5.0, 8.35, -45.4, r=0.15)        # SOIC-8, leads along x
    for f in np.linspace(-1.9, 1.9, 4):
        for sgn in (-1, 1):
            parts.append(('U700 lead', 'tin', rbox(1.1 * MM, 0.2 * MM, 0.42 * MM, 0.05 * MM, m(8.35 + sgn * 2.5, top + 0.25, -45.4 + f))))
    for k, (x, wire) in enumerate(((-8.6, False), (-3.1, True), (5.8, True), (11.4, False))):   # RF baluns / inductors by the AD9361
        box(f'RF inductor {k + 1}', 'ind_wire' if wire else 'chipside', 3.6, 1.9, 4.4, x, 47.3, r=0.3)
    for k, (x, z) in enumerate(((-41.1, -56.2), (-27.5, -56.6), (-41.4, -39.8), (-28.3, -38.8))):   # shielded power inductors
        box(f'Power inductor {k + 1}', 'greyside', 4.6, 2.6, 4.6, x, z, r=0.5)
    # stickers: the serial-number labels, the KC mark and the round "40" label
    for nm, (x0, z0, x1, z1), mat in (('Serial label 31F8029', (-16.7, 10.4, 0.0, 15.4), 'labelside'),
                                      ('Part number label 156229B-01L', (0.6, 10.4, 16.7, 15.4), 'labelside'),
                                      ('Model label USRP B210', (-7.2, 16.3, 8.9, 21.5), 'stickergreen'),
                                      ('KC label', (38.9, 36.5, 45.0, 51.0), 'labelside'),
                                      ('Label 40', (-7.6, -34.4, -1.3, -27.0), 'labelside')):
        box(nm, mat, x1 - x0, 0.08, z1 - z0, (x0 + x1) / 2, (z0 + z1) / 2, r=0.03)

    # -------- connectors and headers, measured on the photo
    # J502: the high-density expansion connector along the left edge
    jx, jz, jw, jl, jh = -42.15, -0.9, 7.8, 25.0, 5.2
    box('J502 body', 'plastic', jw, jh - 1.0, jl, jx, jz, r=0.3, photo=False)
    for sgn in (-1, 1):
        box('J502 wall', 'plastic', 1.6, 1.0, jl, jx + sgn * (jw / 2 - 0.8), jz, y0=top + jh - 1.0, r=0.2, photo=False)
    box('J502 slot floor', 'dark', jw - 3.2, 0.05, jl - 2.0, jx, jz, y0=top + jh - 1.0, r=0, photo=False)
    for i in range(40):
        for sgn in (-1, 1):
            box('J502 contact', 'gold', 0.25, 0.9, 0.22, jx + sgn * 1.2, jz - 9.75 + i * 0.5, y0=top + jh - 1.0, r=0, photo=False)
            box('J502 tail', 'gold', 0.9, 0.12, 0.22, jx + sgn * (jw / 2 + 0.35), jz - 9.75 + i * 0.5, r=0, photo=False)
    # J503: 2 x 7, 2 mm shrouded header (JTAG)
    hx, hz = -27.25, -17.8
    for sx, sz, cx, cz in ((6.9, 0.8, 0, -8.6), (6.9, 0.8, 0, 8.6), (0.8, 18.0, -3.05, 0), (0.8, 7.5, 3.05, -5.25), (0.8, 7.5, 3.05, 5.25)):
        box('J503 shroud', 'plastic', sx, 6.4, sz, hx + cx, hz + cz, r=0.12, photo=False)
    box('J503 shroud below key', 'plastic', 0.8, 2.6, 3.0, hx + 3.05, hz, r=0.08, photo=False)   # the polarising notch
    box('J503 floor', 'plastic', 6.9, 1.2, 18.0, hx, hz, r=0.1, photo=False)
    for i in range(7):
        for j in (-1, 1):
            box('J503 pin', 'gold', 0.5, 4.6, 0.5, hx + j * 1.0, hz - 6.0 + i * 2.0, y0=top + 1.2, r=0.06, photo=False)
    # J504: 2 x 5, 2.54 mm pin header
    px_, pz_ = -26.3, 2.3
    box('J504 body', 'plastic', 5.08, 2.5, 12.7, px_, pz_, r=0.2, photo=False)
    for i in range(5):
        for j in (-1, 1):
            box('J504 pin', 'gold', 0.64, 8.5, 0.64, px_ + j * 1.27, pz_ - 5.08 + i * 2.54, y0=top - 0.2, r=0.08, photo=False)
    # GPSDO round-pin sockets
    PITCH = 2.65
    for z, cx, n in ((-29.2, 34.3, 8), (-51.9, 32.5, 7)):
        sw, sd = n * PITCH, 2.5
        box('GPSDO socket base', 'plastic', sw, 1.9, sd, cx, z, r=0.2, photo=False)
        for wx, wz, ww, wd in ((cx, z - sd / 2 + 0.15, sw, 0.3), (cx, z + sd / 2 - 0.15, sw, 0.3),
                               (cx - sw / 2 + 0.15, z, 0.3, sd), (cx + sw / 2 - 0.15, z, 0.3, sd)):
            box('GPSDO socket wall', 'plastic', ww, 1.1, wd, wx, wz, y0=top + 1.9, r=0.1, photo=False)
        tops = [dict(x=-(n - 1) * PITCH / 2 + k * PITCH, z=0.0, r=0.66, cx=PITCH / 2 - 0.001, cz=sd / 2 - 0.001) for k in range(n)]
        lid = holed_face(sw, sd, top + 3.0, 1, tops, lambda x_, z_: (0.5, 0.5), lambda h: 20)
        lid.p = [[q[0] + cx * MM, q[1], q[2] + z * MM] for q in lid.p]
        parts.append(('GPSDO socket top', 'plastic', lid))
        for k in range(n):
            p0 = cx - (n - 1) * PITCH / 2 + k * PITCH
            cup = lathe([(0, 0.66 * MM), (0, 0.66 * MM), (-0.25 * MM, 0.42 * MM), (-0.25 * MM, 0.42 * MM), (-1.1 * MM, 0.3 * MM)],
                        (0, 1, 0), m(p0, top + 3.02, z), 20)
            cup.n = [[-a for a in nn] for nn in cup.n]
            cup.i = [cup.i[t + o] for t in range(0, len(cup.i), 3) for o in (0, 2, 1)]
            parts.append(('GPSDO socket cup', 'gold', cup))
    # tact switches S700 (by the USB port) and S100 (by the GPSDO): black base, steel cover, blue plunger
    for k, (x, z) in enumerate(((-16.1, -64.2), (27.8, -57.4))):
        nm = f'S{700 if k == 0 else 100}'
        box(f'Button {nm} base', 'jack', 4.6, 0.9, 4.6, x, z, r=0.2, photo=False)
        box(f'Button {nm} cover', 'nickel', 4.8, 0.25, 4.8, x, z, y0=top + 0.9, r=0.12, photo=False)
        parts.append((f'Button {nm} collar', 'nickel', cyl(1.55 * MM, 0.3 * MM, 'y', m(x, top + 1.3, z), seg=32)))
        parts.append((f'Button {nm}', 'button', lathe([(0, 1.2 * MM), (0.75 * MM, 1.2 * MM), (0.85 * MM, 1.1 * MM), (0.9 * MM, 0.8 * MM), (0.92 * MM, 0)],
                                                      (0, 1, 0), m(x, top + 1.15, z), 32)))
        for sx_ in (-1, 1):
            for sz_ in (-1, 1):
                box('Button lead', 'nickel', 0.9, 0.2, 0.7, x + sx_ * 2.75, z + sz_ * 1.9, r=0.05, photo=False)

    # -------- the underside: tantalum capacitors, the regulator, the label; the rest as found on the photo
    for nm, x, z, sx, sz, h in (('C674', -40.8, -31.5, 3.3, 6.2, 2.2), ('C678', -31.7, -34.3, 7.4, 4.4, 2.8),
                                ('C676', -40.8, -46.1, 3.3, 6.2, 2.2), ('C601', -32.2, -69.9, 6.2, 3.3, 2.2)):
        box(f'Tantalum {nm}', 'tantalum', sx, h, sz, x, z, r=0.25, below=True)
    box('Regulator U608', 'chipside', 6.6, 1.7, 3.6, -17.0, -56.2, r=0.15, below=True)
    box('Regulator U608 tab', 'tin', 1.8, 0.3, 3.0, -21.3, -56.2, r=0.05, below=True)
    box('Serial label (underside)', 'labelside', 6.7, 0.08, 17.5, 39.15, 31.95, r=0.03, below=True)
    th = [(ux - 3.75 + k * 2.5, REAR + 12.5, 0.35, 0.7) for k in range(4)] + [(ux - 3.6 + k * 1.8, REAR + 9.5, 0.3, 0.6) for k in range(5)]
    th += [(ux + sgn * 5.9, REAR + 6.1, 0.7, 1.4) for sgn in (-1, 1)]
    th += [(DC_X, REAR + 1.5, 0.8, 1.6), (DC_X, REAR + 7.5, 0.8, 1.6), (DC_X - 4.0, REAR + 4.5, 0.8, 1.6)]
    th += [(34.3 - 3.5 * PITCH + k * PITCH, -29.2, 0.32, 0.75) for k in range(8)] + [(32.5 - 3 * PITCH + k * PITCH, -51.9, 0.32, 0.75) for k in range(7)]
    th += [(hx + j * 1.0, hz - 6.0 + i * 2.0, 0.3, 0.6) for i in range(7) for j in (-1, 1)]
    th += [(px_ + j * 1.27, pz_ - 5.08 + i * 2.54, 0.32, 0.7) for i in range(5) for j in (-1, 1)]
    joints = Mesh()
    for x, z, pr, jr in th:
        joints.merge(lathe([(0, jr * MM), (0, jr * MM), (0.35 * MM, jr * 0.8 * MM), (0.9 * MM, pr * 1.25 * MM),
                            (1.3 * MM, pr * MM), (1.3 * MM, pr * MM), (1.7 * MM, pr * MM), (1.75 * MM, 0)], (0, -1, 0), m(x, 0, z), 16))
    parts.append(('Solder joints', 'solder', joints))

    # -------- small parts found on the photos
    found = json.load(open(os.path.join(PH, 'parts.json')))
    for side in ('top', 'bottom'):
        for f in found[side]:
            nm = ('IC' if f['kind'] == 'ic' else 'Part') + (' (underside)' if side == 'bottom' else '')
            box(nm, side_mat(f['col']), f['sx'], f['h'], f['sz'], f['x'], f['z'], r=0.0, below=side == 'bottom')

    # -------- outward faces of the low parts take the photo
    for lst, side in ((photo_top, 'top'), (photo_bot, 'bottom')):
        merged = {}
        ph_all = Mesh()
        for name, mat, mesh in lst:
            ph, rest = split_photo(mesh, side)
            ph_all.merge(ph)
            merged.setdefault(mat, Mesh()).merge(rest)
        parts.append((f'Part faces ({side}, photographed)', 'pcbtop' if side == 'top' else 'pcbbot', ph_all))
        for mat, mesh in merged.items():
            parts.append((f'Part sides ({side}, {mat})', mat, mesh))

    def img(name, kind):
        if name.endswith('.png'):                  # normal and metal-roughness maps travel as JPEG too
            b = io.BytesIO()
            Image.open(os.path.join(PH, name)).convert('RGB').save(b, 'JPEG', quality=90)
            return b.getvalue(), 'image/jpeg'
        return open(os.path.join(PH, name), 'rb').read(), kind
    images = {'b210_base': img('top.jpg', 'image/jpeg'), 'b210_mr': img('top_mr.png', 'image/png'), 'b210_nrm': img('top_nrm.png', 'image/png'),
              'b210b_base': img('bottom.jpg', 'image/jpeg'), 'b210b_mr': img('bottom_mr.png', 'image/png'), 'b210b_nrm': img('bottom_nrm.png', 'image/png')}
    return [q for q in parts if len(q[2].p)], images


if __name__ == '__main__':
    p, im = b210()
    bm.write_glb(os.path.join(HERE, '..', 'models', 'usrp-b210.glb'), 'USRP B210', p, im)
