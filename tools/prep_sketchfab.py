"""Prepare downloaded Sketchfab GLBs for the device gallery.

    python -I tools/prep_sketchfab.py <folder with <id>.glb>      ->  models/devices/<id>.glb

For each model: textures are re-encoded (JPEG for opaque colour maps, PNG kept only where alpha is used) and
capped at 1024 px; a root node rescales the model to the device's real size (longest side in mm, from SIZES) and
re-centres it on the ground, rotated by OPTS so every phone stands upright with its back towards -Z like the
generated ones. Geometry is left as the author made it. Prints bounds before and after, for checking.
"""
import io
import json
import math
import os
import struct
import sys

import numpy as np
from PIL import Image

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'models', 'devices')
MAXTEX = 1024

# longest real outside dimension in mm (official specs)
SIZES = {
    'iphone-16-pro': 149.6, 'iphone-14-pro': 147.5, 'iphone-14': 146.7, 'samsung-s23-ultra': 163.4,
    'redmi-note-10-pro': 164.0, 'redmi-note-11': 159.87, 'pixel-7a': 152.0,
    'airpods-pro-2': 60.6, 'airtag-2': 31.9,
    'dji-air-3': 326.0, 'dji-avata-2': 212.0, 'dji-neo': 157.0, 'parrot-anafi': 240.0,
    'dji-air-3s': 470.6,
    'samsung-s26-ultra': 163.6, 'samsung-s25-ultra': 162.8, 'samsung-s24-ultra': 162.3,   # Samsung's own models
    'iphone-17': 149.6, 'iphone-17-pro-max': 163.4, 'iphone-18-pro-max': 163.4,   # Apple's AR models                         # DJI's own model, props unfolded: 106 mm tall as specified
}
# per model: rot = degrees about X, Y, Z to stand it upright with its back towards the default camera;
# crop_below = drop triangles lying entirely in this bottom fraction of the height (a scanned table top);
# keep_x = ('lt' | 'gt', f): keep only meshes whose centre is left / right of fraction f of the width (one phone of a pack)
OPTS = {
    'redmi-note-10-pro': dict(rot=[-90, 180, 180]),
    'iphone-14': dict(rot=[0, 180, 0]), 'iphone-14-pro': dict(rot=[0, 180, 0]),
    'samsung-s23-ultra': dict(source='Samsung'),             # now Samsung's own model (was a Sketchfab pack: keep_x)
    'samsung-s26-ultra': dict(source='Samsung'), 'samsung-s25-ultra': dict(source='Samsung'), 'samsung-s24-ultra': dict(source='Samsung'),
    # DJI's own models (from the DJI Store / dji.com 3D viewers, Draco removed): finer textures, nose to -z
    'dji-avata-2': dict(rot=[0, 180, 0], maxtex=2048, source='DJI'),
    'iphone-17': dict(source='Apple', maxtex=2048), 'iphone-17-pro-max': dict(source='Apple', maxtex=2048),
    'iphone-18-pro-max': dict(source='Apple', maxtex=2048),
    'dji-air-3s': dict(maxtex=2048, source='DJI', ao=0.4, albedo=1.5),   # shell map and occlusion darker than the light-grey product
}


def read_glb(path):
    b = open(path, 'rb').read()
    magic, ver, total = struct.unpack_from('<III', b, 0)
    assert magic == 0x46546C67, path
    off, js, binc = 12, None, b''
    while off < total:
        ln, typ = struct.unpack_from('<II', b, off)
        chunk = b[off + 8:off + 8 + ln]
        if typ == 0x4E4F534A:
            js = json.loads(chunk)
        elif typ == 0x004E4942:
            binc = chunk
        off += 8 + ln
    return js, bytearray(binc)


def write_glb(path, js, binc):
    jb = json.dumps(js, separators=(',', ':')).encode()
    jb += b' ' * (-len(jb) % 4)
    binc = bytes(binc) + b'\0' * (-len(binc) % 4)
    out = struct.pack('<III', 0x46546C67, 2, 12 + 8 + len(jb) + 8 + len(binc))
    out += struct.pack('<II', len(jb), 0x4E4F534A) + jb + struct.pack('<II', len(binc), 0x004E4942) + binc
    open(path, 'wb').write(out)
    return len(out)


