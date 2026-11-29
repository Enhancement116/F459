"""Bake a sun's cast shadow into each device model, and write the matching sky (an HDR with that sun in it).

    python -I tools/bake_shadow.py [ids...]        ->  models/devices/<id>.glb (shadow added), models/sun-<az>.hdr

model-viewer's own ground shadow always falls straight down. A sun low in the sky throws a long shadow to one side,
sharp where the part touches the ground and softer the higher the part that casts it. Here every triangle of the
model is projected along the sun's direction onto the ground, in height bands, each band blurred by the penumbra
of a sun 1.2 degrees across at that height, plus a little contact occlusion under the parts that touch. The result
is an unlit, alpha-blended plane under the model (node 'Baked shadow'). Running it again replaces the old one.

The sun sits to the upper left of each card's camera (camera-orbit in tools/devices-3d.html), 50 degrees high, so
the shadow runs away behind and to the right. models/sun-<az>.hdr is the sky for that sun direction: soft neutral
sky, grey ground, a bright sun disc; the card uses it as environment-image, so the lit side of the model faces the
same sun that casts the shadow.
"""
import io
import json
import math
import os
import re
import struct
import sys

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import prep_sketchfab as ps                     # noqa: E402  GLB read / write, node matrices

DEV = os.path.join(HERE, '..', 'models', 'devices')
HTML = os.path.join(HERE, 'devices-3d.html')
ELEV = 50.0                                     # sun elevation, degrees
SUN_SIZE = 1.2                                  # apparent diameter, degrees (a little larger than the real sun: softer)
RES = 1024                                      # shadow texture, longest side


def sun_dir(theta_deg):
    """unit vector towards the sun for a camera at azimuth theta (model-viewer camera-orbit theta)."""
    t = math.radians(theta_deg)
    cam = np.array([math.sin(t), 0, math.cos(t)])
    right = np.array([math.cos(t), 0, -math.sin(t)])
    h = 0.25 * cam - 1.0 * right
    h /= np.linalg.norm(h)
    e = math.radians(ELEV)
    return np.array([h[0] * math.cos(e), math.sin(e), h[2] * math.cos(e)])


def accessor(js, binc, i):
    a = js['accessors'][i]
    v = js['bufferViews'][a['bufferView']]
    nc = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}[a['type']]
    dt = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8}[a['componentType']]
    off = v.get('byteOffset', 0) + a.get('byteOffset', 0)
    item = np.dtype(dt).itemsize * nc
    stride = v.get('byteStride', item)
    raw = np.frombuffer(bytes(binc[off:off + stride * (a['count'] - 1) + item]), np.uint8)
    if stride == item:
        return raw.view(dt).reshape(a['count'], nc)
    rows = np.lib.stride_tricks.as_strided(raw, (a['count'], item), (stride, 1))
    return rows.copy().view(dt).reshape(a['count'], nc)


def triangles(js, binc):
    out = []

    def walk(ni, M):
        nd = js['nodes'][ni]
        if nd.get('name') == 'Baked shadow':
            return
        M = M @ ps.mat4(nd)
        if 'mesh' in nd:
            for p in js['meshes'][nd['mesh']]['primitives']:
                if p.get('mode', 4) != 4:
                    continue
                P = accessor(js, binc, p['attributes']['POSITION']).astype(float)
                P = (np.c_[P, np.ones(len(P))] @ M.T)[:, :3]
                I = accessor(js, binc, p['indices']).ravel() if 'indices' in p else np.arange(len(P))
                out.append(P[I.reshape(-1, 3)])
        for c in nd.get('children', []):
            walk(c, M)
    for r in js['scenes'][js.get('scene', 0)]['nodes']:
        walk(r, np.eye(4))
    return np.concatenate(out)


def strip(js, binc):
    """remove a shadow baked earlier (it was appended last; extras record what to pop)."""
    rec = js.get('asset', {}).get('extras', {}).pop('baked_shadow', None)
    if not rec:
        return binc
    for key, n in rec['counts'].items():
        del js[key][len(js[key]) - n:]
        if not js[key]:
            del js[key]
    for sc in js['scenes']:
        sc['nodes'] = [n for n in sc['nodes'] if n < len(js['nodes'])]
    if rec.get('added_unlit'):
        js['extensionsUsed'].remove('KHR_materials_unlit')
        if not js['extensionsUsed']:
            del js['extensionsUsed']
    js['buffers'][0]['byteLength'] = rec['bin_len']
    return binc[:rec['bin_len']]


def fill(m, pts):
    """union of triangles (fillPoly with many overlapping polygons cancels where they overlap)"""
    for t in pts:
        cv2.fillConvexPoly(m, t, 255, lineType=cv2.LINE_AA, shift=3)


