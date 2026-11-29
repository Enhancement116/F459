"""The lab's printed Yagi-Uda antenna, rebuilt from its two photos (tools/yagi_photo/).

    python -I tools/build_yagi.py        ->  models/yagi-printed.glb

Board: FR4, 1.6 mm, 320 mm long, 184 mm wide at the feed edge and 72 mm at the tip (the HFSS design); the sides
run straight up to 137.5 mm from the feed edge (179.6 mm across there), measured on both photos, then taper. Each face carries its own photo, rectified to that outline from the board's four outer
corners (CORNERS); copper is picked out of the photo for the metal / roughness and normal maps, so the ground,
feed line and the sixteen arms are the board's own. The end-launch SMA on the feed edge is modelled.
Same orientation as before: x across the board, the top face (feed line side) up (+Y), the beam along -Z.
"""
import io
import math
import os
import sys

import cv2
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_models as bm                                    # noqa: E402
from build_models import MM, Mesh, rbox, ellipsoid, sma_front, _quad_idx   # noqa: E402

PH = os.path.join(HERE, 'yagi_photo')
LEN, WF, WT, YT, T = 320.0, 184.0, 72.0, 137.5, 1.6         # mm; the taper starts 137.5 mm up (measured on both photos)
WY = 179.6                                                   # width where the taper starts (measured)
S = 5                                                        # texture px per mm
TW, TH = int(WF * S), int(LEN * S)

# outer corners on the photos: feed-edge left / right, tip left / right (as photographed, tip up)
CORNERS = {'top': dict(fl=(165, 1176), fr=(836, 1150), tl=(329, 92), tr=(600, 74)),
           'bottom': dict(fl=(186, 1172), fr=(890, 1115), tl=(350, 40), tr=(624, 21))}

OUTLINE = [(-WF / 2, 0), (WF / 2, 0), (WY / 2, YT), (WT / 2, LEN), (-WT / 2, LEN), (-WY / 2, YT)]

bm.MATS.update({
    'yagitop': dict(c='#ffffff', m=1.0, r=1.0, tex='y_top', mr='y_top_mr', nrm='y_top_nrm', spec=0.5),
    'yagibot': dict(c='#ffffff', m=1.0, r=1.0, tex='y_bot', mr='y_bot_mr', nrm='y_bot_nrm', spec=0.5),
    'fr4edge': dict(c='#bfb36e', m=0.0, r=0.7),
})


def tex_px(side, x, y):
    """board mm -> texture pixel. Both textures have the tip at row 0; the top one has x = -92 at column 0, the
    bottom one (seen from underneath) x = +92 at column 0."""
    col = (x + WF / 2) * S if side == 'top' else (WF / 2 - x) * S
    return col, (LEN - y) * S


def rectify(side):
    c = CORNERS[side]
    src = np.float32([c['fl'], c['fr'], c['tr'], c['tl']])
    if side == 'top':
        mm = [(-WF / 2, 0), (WF / 2, 0), (WT / 2, LEN), (-WT / 2, LEN)]
    else:                                            # flipped over left-right: photo left is +x
        mm = [(WF / 2, 0), (-WF / 2, 0), (-WT / 2, LEN), (WT / 2, LEN)]
    dst = np.float32([tex_px(side, x, y) for x, y in mm])
    im = cv2.imread(os.path.join(PH, f'photo_{side}.webp'))
    M = cv2.getPerspectiveTransform(src, dst)
    return cv2.warpPerspective(im, M, (TW, TH), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE), M