def mat4(node):
    if 'matrix' in node:
        return np.array(node['matrix'], float).reshape(4, 4).T
    t = np.array(node.get('translation', [0, 0, 0]), float)
    r = node.get('rotation', [0, 0, 0, 1])
    s = np.array(node.get('scale', [1, 1, 1]), float)
    x, y, z, w = r
    R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                  [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                  [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    M = np.eye(4)
    M[:3, :3] = R * s
    M[:3, 3] = t
    return M


def bounds(js):
    """World-space bounds from accessor min/max of every mesh, through the node hierarchy."""
    lo, hi = np.full(3, np.inf), np.full(3, -np.inf)

    def walk(ni, M):
        nonlocal lo, hi
        n = js['nodes'][ni]
        M = M @ mat4(n)
        if 'mesh' in n:
            for p in js['meshes'][n['mesh']]['primitives']:
                a = js['accessors'][p['attributes']['POSITION']]
                if 'min' not in a:
                    continue
                mn, mx = np.array(a['min']), np.array(a['max'])
                for cx in (mn[0], mx[0]):
                    for cy in (mn[1], mx[1]):
                        for cz in (mn[2], mx[2]):
                            q = M @ np.array([cx, cy, cz, 1])
                            lo = np.minimum(lo, q[:3]); hi = np.maximum(hi, q[:3])
        for c in n.get('children', []):
            walk(c, M)

    for r in js['scenes'][js.get('scene', 0)]['nodes']:
        walk(r, np.eye(4))
    return lo, hi


def world_nodes(js):
    """(node index, world matrix) for every node that carries a mesh."""
    out = []

    def walk(ni, M):
        n = js['nodes'][ni]
        M = M @ mat4(n)
        if 'mesh' in n:
            out.append((ni, M))
        for c in n.get('children', []):
            walk(c, M)

    for r in js['scenes'][js.get('scene', 0)]['nodes']:
        walk(r, np.eye(4))
    return out


def keep_meshes(js, lo, hi, side, f):
    xcut = lo[0] + (hi[0] - lo[0]) * f
    for ni, M in world_nodes(js):
        n = js['nodes'][ni]
        cs = []
        for p in js['meshes'][n['mesh']]['primitives']:
            a = js['accessors'][p['attributes']['POSITION']]
            c = (np.array(a['min']) + np.array(a['max'])) / 2
            cs.append((M @ np.append(c, 1))[0])
        cx = float(np.mean(cs))
        if (side == 'lt' and cx > xcut) or (side == 'gt' and cx < xcut):
            del n['mesh']


def read_acc(js, binc, ai):
    a = js['accessors'][ai]
    bv = js['bufferViews'][a['bufferView']]
    dt = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8}[a['componentType']]
    nc = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}[a['type']]
    off = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
    stride = bv.get('byteStride', 0)
    isz = np.dtype(dt).itemsize * nc
    if stride and stride != isz:
        raw = np.frombuffer(bytes(binc), np.uint8)
        rows = np.stack([raw[off + i * stride: off + i * stride + isz] for i in range(a['count'])])
        return rows.view(dt).reshape(a['count'], nc)
    return np.frombuffer(bytes(binc[off:off + a['count'] * isz]), dt).reshape(a['count'], nc)