def bake(path, theta):
    js, binc = ps.read_glb(path)
    binc = strip(js, binc)
    tri = triangles(js, binc)
    s = sun_dir(theta)
    y0 = tri[..., 1].min()
    H = tri[..., 1].max() - y0
    t = (tri[..., 1] - y0) / s[1]                # project along -s onto y = y0
    G = tri - t[..., None] * s[None, None, :]
    span = np.r_[G[..., 0].ravel(), tri[..., 0].ravel()], np.r_[G[..., 2].ravel(), tri[..., 2].ravel()]
    size = max(np.ptp(span[0]), np.ptp(span[1]))
    pad = 0.12 * size
    x0, x1 = span[0].min() - pad, span[0].max() + pad
    z0, z1 = span[1].min() - pad, span[1].max() + pad
    px = max(x1 - x0, z1 - z0) / RES
    w, h = int(math.ceil((x1 - x0) / px)), int(math.ceil((z1 - z0) / px))
    toimg = lambda X, Z: np.stack([(X - x0) / px, (Z - z0) / px], -1)
    hmean = tri[..., 1].mean(1) - y0
    shadow = np.zeros((h, w), np.float32)
    edges = np.array([0, 0.03, 0.1, 0.22, 0.4, 0.65, 1.0001]) * H
    for b in range(len(edges) - 1):
        sel = (hmean >= edges[b]) & (hmean < edges[b + 1])
        if not sel.any():
            continue
        m = np.zeros((h, w), np.uint8)
        pts = np.round(toimg(G[sel][..., 0], G[sel][..., 2]) * 8).astype(np.int32)
        fill(m, pts)
        hb = (edges[b] + edges[b + 1]) / 2
        sig = max(0.6, hb / s[1] * math.tan(math.radians(SUN_SIZE / 2)) / px)
        shadow = np.maximum(shadow, cv2.GaussianBlur(m.astype(np.float32) / 255, (0, 0), sig))
    low = tri[..., 1].min(1) - y0 < 0.02 * H     # contact occlusion right under what touches the ground
    m = np.zeros((h, w), np.uint8)
    pts = np.round(toimg(tri[low][..., 0], tri[low][..., 2]) * 8).astype(np.int32)
    fill(m, pts)
    ao = cv2.GaussianBlur(m.astype(np.float32) / 255, (0, 0), max(1.0, 0.035 * H / px))
    alpha = np.clip(0.68 * shadow + 0.45 * ao, 0, 0.88)
    fade = np.minimum.outer(np.minimum(np.arange(h), h - 1 - np.arange(h)), np.minimum(np.arange(w), w - 1 - np.arange(w)))
    alpha *= np.clip(fade / (0.06 * RES), 0, 1)
    la = np.dstack([np.zeros_like(alpha), alpha]) * 255
    ok, png = cv2.imencode('.png', np.dstack([np.zeros((h, w, 3), np.uint8), la[..., 1].astype(np.uint8)]))

    # ---- append: image, texture, material, mesh, node
    counts = {}

    def push(key, item):
        js.setdefault(key, []).append(item)
        counts[key] = counts.get(key, 0) + 1
        return len(js[key]) - 1
    bin_len = len(binc)

    def view(data, target=None):
        while len(binc) % 4:
            binc.append(0)
        v = {'buffer': 0, 'byteOffset': len(binc), 'byteLength': len(data)}
        if target:
            v['target'] = target
        binc.extend(data)
        return push('bufferViews', v)
    yy = y0 + 0.0004 * H
    P = np.array([[x0, yy, z0], [x1, yy, z0], [x1, yy, z1], [x0, yy, z1]], np.float32)
    N = np.tile(np.float32([0, 1, 0]), (4, 1))
    UV = np.float32([[0, 0], [1, 0], [1, 1], [0, 1]])
    I = np.uint16([0, 2, 1, 0, 3, 2])
    ap = push('accessors', {'bufferView': view(P.tobytes(), 34962), 'componentType': 5126, 'count': 4, 'type': 'VEC3',
                            'min': P.min(0).tolist(), 'max': P.max(0).tolist()})
    an = push('accessors', {'bufferView': view(N.tobytes(), 34962), 'componentType': 5126, 'count': 4, 'type': 'VEC3'})
    au = push('accessors', {'bufferView': view(UV.tobytes(), 34962), 'componentType': 5126, 'count': 4, 'type': 'VEC2'})
    ai = push('accessors', {'bufferView': view(I.tobytes(), 34963), 'componentType': 5123, 'count': 6, 'type': 'SCALAR'})
    im = push('images', {'name': 'baked shadow', 'bufferView': view(png.tobytes()), 'mimeType': 'image/png'})
    sm = push('samplers', {'magFilter': 9729, 'minFilter': 9729, 'wrapS': 33071, 'wrapT': 33071})
    tx = push('textures', {'source': im, 'sampler': sm})
    mt = push('materials', {'name': 'Baked shadow', 'alphaMode': 'BLEND',
                            'pbrMetallicRoughness': {'baseColorFactor': [0, 0, 0, 1], 'baseColorTexture': {'index': tx},
                                                     'metallicFactor': 0, 'roughnessFactor': 1},
                            'extensions': {'KHR_materials_unlit': {}}})
    me = push('meshes', {'name': 'Baked shadow', 'primitives': [{'attributes': {'POSITION': ap, 'NORMAL': an, 'TEXCOORD_0': au},
                                                                 'indices': ai, 'material': mt}]})
    nd = push('nodes', {'name': 'Baked shadow', 'mesh': me})
    js['scenes'][js.get('scene', 0)]['nodes'].append(nd)
    added = 'KHR_materials_unlit' not in js.get('extensionsUsed', [])
    if added:
        js.setdefault('extensionsUsed', []).append('KHR_materials_unlit')
    while len(binc) % 4:
        binc.append(0)
    js['buffers'][0]['byteLength'] = len(binc)
    js.setdefault('asset', {}).setdefault('extras', {})['baked_shadow'] = {'bin_len': bin_len, 'counts': counts, 'added_unlit': added,
                                                                           'sun_theta': theta, 'elevation': ELEV}
    n = ps.write_glb(path, js, binc)
    print(f'{os.path.basename(path):24s} sun for camera {theta:5.1f} deg   shadow {w} x {h} px   {n / 1e6:.1f} MB')