def maps(bgr):
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV).astype(np.float32)
    h, s_, v = hsv[..., 0] * 2, hsv[..., 1] / 255, hsv[..., 2] / 255
    copper = ((h < 35) | (h > 290)) & (s_ > 0.08) & (v > 0.18)          # bare copper: red-brown, pale where tarnished
    copper = cv2.morphologyEx(copper.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    copper = cv2.morphologyEx(copper, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    cs, _ = cv2.findContours(copper, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    copper = np.zeros_like(copper)                   # every copper shape filled solid: stains are copper too
    cv2.drawContours(copper, [c for c in cs if cv2.contourArea(c) > 40], -1, 1, thickness=cv2.FILLED)
    copper = copper.astype(np.float32)
    cu = cv2.GaussianBlur(copper, (0, 0), 0.8)
    mr = np.zeros(bgr.shape, np.uint8)               # cv2 order B G R: B = metal, G = roughness
    mr[..., 0] = (cu * 150).astype(np.uint8)                          # tarnished copper: partly metallic
    mr[..., 1] = ((0.55 * (1 - cu) + 0.45 * cu) * 255).astype(np.uint8)
    height = cv2.GaussianBlur(copper, (0, 0), 1.0)
    lum = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255
    height += 0.25 * (lum - cv2.GaussianBlur(lum, (0, 0), 3)) * (1 - cu)  # the glass weave (not the copper's stains)
    gx = cv2.Sobel(height, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(height, cv2.CV_32F, 0, 1, ksize=3)
    n = np.dstack([-gx * 0.6, -gy * 0.6, np.ones_like(gx)])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    nrm = ((n * 0.5 + 0.5) * 255).astype(np.uint8)[..., ::-1]           # RGB -> BGR for cv2
    return mr, nrm


def jpg(a):
    return cv2.imencode('.jpg', a, [cv2.IMWRITE_JPEG_QUALITY, 88])[1].tobytes(), 'image/jpeg'


def yagi():
    parts, images = [], {}
    for side, key in (('top', 'y_top'), ('bottom', 'y_bot')):
        col, M = rectify(side)
        # check: where the photo's taper starts (from the outline found on it) lands on the board
        mr, nrm = maps(col)
        cv2.imwrite(os.path.join(PH, f'{side}.jpg'), col, [cv2.IMWRITE_JPEG_QUALITY, 90])
        images[key], images[key + '_mr'], images[key + '_nrm'] = jpg(col), jpg(mr), jpg(nrm)

    top, bot = T / 2, -T / 2
    P = lambda x, h, y: [x * MM, h * MM, -y * MM]

    def face(h, up, side):
        m = Mesh()
        c = (0.0, LEN * 0.45)
        uv = lambda x, y: [tex_px(side, x, y)[0] / TW, tex_px(side, x, y)[1] / TH]
        for (xa, ya), (xb, yb) in zip(OUTLINE, OUTLINE[1:] + OUTLINE[:1]):
            q = [P(*c[:1], h, c[1]), P(xa, h, ya), P(xb, h, yb), P(xb, h, yb)]
            m.add(q, [(0, up, 0)] * 4, _quad_idx(q, (0, up, 0)), [uv(*c), uv(xa, ya), uv(xb, yb), uv(xb, yb)])
        return m
    parts.append(('Board top', 'yagitop', face(top, 1, 'top')))
    parts.append(('Board bottom', 'yagibot', face(bot, -1, 'bottom')))
    edge = Mesh()
    for (xa, ya), (xb, yb) in zip(OUTLINE, OUTLINE[1:] + OUTLINE[:1]):
        nx, ny = yb - ya, -(xb - xa)
        ln = math.hypot(nx, ny)
        nn = (nx / ln, 0, -ny / ln)
        q = [P(xa, bot, ya), P(xb, bot, yb), P(xb, top, yb), P(xa, top, ya)]
        edge.merge(Mesh().add(q, [nn] * 4, _quad_idx(q, nn)))
    parts.append(('Board edge', 'fr4edge', edge))

    # -------- end-launch SMA on the feed edge, centred as on the photos; pin on the feed line, legs on both faces
    m = lambda x, y, z: [x * MM, y * MM, z * MM]
    sx = 0.0
    parts.append(('SMA body', 'gold', rbox(9.5 * MM, 9.5 * MM, 2.0 * MM, 0.3 * MM, m(sx, 0, 1.0))))
    parts.append(('SMA collar', 'gold', rbox(6.4 * MM, 6.4 * MM, 1.6 * MM, 0.3 * MM, m(sx, 0, 2.8))))
    sma_front(m(sx, 0, 5.2), (0, 0, 1), parts, 'SMA')
    for sgn in (-1, 1):
        for lx in (-2.8, 2.8):
            parts.append(('SMA leg', 'gold', rbox(1.2 * MM, 0.6 * MM, 5.0 * MM, 0.1 * MM, m(sx + lx, sgn * (T / 2 + 0.3), -2.5))))
            parts.append(('SMA leg solder', 'solder', ellipsoid(1.4 * MM, 0.5 * MM, 3.4 * MM, m(sx + lx, sgn * (T / 2 + 0.3), -2.8), 12)))
    parts.append(('SMA pin', 'gold', rbox(1.0 * MM, 0.35 * MM, 5.0 * MM, 0.15 * MM, m(sx, top + 0.2, -2.5))))
    parts.append(('SMA pin solder', 'solder', ellipsoid(1.6 * MM, 0.6 * MM, 3.4 * MM, m(sx, top + 0.3, -3.0), 12)))
    return parts, images


if __name__ == '__main__':
    p, im = yagi()
    bm.write_glb(os.path.join(HERE, '..', 'models', 'yagi-printed.glb'), 'Printed Yagi-Uda', p, im)