def crop_below(js, binc, ycut):
    """Remove triangles whose three corners all lie below world height ycut, then drop the vertices nothing uses
    (so viewers do not frame the removed part). Indexed primitives only."""
    def put(arr, ctype, typ, target, minmax=False):
        nonlocal binc
        while len(binc) % 4:
            binc.append(0)
        js['bufferViews'].append({'buffer': 0, 'byteOffset': len(binc), 'byteLength': arr.nbytes, 'target': target})
        binc.extend(arr.tobytes())
        acc = {'bufferView': len(js['bufferViews']) - 1, 'componentType': ctype, 'count': int(arr.shape[0]), 'type': typ}
        if minmax:
            acc['min'] = arr.min(0).tolist(); acc['max'] = arr.max(0).tolist()
        js['accessors'].append(acc)
        return len(js['accessors']) - 1

    types = {1: 'SCALAR', 2: 'VEC2', 3: 'VEC3', 4: 'VEC4'}
    for ni, M in world_nodes(js):
        for p in js['meshes'][js['nodes'][ni]['mesh']]['primitives']:
            if 'indices' not in p:
                continue
            P = read_acc(js, binc, p['attributes']['POSITION']).astype(float)
            Y = (np.c_[P, np.ones(len(P))] @ M.T)[:, 1]
            I = read_acc(js, binc, p['indices']).reshape(-1, 3).astype(np.int64)
            I = I[~(Y[I] < ycut).all(1)]
            if len(I) == 0:
                I = np.zeros((1, 3), np.int64)
            used, inv = np.unique(I.reshape(-1), return_inverse=True)
            for name, ai in list(p['attributes'].items()):
                a = js['accessors'][ai]
                if a['componentType'] != 5126:
                    continue
                data = read_acc(js, binc, ai)[used].astype(np.float32)
                p['attributes'][name] = put(np.ascontiguousarray(data), 5126, types[data.shape[1]], 34962, name == 'POSITION')
            p['indices'] = put(inv.astype(np.uint32), 5125, 'SCALAR', 34963)
    js['buffers'] = [{'byteLength': len(binc)}]
    return compact(js, binc)


def compact(js, binc):
    """Rewrite the binary chunk keeping only bufferViews that some accessor or image still uses."""
    live = {a['bufferView'] for a in js['accessors'] if 'bufferView' in a}
    live |= {im['bufferView'] for im in js.get('images', []) if 'bufferView' in im}
    remap, views, out = {}, [], bytearray()
    for vi, bv in enumerate(js['bufferViews']):
        if vi not in live:
            continue
        o = bv.get('byteOffset', 0)
        data = bytes(binc[o:o + bv['byteLength']])
        while len(out) % 4:
            out.append(0)
        nb = dict(bv); nb['byteOffset'] = len(out)
        out.extend(data)
        remap[vi] = len(views); views.append(nb)
    for a in js['accessors']:
        if 'bufferView' in a:
            a['bufferView'] = remap[a['bufferView']]
    for im in js.get('images', []):
        if 'bufferView' in im:
            im['bufferView'] = remap[im['bufferView']]
    js['bufferViews'] = views
    js['buffers'] = [{'byteLength': len(out)}]
    return out


def rot_matrix(rx, ry, rz):
    a, b, c = map(math.radians, (rx, ry, rz))
    X = np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])
    Y = np.array([[math.cos(b), 0, math.sin(b)], [0, 1, 0], [-math.sin(b), 0, math.cos(b)]])
    Z = np.array([[math.cos(c), -math.sin(c), 0], [math.sin(c), math.cos(c), 0], [0, 0, 1]])
    return Z @ Y @ X


