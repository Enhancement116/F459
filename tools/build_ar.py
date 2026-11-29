"""AR files of the USRP B210 (and, with the argument yagi, of the printed Yagi-Uda: models/ar/yagi-top.*) for phones: models/ar/b210-<pose>.glb (Android Scene Viewer) and .usdz (iPhone / iPad AR Quick Look).

    USDCORE=<folder with pxr> python -I tools/build_ar.py

Each pose is the board re-centred: its middle over the origin and its lowest point on the floor (y = 0), so AR places it
right under the phone's aiming point at true size (metres, 1:1).
  top      lying flat, component side up (as it sits on a desk)
  bottom   lying flat, turned over: the solder side up
  upright  standing on its rear edge, component side facing the viewer
  showcase hovering 5 cm above the surface, tilted 25 deg toward the viewer, turning once every 10 s (animated)
The .glb is the site model with the pose on its root node (meshes untouched); the .usdz carries the same meshes merged by
material, with UsdPreviewSurface materials (base colour / texture, metal, roughness, normal map).
Needs Pixar's USD (pip package usd-core; pass its folder in USDCORE if it is not on the path).
"""
import json
import math
import os
import shutil
import struct
import sys
import tempfile

import numpy as np

if os.environ.get('USDCORE'):
    sys.path.insert(0, os.environ['USDCORE'])
from pxr import Gf, Sdf, Usd, UsdGeom, UsdShade, UsdUtils, Vt  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'models', 'usrp-b210.glb')
OUT = os.path.join(ROOT, 'models', 'ar')
CT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NC = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}


def rot_x(deg):
    a = math.radians(deg)
    return np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])


POSES = {'top': rot_x(0), 'bottom': rot_x(180), 'upright': rot_x(-90)}


def read_glb(path):
    b = open(path, 'rb').read()
    n = struct.unpack_from('<I', b, 12)[0]
    j = json.loads(b[20:20 + n])
    off = 20 + n
    bn = struct.unpack_from('<I', b, off)[0]
    return j, b[off + 8:off + 8 + bn]


def accessor(j, bin_, i):
    a = j['accessors'][i]
    v = j['bufferViews'][a['bufferView']]
    dt = np.dtype(CT[a['componentType']])
    nc = NC[a['type']]
    start = v.get('byteOffset', 0) + a.get('byteOffset', 0)
    stride = v.get('byteStride', 0) or dt.itemsize * nc
    raw = np.frombuffer(bin_, dtype=np.uint8, count=stride * (a['count'] - 1) + dt.itemsize * nc, offset=start)
    out = np.lib.stride_tricks.as_strided(raw, shape=(a['count'], dt.itemsize * nc), strides=(stride, 1))
    return np.frombuffer(out.copy().tobytes(), dtype=dt).reshape(a['count'], nc) if nc > 1 else np.frombuffer(out.copy().tobytes(), dtype=dt)


def bounds(j, R):
    """the posed model's (min, max): every POSITION accessor's box corners, rotated"""
    lo, hi = np.full(3, np.inf), np.full(3, -np.inf)
    for m in j['meshes']:
        for p in m['primitives']:
            a = j['accessors'][p['attributes']['POSITION']]
            mn, mx = np.array(a['min']), np.array(a['max'])
            for c in range(8):
                q = R @ np.where([(c >> k) & 1 for k in range(3)], mx, mn)
                lo, hi = np.minimum(lo, q), np.maximum(hi, q)
    return lo, hi


def pose_offset(j, R):
    lo, hi = bounds(j, R)
    return np.array([-(lo[0] + hi[0]) / 2, -lo[1], -(lo[2] + hi[2]) / 2])


def quat(R):
    w = math.sqrt(max(0.0, 1 + R[0, 0] + R[1, 1] + R[2, 2])) / 2
    if w > 1e-6:
        return [(R[2, 1] - R[1, 2]) / (4 * w), (R[0, 2] - R[2, 0]) / (4 * w), (R[1, 0] - R[0, 1]) / (4 * w), w]
    return [1.0, 0.0, 0.0, 0.0] if R[0, 0] > 0 else [0.0, 1.0, 0.0, 0.0]