def write_hdr(path, theta, w=512, h=256):
    """equirectangular sky, RGBE, in three.js's equirect convention."""
    s = sun_dir(theta)
    u = (np.arange(w) + 0.5) / w
    v = (np.arange(h) + 0.5) / h
    U, V = np.meshgrid(u, v)
    phi = (U - 0.5) * 2 * math.pi               # three.js equirectUv: u = atan2(z, x) / 2pi + 0.5,
    lat = (0.5 - V) * math.pi                   # v = asin(y) / pi + 0.5, first scanline = up (flipY)
    D = np.dstack([np.cos(lat) * np.cos(phi), np.sin(lat), np.cos(lat) * np.sin(phi)])
    up = np.clip(D[..., 1], -1, 1)
    sky = np.where(up[..., None] > 0,
                   np.array([0.82, 0.86, 0.92]) * (0.55 + 0.45 * np.clip(up, 0, 1)[..., None] ** 0.6),
                   np.array([0.36, 0.35, 0.34]) * (0.75 + 0.25 * (1 + up[..., None])))
    cosang = (D * s[None, None, :]).sum(-1)
    ang = np.degrees(np.arccos(np.clip(cosang, -1, 1)))
    sun = (ang < SUN_SIZE * 1.6) * 1.0
    glow = np.exp(-(ang / 12) ** 2) * 0.6
    img = sky + (sun * 2600 + glow)[..., None] * np.array([1.0, 0.96, 0.88])
    img = img.astype(np.float32)
    mx = img.max(-1)
    e = np.where(mx > 1e-32, np.floor(np.log2(np.maximum(mx, 1e-32))) + 1, 0)
    sc = np.where(mx > 1e-32, 256.0 / np.exp2(e), 0)
    rgbe = np.dstack([np.clip(img * sc[..., None], 0, 255), np.where(mx > 1e-32, e + 128, 0)]).astype(np.uint8)
    with open(path, 'wb') as f:
        f.write(b'#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n' + f'-Y {h} +X {w}\n'.encode())
        f.write(rgbe.tobytes())


def card_thetas():
    s = open(HTML, encoding='utf-8').read()
    out = {}
    for m_ in re.finditer(r'src="\.\./models/devices/([a-z0-9-]+)\.glb(?:\?v=[0-9a-f]+)?"[^>]*?camera-orbit="([-\d.]+)deg', s):
        out[m_.group(1)] = float(m_.group(2))
    return out


def main():
    th = card_thetas()
    ids = sys.argv[1:] or sorted(th)
    for k in ids:
        bake(os.path.join(DEV, f'{k}.glb'), th[k])
    for t in sorted(set(th[k] for k in ids)):
        write_hdr(os.path.join(DEV, '..', f'sun-{int(t)}.hdr'), t)


if __name__ == '__main__':
    main()