def recompress_images(js, binc, grade=None, maxtex=None, albedo=None):
    maxtex = maxtex or MAXTEX
    base_imgs = {js['textures'][m['pbrMetallicRoughness']['baseColorTexture']['index']]['source']
                 for m in js.get('materials', []) if 'baseColorTexture' in m.get('pbrMetallicRoughness', {})}
    """Re-encode every embedded image; rebuild the binary chunk with the new image bytes."""
    imgs = js.get('images', [])
    if not imgs:
        return binc
    new_data = {}
    for i, im in enumerate(imgs):
        if 'bufferView' not in im:
            continue
        bv = js['bufferViews'][im['bufferView']]
        raw = bytes(binc[bv.get('byteOffset', 0):bv.get('byteOffset', 0) + bv['byteLength']])
        try:
            pic = Image.open(io.BytesIO(raw))
            pic.load()
        except Exception:
            continue
        if grade:                                  # colour correction for scans with a colour cast
            from PIL import ImageEnhance
            alpha = pic.getchannel('A') if pic.mode == 'RGBA' else None
            rgb = ImageEnhance.Brightness(ImageEnhance.Color(pic.convert('RGB')).enhance(grade[0])).enhance(grade[1])
            pic = rgb if alpha is None else Image.merge('RGBA', (*rgb.split(), alpha))
        if albedo and i in base_imgs and pic.mode in ('RGB', 'RGBA', 'L'):   # lighter colour maps only
            from PIL import ImageEnhance
            alpha = pic.getchannel('A') if pic.mode == 'RGBA' else None
            rgb = ImageEnhance.Brightness(pic.convert('RGB')).enhance(albedo)
            pic = rgb if alpha is None else Image.merge('RGBA', (*rgb.split(), alpha))
        if max(pic.size) > maxtex:
            k = maxtex / max(pic.size)
            pic = pic.resize((max(1, round(pic.width * k)), max(1, round(pic.height * k))), Image.LANCZOS)
        has_alpha = pic.mode in ('RGBA', 'LA', 'P') and pic.convert('RGBA').getextrema()[3][0] < 250
        buf = io.BytesIO()
        if has_alpha:
            pic.convert('RGBA').save(buf, 'PNG', optimize=True)
            mime = 'image/png'
        else:
            pic.convert('RGB').save(buf, 'JPEG', quality=86, optimize=True)
            mime = 'image/jpeg'
        if len(buf.getvalue()) < len(raw):
            new_data[im['bufferView']] = buf.getvalue()
            im['mimeType'] = mime
    if not new_data:
        return binc
    # rebuild the buffer: copy every bufferView in order, swapping the replaced ones
    out = bytearray()
    for vi, bv in enumerate(js['bufferViews']):
        data = new_data.get(vi)
        if data is None:
            o = bv.get('byteOffset', 0)
            data = bytes(binc[o:o + bv['byteLength']])
        while len(out) % 4:
            out.append(0)
        bv['byteOffset'] = len(out)
        bv['byteLength'] = len(data)
        out.extend(data)
    js['buffers'] = [{'byteLength': len(out)}]
    return out


def process(src, key):
    js, binc = read_glb(src)
    lo, hi = bounds(js)
    size = hi - lo
    o = OPTS.get(key, {})
    if 'keep_x' in o:
        keep_meshes(js, lo, hi, *o['keep_x'])
    if 'crop_below' in o:
        binc = crop_below(js, binc, lo[1] + (hi[1] - lo[1]) * o['crop_below'])
    lo, hi = bounds(js)
    size = hi - lo
    rx, ry, rz = o.get('rot', [0, 0, 0])
    R = rot_matrix(rx, ry, rz)
    corners = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]) @ R.T
    rlo, rhi = corners.min(0), corners.max(0)
    s = SIZES[key] / 1000.0 / float((rhi - rlo).max())
    centre = (rlo + rhi) / 2
    t = -np.array([centre[0], rlo[1], centre[2]]) * s
    M = np.eye(4)
    M[:3, :3] = R * s
    M[:3, 3] = t
    # wrap the scene roots under one normalising node
    scene = js['scenes'][js.get('scene', 0)]
    js['nodes'].append({'name': 'F459 normalise', 'matrix': M.T.reshape(-1).tolist(), 'children': scene['nodes']})
    scene['nodes'] = [len(js['nodes']) - 1]
    binc = recompress_images(js, binc, o.get('grade'), o.get('maxtex'), o.get('albedo'))
    if 'ao' in o:                                  # weaker baked occlusion
        for mt in js.get('materials', []):
            if 'occlusionTexture' in mt:
                mt['occlusionTexture']['strength'] = o['ao']
    js.setdefault('asset', {})['extras'] = {'source': o.get('source', 'Sketchfab'), 'note': 'normalised and textures re-encoded by tools/prep_sketchfab.py'}
    n = write_glb(os.path.join(OUT, key + '.glb'), js, binc)
    lo2, hi2 = bounds(js)
    print(f'{key:20s} {os.path.getsize(src) / 1e6:6.1f} MB -> {n / 1e6:5.1f} MB   raw size {np.round(size, 3)}   '
          f'out (m) {np.round(hi2 - lo2, 4)}  y0 {lo2[1]:.4f}')


if __name__ == '__main__':
    folder = sys.argv[1]
    only = sys.argv[2:]
    for f in sorted(os.listdir(folder)):
        k = f[:-4]
        if f.endswith('.glb') and k in SIZES and (not only or k in only):
            process(os.path.join(folder, f), k)
