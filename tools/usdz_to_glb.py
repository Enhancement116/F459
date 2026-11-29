"""Convert Apple's AR Quick Look models (.usdz, UsdPreviewSurface materials) to glTF binaries.

    python -I tools/usdz_to_glb.py <in.usdz> <out.glb> [group index]

Needs Pixar's USD (pip package usd-core; pass its folder in USDCORE if it is not on the path). Meshes are taken in
their rest pose (no skinning), transformed to world space, triangulated and flattened per face-vertex; units go
from the stage's metersPerUnit to metres. Materials keep base colour, metallic, roughness, opacity, normal and
emissive, with their textures copied out of the package. Apple's iPhone files hold two phones side by side (the
Pro and the Pro Max) as two groups under the default prim; `group index` picks one (default: all).
"""
import json
import os
import struct
import sys

import numpy as np

if os.environ.get('USDCORE'):
    sys.path.insert(0, os.environ['USDCORE'])
from pxr import Usd, UsdGeom, UsdShade, Sdf, Ar  # noqa: E402


def read_asset(stage, asset_path, prim_layer):
    """bytes of a texture inside the usdz"""
    p = asset_path.resolvedPath or asset_path.path
    try:
        res = Ar.GetResolver()
        r = res.OpenAsset(Ar.ResolvedPath(p))
        if r:
            return bytes(r.GetBuffer())[:r.GetSize()]
    except Exception:
        pass
    pkg = stage.GetRootLayer().realPath
    zf = Usd.ZipFile.Open(pkg)
    name = asset_path.path.split('[')[-1].rstrip(']') if '[' in asset_path.path else asset_path.path
    for fn in zf.GetFileNames():
        if fn.endswith(os.path.basename(name)):
            return bytes(zf.GetFile(fn))
    return None


def shader_inputs(mat):
    """UsdPreviewSurface inputs of a material: {name: value or ('tex', asset, channel, scale, bias)}"""
    out = {}
    surf = mat.ComputeSurfaceSource()[0]
    if not surf:
        return out
    for inp in surf.GetInputs():
        name = inp.GetBaseName()
        src = inp.GetConnectedSource()
        if src and src[0]:
            sh = UsdShade.Shader(src[0].GetPrim())
            f = sh.GetInput('file')
            if f and f.Get() is not None:
                sc = sh.GetInput('scale'); bi = sh.GetInput('bias')
                uvset = 'st'
                stin = sh.GetInput('st')
                if stin and stin.GetConnectedSource() and stin.GetConnectedSource()[0]:
                    rd = UsdShade.Shader(stin.GetConnectedSource()[0].GetPrim())
                    vn = rd.GetInput('varname')
                    if vn and vn.Get():
                        uvset = str(vn.Get())
                out[name] = ('tex', f.Get(), str(src[1]), sc.Get() if sc else None, bi.Get() if bi else None, uvset)
                continue
        v = inp.Get()
        if v is not None:
            out[name] = v
    return out