def write_glb(path, j, bin_, R, t, spin=None):
    j = json.loads(json.dumps(j))
    root = j['scenes'][0]['nodes'][0]
    nd = j['nodes'][root]
    nd['rotation'] = [round(v, 9) for v in quat(R)]
    nd['translation'] = [round(float(v), 9) for v in t]
    if spin:                                   # a turntable node around the vertical axis, animated, looping
        bin_ = bin_ + bytes(-len(bin_) % 4)
        times = np.array([spin * k / 4 for k in range(5)], np.float32)
        quats = np.array([[0, math.sin(math.radians(90 * k) / 2), 0, math.cos(math.radians(90 * k) / 2)] for k in range(5)], np.float32)
        views = []
        for arr in (times, quats):
            views.append(len(j['bufferViews']))
            j['bufferViews'].append({'buffer': 0, 'byteOffset': len(bin_), 'byteLength': arr.nbytes})
            bin_ += arr.tobytes()
        j['buffers'][0]['byteLength'] = len(bin_)
        ai = len(j['accessors'])
        j['accessors'] += [{'bufferView': views[0], 'componentType': 5126, 'count': 5, 'type': 'SCALAR', 'min': [0.0], 'max': [float(spin)]},
                           {'bufferView': views[1], 'componentType': 5126, 'count': 5, 'type': 'VEC4'}]
        spin_node = len(j['nodes'])
        j['nodes'].append({'name': 'Turntable', 'children': [root]})
        j['scenes'][0]['nodes'] = [spin_node]
        j['animations'] = [{'name': 'spin', 'samplers': [{'input': ai, 'output': ai + 1, 'interpolation': 'LINEAR'}],
                            'channels': [{'sampler': 0, 'target': {'node': spin_node, 'path': 'rotation'}}]}]
    js = json.dumps(j, separators=(',', ':')).encode()
    js += b' ' * (-len(js) % 4)
    bb = bin_ + b'\0' * (-len(bin_) % 4)
    body = struct.pack('<II', len(js), 0x4E4F534A) + js + struct.pack('<II', len(bb), 0x004E4942) + bb
    open(path, 'wb').write(struct.pack('<III', 0x46546C67, 2, 12 + len(body)) + body)