def convert(src, dst, group=None):
    stage = Usd.Stage.Open(src)
    mpu = UsdGeom.GetStageMetersPerUnit(stage) or 0.01
    xc = UsdGeom.XformCache()
    root = stage.GetDefaultPrim() or stage.GetPseudoRoot()
    scope = root
    if group is not None:
        top = root.GetChildren()[0]
        scope = top.GetChildren()[group]
    meshes = [p for p in Usd.PrimRange(scope) if p.IsA(UsdGeom.Mesh)]

    js = {'asset': {'version': '2.0', 'generator': 'F459 tools/usdz_to_glb.py'}, 'scene': 0, 'scenes': [{'nodes': [0]}],
          'nodes': [{'name': os.path.basename(src), 'children': []}], 'meshes': [], 'accessors': [], 'bufferViews': [],
          'materials': [], 'textures': [], 'images': [], 'samplers': [{'magFilter': 9729, 'minFilter': 9987}]}
    binc = bytearray()

    def view(data, target=None):
        while len(binc) % 4:
            binc.append(0)
        v = {'buffer': 0, 'byteOffset': len(binc), 'byteLength': len(data)}
        if target:
            v['target'] = target
        binc.extend(data)
        js['bufferViews'].append(v)
        return len(js['bufferViews']) - 1

    tex_cache, mat_cache = {}, {}

    def texture(asset):
        key = asset.path
        if key not in tex_cache:
            data = read_asset(stage, asset, None)
            if not data:
                tex_cache[key] = None
            else:
                mime = 'image/png' if data[:4] == b'\x89PNG' else 'image/jpeg'
                js['images'].append({'bufferView': view(data), 'mimeType': mime, 'name': os.path.basename(key)})
                js['textures'].append({'source': len(js['images']) - 1, 'sampler': 0})
                tex_cache[key] = len(js['textures']) - 1
        return tex_cache[key]

    def tinfo(v):
        t = texture(v[1])
        if t is None:
            return None
        d = {'index': t}
        if len(v) > 5 and v[5] not in ('st', 'st0', 'UVMap', 'map1'):
            d['texCoord'] = 1
        return d

    def material(prim):
        mat = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial()[0]
        key = str(mat.GetPath()) if mat else '_default'
        if key in mat_cache:
            return mat_cache[key]
        m = {'name': key.split('/')[-1], 'pbrMetallicRoughness': {}, 'doubleSided': True}
        pbr = m['pbrMetallicRoughness']
        ins = shader_inputs(mat) if mat else {}
        dc = ins.get('diffuseColor')
        op = ins.get('opacity', 1.0)
        if isinstance(dc, tuple) and dc and dc[0] == 'tex':
            t = tinfo(dc)
            if t is not None:
                pbr['baseColorTexture'] = t
        elif dc is not None:
            pbr['baseColorFactor'] = [float(dc[0]), float(dc[1]), float(dc[2]), 1.0]
        if isinstance(op, (int, float)) and op < 0.999:
            pbr.setdefault('baseColorFactor', [1, 1, 1, 1])[3] = float(op)
            m['alphaMode'] = 'BLEND'
        elif isinstance(op, tuple) and op and op[0] == 'tex':
            m['alphaMode'] = 'BLEND'
        for k, gk in (('metallic', 'metallicFactor'), ('roughness', 'roughnessFactor')):
            v = ins.get(k)
            if isinstance(v, (int, float)):
                pbr[gk] = float(v)
        mr = ins.get('roughness') if isinstance(ins.get('roughness'), tuple) else ins.get('metallic')
        if isinstance(mr, tuple) and mr and mr[0] == 'tex':          # Apple packs occlusion/roughness/metallic in one map
            t = tinfo(mr)
            if t is not None:
                pbr['metallicRoughnessTexture'] = t
                pbr.setdefault('metallicFactor', 1.0); pbr.setdefault('roughnessFactor', 1.0)
        n = ins.get('normal')
        if isinstance(n, tuple) and n and n[0] == 'tex':
            t = tinfo(n)
            if t is not None:
                m['normalTexture'] = t
        oc = ins.get('occlusion')
        if isinstance(oc, tuple) and oc and oc[0] == 'tex':
            t = tinfo(oc)
            if t is not None:
                m['occlusionTexture'] = t
        e = ins.get('emissiveColor')
        if isinstance(e, tuple) and e and e[0] == 'tex':
            t = tinfo(e)
            if t is not None:
                m['emissiveTexture'] = t; m['emissiveFactor'] = [1, 1, 1]
        elif e is not None and not isinstance(e, tuple):
            if max(float(c) for c in e) > 0:
                m['emissiveFactor'] = [float(c) for c in e]
        js['materials'].append(m)
        mat_cache[key] = len(js['materials']) - 1
        return mat_cache[key]

    for prim in meshes:
        mesh = UsdGeom.Mesh(prim)
        if UsdGeom.Imageable(prim).ComputeVisibility() == UsdGeom.Tokens.invisible:
            continue
        pts = mesh.GetPointsAttr().Get()
        counts = mesh.GetFaceVertexCountsAttr().Get()
        idx = mesh.GetFaceVertexIndicesAttr().Get()
        if not pts or not counts or not idx:
            continue
        M = np.array(xc.GetLocalToWorldTransform(prim)).reshape(4, 4)
        P = (np.c_[np.array(pts, float), np.ones(len(pts))] @ M)[:, :3] * mpu
        idx = np.array(idx)
        counts = np.array(counts)
        starts = np.r_[0, np.cumsum(counts)[:-1]]
        tri_fv = []                                        # face-vertex indices of each triangle (fan)
        for s0, c in zip(starts, counts):
            for k in range(1, c - 1):
                tri_fv += [s0, s0 + k, s0 + k + 1]
        tri_fv = np.array(tri_fv, np.int64)
        if mesh.GetOrientationAttr().Get() == UsdGeom.Tokens.leftHanded:
            tri_fv = tri_fv.reshape(-1, 3)[:, [0, 2, 1]].ravel()
        pos = P[idx[tri_fv]]

        def primvar(name, n_comp):
            pv = UsdGeom.PrimvarsAPI(prim).GetPrimvar(name)
            if not pv or not pv.HasValue():
                return None
            vals = np.array(pv.Get(), float).reshape(-1, n_comp)
            pidx = pv.GetIndices()
            interp = pv.GetInterpolation()
            if interp == UsdGeom.Tokens.faceVarying:
                sel = tri_fv
            elif interp in (UsdGeom.Tokens.vertex, UsdGeom.Tokens.varying):
                sel = idx[tri_fv]
            elif interp == UsdGeom.Tokens.uniform:
                face_of_fv = np.repeat(np.arange(len(counts)), counts)
                sel = face_of_fv[tri_fv]
            else:
                sel = np.zeros(len(tri_fv), int)
            if pidx:
                vals = vals[np.array(pidx)]
            return vals[sel]
        st = None
        for nm in ('st', 'st0', 'UVMap', 'map1'):
            st = primvar(nm, 2)
            if st is not None:
                break
        nrm = mesh.GetNormalsAttr().Get()
        if nrm is not None and len(nrm):
            N = np.array(nrm, float)
            interp = mesh.GetNormalsInterpolation()
            N = N[tri_fv] if interp == UsdGeom.Tokens.faceVarying else N[idx[tri_fv]] if len(N) == len(pts) else None
        else:
            N = primvar('normals', 3)
        R = M[:3, :3]
        if N is not None:
            N = N @ np.linalg.inv(R).T if np.linalg.det(R) != 0 else N
        else:
            tri = pos.reshape(-1, 3, 3)
            fn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
            N = np.repeat(fn, 3, axis=0)
        N = N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)
        pos32, n32 = pos.astype(np.float32), N.astype(np.float32)
        attrs = {}
        a0 = len(js['accessors'])
        js['accessors'].append({'bufferView': view(pos32.tobytes(), 34962), 'componentType': 5126, 'count': len(pos32), 'type': 'VEC3',
                                'min': pos32.min(0).tolist(), 'max': pos32.max(0).tolist()})
        attrs['POSITION'] = a0
        js['accessors'].append({'bufferView': view(n32.tobytes(), 34962), 'componentType': 5126, 'count': len(n32), 'type': 'VEC3'})
        attrs['NORMAL'] = a0 + 1
        st1 = primvar('st1', 2)
        if st1 is not None and st is None:
            st = st1
        for slot, uvs in (('TEXCOORD_0', st), ('TEXCOORD_1', st1)):
            if uvs is None:
                continue
            uv = np.c_[uvs[:, 0], 1.0 - uvs[:, 1]].astype(np.float32)      # USD's st has v up
            js['accessors'].append({'bufferView': view(uv.tobytes(), 34962), 'componentType': 5126, 'count': len(uv), 'type': 'VEC2'})
            attrs[slot] = len(js['accessors']) - 1
        js['meshes'].append({'name': prim.GetName(), 'primitives': [{'attributes': attrs, 'material': material(prim)}]})
        js['nodes'].append({'name': prim.GetName(), 'mesh': len(js['meshes']) - 1})
        js['nodes'][0]['children'].append(len(js['nodes']) - 1)

    while len(binc) % 4:
        binc.append(0)
    js['buffers'] = [{'byteLength': len(binc)}]
    if not js['textures']:
        for k in ('textures', 'images', 'samplers'):
            js.pop(k)
    jb = json.dumps(js, separators=(',', ':')).encode()
    jb += b' ' * (-len(jb) % 4)
    out = struct.pack('<III', 0x46546C67, 2, 12 + 8 + len(jb) + 8 + len(binc))
    out += struct.pack('<II', len(jb), 0x4E4F534A) + jb + struct.pack('<II', len(binc), 0x004E4942) + bytes(binc)
    open(dst, 'wb').write(out)
    print(dst, len(js['meshes']), 'meshes', len(js['materials']), 'materials', len(js.get('textures', [])), 'textures', f'{len(out) / 1e6:.1f} MB')


if __name__ == '__main__':
    convert(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else None)