def write_usdz(path, j, bin_, R, t, spin=None, prim='B210'):
    tmp = tempfile.mkdtemp()
    try:
        tex_files = {}
        for ti, tx in enumerate(j.get('textures', [])):
            im = j['images'][tx['source']]
            v = j['bufferViews'][im['bufferView']]
            ext = '.png' if im.get('mimeType') == 'image/png' else '.jpg'
            name = f'tex{ti}{ext}'
            open(os.path.join(tmp, name), 'wb').write(bin_[v.get('byteOffset', 0):v.get('byteOffset', 0) + v['byteLength']])
            tex_files[ti] = name
        usda = os.path.join(tmp, prim.lower() + '.usdc')
        st = Usd.Stage.CreateNew(usda)
        UsdGeom.SetStageUpAxis(st, UsdGeom.Tokens.y)
        UsdGeom.SetStageMetersPerUnit(st, 1.0)
        root = UsdGeom.Xform.Define(st, '/' + prim)
        st.SetDefaultPrim(root.GetPrim())
        if spin:                                   # turntable: AR Quick Look plays and loops it
            fps = 30
            st.SetTimeCodesPerSecond(fps); st.SetFramesPerSecond(fps)
            st.SetStartTimeCode(0); st.SetEndTimeCode(spin * fps)
            op = root.AddRotateYOp()
            op.Set(0.0, 0); op.Set(360.0, spin * fps)
        UsdGeom.Scope.Define(st, f'/{prim}/Looks')

        mats = []
        for mi, m in enumerate(j['materials']):
            mp = f'/{prim}/Looks/m{mi}'
            mat = UsdShade.Material.Define(st, mp)
            sh = UsdShade.Shader.Define(st, mp + '/pbr')
            sh.CreateIdAttr('UsdPreviewSurface')
            pbr = m.get('pbrMetallicRoughness', {})
            bc = pbr.get('baseColorFactor', [1, 1, 1, 1])
            sh.CreateInput('metallic', Sdf.ValueTypeNames.Float).Set(float(pbr.get('metallicFactor', 1.0)))
            sh.CreateInput('roughness', Sdf.ValueTypeNames.Float).Set(float(pbr.get('roughnessFactor', 1.0)))
            if bc[3] < 1 and m.get('alphaMode') == 'BLEND':
                sh.CreateInput('opacity', Sdf.ValueTypeNames.Float).Set(float(bc[3]))
            uses_st = False

            def tex(slot, ti, srgb, scale=None, bias=None):
                nonlocal uses_st
                uses_st = True
                ts = UsdShade.Shader.Define(st, f'{mp}/{slot}')
                ts.CreateIdAttr('UsdUVTexture')
                ts.CreateInput('file', Sdf.ValueTypeNames.Asset).Set(tex_files[ti])
                ts.CreateInput('sourceColorSpace', Sdf.ValueTypeNames.Token).Set('sRGB' if srgb else 'raw')
                ts.CreateInput('wrapS', Sdf.ValueTypeNames.Token).Set('clamp')
                ts.CreateInput('wrapT', Sdf.ValueTypeNames.Token).Set('clamp')
                if scale:
                    ts.CreateInput('scale', Sdf.ValueTypeNames.Float4).Set(Gf.Vec4f(*scale))
                    ts.CreateInput('bias', Sdf.ValueTypeNames.Float4).Set(Gf.Vec4f(*bias))
                ts.CreateInput('st', Sdf.ValueTypeNames.Float2).ConnectToSource(reader.ConnectableAPI(), 'result')
                return ts

            reader = UsdShade.Shader.Define(st, mp + '/st')
            reader.CreateIdAttr('UsdPrimvarReader_float2')
            reader.CreateInput('varname', Sdf.ValueTypeNames.Token).Set('st')
            if 'baseColorTexture' in pbr:
                ts = tex('base', pbr['baseColorTexture']['index'], True, [bc[0], bc[1], bc[2], 1.0], [0, 0, 0, 0])
                sh.CreateInput('diffuseColor', Sdf.ValueTypeNames.Color3f).ConnectToSource(ts.ConnectableAPI(), 'rgb')
            else:
                sh.CreateInput('diffuseColor', Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(*[float(c) ** (1 / 2.2) for c in bc[:3]]))
            if 'metallicRoughnessTexture' in pbr:
                ts = tex('mr', pbr['metallicRoughnessTexture']['index'], False)
                sh.GetInput('metallic').ConnectToSource(ts.ConnectableAPI(), 'b')
                sh.GetInput('roughness').ConnectToSource(ts.ConnectableAPI(), 'g')
            if 'normalTexture' in m:
                s = m['normalTexture'].get('scale', 1.0)
                ts = tex('nrm', m['normalTexture']['index'], False, [2 * s, 2 * s, 2, 1], [-s, -s, -1, 0])
                sh.CreateInput('normal', Sdf.ValueTypeNames.Normal3f).ConnectToSource(ts.ConnectableAPI(), 'rgb')
            if not uses_st:
                st.RemovePrim(reader.GetPath())
            mat.CreateSurfaceOutput().ConnectToSource(sh.ConnectableAPI(), 'surface')
            mats.append(mat)

        # meshes merged by material, posed: p' = R p + t, n' = R n
        groups = {}
        for m in j['meshes']:
            for p in m['primitives']:
                groups.setdefault(p.get('material', 0), []).append(p)
        for mi, prims in sorted(groups.items()):
            P, N, UV, I = [], [], [], []
            base = 0
            has_uv = any('TEXCOORD_0' in p['attributes'] for p in prims)
            for p in prims:
                pos = accessor(j, bin_, p['attributes']['POSITION']).astype(np.float64)
                nrm = accessor(j, bin_, p['attributes']['NORMAL']).astype(np.float64)
                idx = accessor(j, bin_, p['indices']).astype(np.int64) if 'indices' in p else np.arange(len(pos))
                P.append(pos @ R.T + t); N.append(nrm @ R.T)
                if has_uv:
                    uv = accessor(j, bin_, p['attributes']['TEXCOORD_0']).astype(np.float64) if 'TEXCOORD_0' in p['attributes'] else np.zeros((len(pos), 2))
                    UV.append(np.stack([uv[:, 0], 1 - uv[:, 1]], 1))
                I.append(idx + base)
                base += len(pos)
            P, N, I = np.concatenate(P), np.concatenate(N), np.concatenate(I)
            name = j['materials'][mi].get('name', f'm{mi}').replace(' ', '_').replace('-', '_') or f'm{mi}'
            mesh = UsdGeom.Mesh.Define(st, f'/{prim}/{name}_{mi}')
            mesh.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(P.astype(np.float32)))
            mesh.CreateFaceVertexCountsAttr(Vt.IntArray.FromNumpy(np.full(len(I) // 3, 3, np.int32)))
            mesh.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(I.astype(np.int32)))
            mesh.CreateNormalsAttr(Vt.Vec3fArray.FromNumpy(N.astype(np.float32)))
            mesh.SetNormalsInterpolation(UsdGeom.Tokens.vertex)
            mesh.CreateSubdivisionSchemeAttr(UsdGeom.Tokens.none)
            mesh.CreateDoubleSidedAttr(bool(j['materials'][mi].get('doubleSided', False)))
            lo, hi = P.min(0), P.max(0)
            mesh.CreateExtentAttr(Vt.Vec3fArray([Gf.Vec3f(*lo.astype(float)), Gf.Vec3f(*hi.astype(float))]))
            if has_uv:
                pv = UsdGeom.PrimvarsAPI(mesh).CreatePrimvar('st', Sdf.ValueTypeNames.TexCoord2fArray, UsdGeom.Tokens.vertex)
                pv.Set(Vt.Vec2fArray.FromNumpy(np.concatenate(UV).astype(np.float32)))
            UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim()).Bind(mats[mi])
        st.GetRootLayer().Save()
        if os.path.exists(path):
            os.remove(path)
        ok = UsdUtils.CreateNewUsdzPackage(Sdf.AssetPath(usda), os.path.abspath(path))
        if not ok:
            raise SystemExit('usdz packaging failed')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


SHOWCASE_TILT = 25          # deg, the board leaning toward the viewer
SHOWCASE_HOVER = 0.05       # m, gap between its lowest point and the surface
SHOWCASE_SPIN = 10          # s per turn


def showcase(j, bin_):
    """the board hovering at true size, tilted toward the viewer, turning slowly about the vertical through its middle"""
    R = rot_x(-SHOWCASE_TILT)
    lo, hi = bounds(j, R)
    c = (lo + hi) / 2
    half = (hi - lo) / 2
    # the lowest point over a whole turn: the tilt fixes the vertical extent, the spin does not change it
    t = -c + np.array([0.0, half[1] + SHOWCASE_HOVER, 0.0])
    g = os.path.join(OUT, 'b210-showcase.glb')
    u = os.path.join(OUT, 'b210-showcase.usdz')
    write_glb(g, j, bin_, R, t, spin=SHOWCASE_SPIN)
    write_usdz(u, j, bin_, R, t, spin=SHOWCASE_SPIN)
    print(f'showcase tilt {SHOWCASE_TILT} deg, centre {1000 * (half[1] + SHOWCASE_HOVER):.0f} mm up, {SHOWCASE_SPIN} s per turn   '
          f'glb {os.path.getsize(g) / 1e6:.1f} MB   usdz {os.path.getsize(u) / 1e6:.1f} MB')


YAGI = os.path.join(ROOT, 'models', 'yagi-printed.glb')


def yagi():
    """the printed Yagi-Uda lying flat on the table (component side up), re-centred like the B210"""
    j, bin_ = read_glb(YAGI)
    R = POSES['top']
    t = pose_offset(j, R)
    g = os.path.join(OUT, 'yagi-top.glb')
    u = os.path.join(OUT, 'yagi-top.usdz')
    write_glb(g, j, bin_, R, t)
    write_usdz(u, j, bin_, R, t, prim='Yagi')
    lo, hi = bounds(j, R)
    size = (hi - lo) * 1000
    print(f'yagi top {size[0]:.1f} x {size[1]:.1f} x {size[2]:.1f} mm   glb {os.path.getsize(g) / 1e6:.1f} MB   usdz {os.path.getsize(u) / 1e6:.1f} MB')


def main():
    os.makedirs(OUT, exist_ok=True)
    if sys.argv[1:] == ['yagi']:
        return yagi()
    j, bin_ = read_glb(SRC)
    os.makedirs(OUT, exist_ok=True)
    showcase(j, bin_)
    for pose, R in POSES.items():
        t = pose_offset(j, R)
        g = os.path.join(OUT, f'b210-{pose}.glb')
        u = os.path.join(OUT, f'b210-{pose}.usdz')
        write_glb(g, j, bin_, R, t)
        write_usdz(u, j, bin_, R, t)
        lo, hi = bounds(j, R)
        size = (hi - lo) * 1000
        print(f'{pose:8s} {size[0]:.1f} x {size[1]:.1f} x {size[2]:.1f} mm   glb {os.path.getsize(g) / 1e6:.1f} MB   usdz {os.path.getsize(u) / 1e6:.1f} MB')


if __name__ == '__main__':
    main()
