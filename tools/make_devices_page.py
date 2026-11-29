"""Build the site page 設備總覽 (devices/index.html) from the 3D preview page tools/devices-3d.html.

    python -I tools/make_devices_page.py

Takes the preview's styles, content and script, scopes the styles to the page's own <main class="dv"> so they do
not touch the site's header and footer, and wraps everything in the site's shared head, header (with the
navigation, 設備總覽 marked as the current page) and footer, taken from team/index.html. Model paths stay
'../models/...', which is right from /devices/ too. Run again whenever tools/devices-3d.html changes.
"""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(HERE, 'devices-3d.html')
TEMPLATE = os.path.join(ROOT, 'team', 'index.html')
OUT = os.path.join(ROOT, 'devices', 'index.html')

TITLE = '設備總覽'
DESC = 'F459 實驗室的研究設備：USRP B210 軟體定義無線電、自製印刷式 Yagi-Uda 天線、測試用無人機與行動終端，皆可 3D 旋轉檢視。'


def scope_css(css):
    """Prefix the preview's selectors with .dv so they only apply inside the page's main."""
    css = css.replace(':root{', '.dv{')
    css = re.sub(r'^\s*\*\{box-sizing:border-box\}', '  .dv *{box-sizing:border-box}', css, flags=re.M)
    css = re.sub(r'^\s*body\{[^}]*\}', '  .dv{min-height:100vh;background:radial-gradient(ellipse at 50% 0,#0d1626,#04060c 70%);color:var(--ink);'
                 'font:16px/1.5 system-ui,"Noto Sans TC",sans-serif}', css, flags=re.M)
    css = re.sub(r'^\s*header\{', '  .dv-head{', css, flags=re.M)
    css = re.sub(r'^\s*h1\{', '  .dv-head h1{', css, flags=re.M)
    css = re.sub(r'^\s*header p\{', '  .dv-head p{', css, flags=re.M)
    css = re.sub(r'^\s*main\{', '  .dv-grid{', css, flags=re.M)
    css = re.sub(r'^\s*figure\{', '  .dv-grid figure{', css, flags=re.M)
    css = re.sub(r'^\s*model-viewer\{', '  .dv model-viewer{', css, flags=re.M)
    css = re.sub(r'^\s*figcaption', '  .dv-grid figcaption', css, flags=re.M)
    css = css.replace('body.eng model-viewer{', 'body.eng .dv model-viewer{').replace('body.eng figure{', 'body.eng .dv-grid figure{')
    return css


def main():
    src = open(SRC, encoding='utf-8').read()
    css = re.search(r'<style>(.*?)</style>', src, re.S).group(1)
    head_p = ('<p>F459 實驗室研究使用的軟硬體設備與測試載具。拖曳旋轉、滾輪往游標處縮放、右鍵拖曳平移；'
              '左下角的 XYZ 座標軸可點選切換視角，再點一次看反面。</p>')
    grid = re.search(r'<main>(.*?)</main>', src, re.S).group(1)
    tests = re.search(r'(<section class="tests".*?</section>)', src, re.S).group(1)
    script = re.search(r'(<script type="module">.*?</script>)', src, re.S).group(1)
    script = script.replace("document.querySelectorAll('main model-viewer')", "document.querySelectorAll('.dv-grid model-viewer')")
    mv = re.search(r'<script type="module" src="[^"]*model-viewer[^"]*"></script>', src).group(0)

    t = open(TEMPLATE, encoding='utf-8').read()
    head = t[:t.index('</head>')]
    head = re.sub(r'<title>.*?</title>', f'<title>{TITLE} | GeoTrust - F459</title>', head)
    head = re.sub(r'<meta name="description" content="[^"]*">', f'<meta name="description" content="{DESC}">', head)
    head = re.sub(r'<meta property="og:title" content="[^"]*">', f'<meta property="og:title" content="{TITLE} | F459">', head)
    head = re.sub(r'<meta property="og:description" content="[^"]*">', f'<meta property="og:description" content="{DESC}">', head)
    head = head.replace('https://enhancement-social.org/F459/team/', 'https://enhancement-social.org/F459/devices/')
    head = re.sub(r'<link rel="stylesheet" href="\.\./(project|scenes)\.css[^"]*">', '', head)      # the team page's own styles
    head += f'{mv}\n<style>{scope_css(css)}\n  .dv-head p code{{color:var(--mint)}}\n</style>\n'

    header = re.search(r'<header>.*?</header>', t, re.S).group(0)
    header = header.replace(' aria-current="page"', '')
    header = header.replace('<a href="../devices/" data-zh="設備總覽" data-en="Equipment">',
                            '<a href="../devices/" aria-current="page" data-zh="設備總覽" data-en="Equipment">')
    footer = re.search(r'<footer>.*?</footer>', t, re.S).group(0)
    scripts = ''.join(re.findall(r'<script defer src="\.\./[^"]+"></script>', t))

    body = (f'</head><body class="eng"><a class="skip" href="#main">跳至內容 / Skip to content</a>{header}'
            f'<main id="main" class="dv"><div class="dv-head"><div><h1>{TITLE}</h1>{head_p}</div></div>'
            f'<div class="dv-grid">{grid}</div>{tests}</main>{footer}{script}{scripts}</body></html>\n')
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(OUT, 'w', encoding='utf-8').write(head + body)
    print(os.path.relpath(OUT, ROOT), round(len(head + body) / 1024), 'KB')
    write_ar_page(src, mv)
    write_link_page(src)


SITE = 'https://enhancement-social.org/F459'
AR_OUT = os.path.join(ROOT, 'devices', 'ar', 'index.html')
AR_POSES = [('top', '正面朝上'), ('bottom', '背面朝上'), ('upright', '直立')]


def _ver(path):
    import hashlib
    return hashlib.md5(open(path, 'rb').read()).hexdigest()[:8]


AR_PAGES = [
    dict(key='b210', out=('devices', 'ar'), title='USRP B210', model=r'models/usrp-b210\.glb[^"]*',
         sub='F459 Lab · 依實驗室這塊板子的照片 1:1 還原 · 拖曳 360° 轉動 · 雙指縮放',
         down={'re': '^(USB|DC[ _]jack|10MHz|PPS)'}, pattern=False, roll=0),
    dict(key='yagi', out=('devices', 'ar', 'yagi'), title='印刷式 Yagi-Uda', model=r'models/yagi-printed\.glb[^"]*',
         sub='F459 Lab · 依實驗室這片天線的照片 1:1 還原 · 拖曳 360° 轉動 · 雙指縮放',
         down={'vec': [0, 0, 1]}, pattern=True, roll=45),
]


def write_ar_page(src, mv):
    """devices/ar/ (USRP B210) and devices/ar/yagi/ (printed Yagi-Uda): what the cards' QR codes open on a phone. They
    go straight to the live camera with the board floating in the middle of the screen, facing the viewer, leaning
    back slightly and turning slowly; it stays in the middle however the phone moves (screen-locked), a drag turns it
    any way all the way round, two fingers zoom, 重設視角 / a double tap restore the view. Drawn with a phone camera's
    field of view at a distance where the real thing would look the same size. The Yagi carries its 3D radiation
    pattern (realized gain) from the feed. A button opens the native AR that puts it on the table at true size."""
    for cfg in AR_PAGES:
        _ar_page(src, cfg)


def _ar_page(src, cfg):
    depth = len(cfg['out'])
    prefix = '../' * depth
    glb = re.search(r'src="\.\./(' + cfg['model'] + ')"', src).group(1)
    stem = cfg['key']
    g = os.path.join(ROOT, 'models', 'ar', f'{stem}-top.glb')
    u = os.path.join(ROOT, 'models', 'ar', f'{stem}-top.usdz')
    files = {'top': {'glb': f'{SITE}/models/ar/{stem}-top.glb?v={_ver(g)}', 'usdz': f'{prefix}models/ar/{stem}-top.usdz?v={_ver(u)}'}}
    out = os.path.join(ROOT, *cfg['out'], 'index.html')
    page = """<!DOCTYPE html>
<html lang="zh-Hant"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover,user-scalable=no">
<meta name="theme-color" content="#000"><meta name="robots" content="noindex">
<title>__TITLE__ · AR | GeoTrust - F459</title>
<link rel="icon" href="__PREFIX__favicon.ico?v=logo2" sizes="any">
<style>
  html,body{margin:0;height:100%;overflow:hidden;background:#000;color:#fff;font:15px/1.4 "Noto Sans TC",system-ui,sans-serif;
    -webkit-user-select:none;user-select:none;-webkit-touch-callout:none}
  video,canvas{position:fixed;inset:0;width:100%;height:100%}
  video{object-fit:cover;background:#000}
  canvas{touch-action:none}
  .top{position:fixed;left:0;right:0;top:0;padding:calc(env(safe-area-inset-top) + 10px) 16px 18px;
    background:linear-gradient(rgba(0,0,0,.55),transparent);pointer-events:none}
  .top b{font-size:17px} .top span{display:block;font-size:12px;opacity:.8}
  .bot{position:fixed;left:0;right:0;bottom:0;display:flex;gap:10px;justify-content:center;flex-wrap:wrap;
    padding:18px 16px calc(env(safe-area-inset-bottom) + 14px);background:linear-gradient(transparent,rgba(0,0,0,.55))}
  .bot a,.bot button{padding:11px 16px;border:0;border-radius:999px;background:rgba(255,255,255,.92);color:#111;
    font:600 14px/1 inherit;text-decoration:none;cursor:pointer}
  .bot a.alt,.bot button.alt{background:rgba(0,0,0,.45);color:#fff;border:1px solid rgba(255,255,255,.5)}
  .bot img{display:none}
  #msg{position:fixed;left:16px;right:16px;bottom:calc(env(safe-area-inset-bottom) + 140px);text-align:center;font-size:14px;opacity:.9;pointer-events:none}
  #msg button{pointer-events:auto;margin-top:10px;padding:10px 18px;border:0;border-radius:999px;background:#1a73e8;color:#fff;font:600 14px inherit}
  .scale{position:fixed;left:16px;top:calc(env(safe-area-inset-top) + 82px);padding:4px 9px;border-radius:999px;background:rgba(0,0,0,.45);font-size:12px;pointer-events:none}
  .legend{position:fixed;right:10px;top:calc(env(safe-area-inset-top) + 64px);padding:8px 8px 6px;border-radius:10px;background:rgba(0,0,0,.5);
    font-size:10.5px;line-height:1.15;pointer-events:none}
  .legend[hidden]{display:none}
  .legend b{display:block;font-size:11px;margin-bottom:4px} .legend .s{display:flex;gap:5px}
  .legend .bar{width:10px;border-radius:3px;background:linear-gradient(hsl(0 100% 50%),hsl(60 100% 50%),hsl(120 100% 50%),hsl(180 100% 50%),hsl(240 100% 50%))}
  .legend .t{display:flex;flex-direction:column;justify-content:space-between;height:160px}
  .legend small{display:block;margin-top:5px;opacity:.8;max-width:92px}
</style>
<script type="importmap">{"imports":{"three":"https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.module.js",
"three/addons/":"https://cdn.jsdelivr.net/npm/three@0.160.0/examples/jsm/"}}</script>
</head><body>
<video id="cam" playsinline muted autoplay></video>
<canvas id="gl"></canvas>
<div class="top"><b>__TITLE__</b><span>__SUB__</span></div>
__LEGEND__
<div id="msg">正在開啟相機…</div>
<div id="scale" class="scale"></div>
<div class="bot"><a id="place" href="#">放到桌上（實際尺寸）</a><button id="reset" class="alt" type="button">重設視角</button><button id="pause" class="alt" type="button">暫停旋轉</button>__EXTRA__<a class="alt" href="__BACK__">設備總覽</a></div>
<script type="module">
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

const MODEL = '__MODEL__';
const FILES = __FILES__;
const CFG = __CFG__;
const LEAN = 15 * Math.PI / 180;      // leaning back from facing the viewer, the CFG.down edge pointing down
const SPIN = 2 * Math.PI / 10;        // one turn every 10 s
const LONG_FOV = 66;                  // a phone's main camera: field of view along the picture's long side (deg)
const REAL_D = 0.40;                  // 1:1 = the size the real thing has 40 cm in front of the lens

// ---- the camera feed behind
const msg = document.getElementById('msg');
const video = document.getElementById('cam');
async function startCamera() {
  try {
    const s = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: 'environment' }, width: { ideal: 1920 }, height: { ideal: 1080 } }, audio: false });
    video.srcObject = s; await video.play(); msg.textContent = '';
  } catch (e) {
    msg.innerHTML = '需要相機權限才能把板子疊在畫面上。<br><button type="button">開啟相機</button>';
    msg.querySelector('button').onclick = startCamera;
    video.style.display = 'none';
    document.body.style.background = 'radial-gradient(#33415c,#0b1220 75%)';
  }
}
startCamera();

// ---- the board, drawn over it, locked to the middle of the screen
const canvas = document.getElementById('gl');
const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.setClearColor(0x000000, 0);
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.25;
const scene = new THREE.Scene();
scene.environment = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.02).texture;
const sun = new THREE.DirectionalLight(0xffffff, 2.2); sun.position.set(0.4, 0.8, 1); scene.add(sun);
scene.add(new THREE.HemisphereLight(0xffffff, 0x445566, 0.8));
const camera = new THREE.PerspectiveCamera(LONG_FOV, 1, 0.01, 10);

const user = new THREE.Group();      // the viewer's own turning: a free trackball, any direction, all the way round
const roll = new THREE.Group();      // laid along a slant across the screen (CFG.roll deg; the Yagi at 45 deg so it fits)
const spin = new THREE.Group();      // the slow turn about the screen's vertical axis
const tilt = new THREE.Group();      // the board facing the viewer, its rear connector edge pointing down
user.add(roll); roll.add(spin); spin.add(tilt); scene.add(user);
roll.rotation.z = -CFG.roll * Math.PI / 180;     // the far end toward the upper right; the slow turn is about its own long axis
let sizeL = 0.18, sizeW = 0.1;                   // its length (down edge to far end) and width, for fitting it on the screen
let radius = 0.09, pattern = null;

// ---- the 3D radiation pattern (realized gain, dBi) of the printed Yagi, in the model's frame: the feed at the origin,
// the beam end-fire toward the tip (-Z), the board's normal +Y. Rebuilt from the HFSS 2024 R2 plot: the main lobe
// peaking at 10.02 dBi, two minor lobes on either side of the board leaning back, a deep null straight behind.
const GMAX = 10.02, GLO = -20, R0 = 0.34;            // dB at the centre .. peak, peak radius (m)
function gainDb(x, y, z) {
  const a = -z;
  const main = a > 0 ? Math.pow(a, 5) : 0;           // about 60 deg half-power beam
  const l1 = Math.max(0, 0.944 * y + 0.330 * z), l2 = Math.max(0, -0.944 * y + 0.330 * z);
  const p = Math.pow(10, GMAX / 10) * main + 0.79 * (Math.pow(l1, 6) + Math.pow(l2, 6)) + 2e-4;
  return 10 * Math.log10(p);
}
function makePattern() {
  const geo = new THREE.SphereGeometry(1, 180, 90);
  const pos = geo.attributes.position, col = new Float32Array(pos.count * 3), c = new THREE.Color();
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i), y = pos.getY(i), z = pos.getZ(i);
    const g = gainDb(x, y, z);
    const r = R0 * Math.max(0.015, Math.min(1, (g - GLO) / (GMAX - GLO)));
    pos.setXYZ(i, x * r, y * r, z * r);
    const t = Math.max(0, Math.min(1, (g + 10) / 22.5));   // the HFSS colour scale, -10 .. 12.5 dBi
    c.setHSL((1 - t) * 2 / 3, 1, 0.5, THREE.SRGBColorSpace);
    col.set([c.r, c.g, c.b], i * 3);
  }
  geo.setAttribute('color', new THREE.BufferAttribute(col, 3));
  geo.computeVertexNormals();
  const mat = new THREE.MeshLambertMaterial({ vertexColors: true, transparent: true, opacity: 0.68,
    side: THREE.DoubleSide, depthWrite: false, toneMapped: false });   // colours as on the dBi scale
  const mesh = new THREE.Mesh(geo, mat);
  mesh.renderOrder = 2;
  return mesh;
}

new GLTFLoader().load(MODEL, g => {
  const m = g.scene;
  const box = new THREE.Box3().setFromObject(m);
  const c = box.getCenter(new THREE.Vector3());
  m.position.sub(c);                                  // turn about its own middle
  radius = box.getSize(new THREE.Vector3()).length() / 2;
  tilt.add(m);
  // orient: board face (its +Y) toward the viewer leaning back by LEAN, the CFG.down edge straight down
  // (B210: the rear edge, USB 3.0 / DC jack / GPS / 10 MHz / PPS; Yagi: the feed edge, so the tip is up)
  m.updateMatrixWorld(true);
  const up = new THREE.Vector3(0, 1, 0);
  let r;
  if (CFG.down.re) {
    const rx = new RegExp(CFG.down.re), rf = new THREE.Box3();
    m.traverse(o => { if (o.isMesh && rx.test(o.name)) rf.expandByObject(o); });
    r = rf.isEmpty() ? new THREE.Vector3(0, 0, -1) : rf.getCenter(new THREE.Vector3());
  } else r = new THREE.Vector3(...CFG.down.vec);
  r.addScaledVector(up, -r.dot(up)).normalize();                       // rear-edge direction in the board's plane
  const sideM = new THREE.Vector3().crossVectors(up, r);
  { const sz = box.getSize(new THREE.Vector3()); sizeL = Math.abs(sz.dot(r)); sizeW = Math.abs(sz.dot(sideM)); }
  const n = new THREE.Vector3(0, Math.sin(LEAN), Math.cos(LEAN));     // board face, toward the viewer
  const down = new THREE.Vector3(0, -Math.cos(LEAN), Math.sin(LEAN)); // rear edge: down (and a little forward)
  const sideW = new THREE.Vector3().crossVectors(n, down);
  const W = new THREE.Matrix4().makeBasis(down, n, sideW), B = new THREE.Matrix4().makeBasis(r, up, sideM);
  tilt.quaternion.setFromRotationMatrix(W.multiply(B.transpose()));
  if (CFG.pattern) {
    pattern = makePattern();
    m.add(pattern);                                    // at the model's origin: the feed point
    m.updateMatrixWorld(true);
    // frame mostly on the antenna; the pattern may run a little past the screen edge when it turns broadside
    const all = new THREE.Box3().setFromObject(m), q = new THREE.Vector3();
    let rp = 0;
    for (let k = 0; k < 8; k++) rp = Math.max(rp, q.set(k & 1 ? all.max.x : all.min.x, k & 2 ? all.max.y : all.min.y, k & 4 ? all.max.z : all.min.z).length());
    radius = Math.max(radius, rp * 0.8);
  }
  fit();
}, undefined, () => { msg.textContent = '模型載入失敗，請重新整理。'; });

// true scale: the same field of view as the camera picture behind (it fills the screen along its long side, the
// way object-fit: cover shows it), and the model 40 cm away, so it looks as big as the real one held there; every
// model at the same distance, so the Yagi comes out as much bigger than the B210 as it really is
function fit() {
  const w = innerWidth, h = innerHeight;
  renderer.setSize(w, h, false);
  camera.aspect = w / h;
  const t = Math.tan(LONG_FOV * Math.PI / 360);
  camera.fov = (h >= w ? LONG_FOV : 2 * Math.atan(t * h / w) * 180 / Math.PI);
  // 1:1 at 40 cm, or farther if it would not fit: its slanted outline within 92 % of the screen
  const hx = Math.tan(camera.fov * Math.PI / 360) * camera.aspect, hy = Math.tan(camera.fov * Math.PI / 360);
  const a = CFG.roll * Math.PI / 180, wx = sizeL * Math.sin(a) + sizeW * Math.cos(a), wy = sizeL * Math.cos(a) + sizeW * Math.sin(a);
  baseD = Math.max(REAL_D, wx / 2 / (0.92 * hx) + 0.02, wy / 2 / (0.92 * hy) + 0.02);
  applyZoom();
}
// zoom: the camera moves nearer / farther along the line to the board, so it stays in the middle at any size
let baseD = 0.4, zoom = 1;
const ZMIN = 0.35, ZMAX = 6;
function applyZoom() {
  zoom = Math.max(ZMIN, Math.min(ZMAX, zoom));
  const d = baseD / zoom;
  camera.position.set(0, 0, d); camera.lookAt(0, 0, 0);
  camera.near = Math.max(0.002, d / 30); camera.far = d * 30;
  camera.updateProjectionMatrix();
  const sc = document.getElementById('scale');
  if (sc) sc.textContent = Math.abs(zoom - 1) < 0.02 ? `1:1（鏡頭前 ${Math.round(baseD * 100)} cm 的實際大小）` : `${zoom.toFixed(1)}×（鏡頭前 ${Math.round(baseD * 100)} cm 的實際大小）`;
}
addEventListener('resize', fit);

// one finger (or mouse) drags to turn it any way, all the way round; two fingers pinch to zoom; wheel zooms; double tap resets
let dragging = false, lx = 0, ly = 0, paused = false, angle = 0;
const _ax = new THREE.Vector3(), _q = new THREE.Quaternion();
function turn(dx, dy) {                                 // trackball: about the screen axis at right angles to the drag
  const a = Math.hypot(dx, dy);
  if (!a) return;
  _ax.set(dy / a, dx / a, 0);
  user.quaternion.premultiply(_q.setFromAxisAngle(_ax, a * 0.009)).normalize();
}
const pts = new Map();
let pinch0 = 0, zoom0 = 1, lastTap = 0;
const dist = () => { const [a, b] = [...pts.values()]; return Math.hypot(a.x - b.x, a.y - b.y); };
let lastTouch = -1e9;                                   // when the viewer last turned the view
const _home = new THREE.Quaternion();                  // the original viewing angle (no turn of the viewer's own)
canvas.addEventListener('pointerdown', e => {
  lastTouch = performance.now();
  pts.set(e.pointerId, { x: e.clientX, y: e.clientY });
  try { canvas.setPointerCapture(e.pointerId); } catch (_) {}
  if (pts.size === 2) { dragging = false; pinch0 = dist(); zoom0 = zoom; }
  else if (pts.size === 1) {
    dragging = true; lx = e.clientX; ly = e.clientY;
    const now = performance.now();
    if (now - lastTap < 300) resetView();
    lastTap = now;
  }
});
canvas.addEventListener('pointermove', e => {
  if (pts.has(e.pointerId)) lastTouch = performance.now();
  if (!pts.has(e.pointerId)) return;
  pts.set(e.pointerId, { x: e.clientX, y: e.clientY });
  if (pts.size >= 2) { if (pinch0 > 0) { zoom = zoom0 * dist() / pinch0; applyZoom(); } return; }
  if (!dragging) return;
  turn(e.clientX - lx, e.clientY - ly);
  lx = e.clientX; ly = e.clientY;
});
const up = e => {
  pts.delete(e.pointerId);
  if (pts.size < 2) pinch0 = 0;
  if (pts.size === 1) { const p = [...pts.values()][0]; dragging = true; lx = p.x; ly = p.y; }   // back to turning, no jump
  if (pts.size === 0) dragging = false;
};
canvas.addEventListener('pointerup', up); canvas.addEventListener('pointercancel', up);
canvas.addEventListener('wheel', e => { e.preventDefault(); zoom *= Math.exp(-e.deltaY * 0.0015); applyZoom(); }, { passive: false });
for (const ev of ['gesturestart', 'gesturechange', 'gestureend']) document.addEventListener(ev, e => e.preventDefault());   // iOS: no page zoom
document.getElementById('pause').onclick = e => { paused = !paused; e.target.textContent = paused ? '繼續旋轉' : '暫停旋轉'; };
function resetView() { zoom = 1; user.quaternion.identity(); angle = 0; applyZoom(); }
document.getElementById('reset').onclick = resetView;
const pb = document.getElementById('pat');
if (pb) pb.onclick = () => {
  if (!pattern) return;
  pattern.visible = !pattern.visible;
  pb.textContent = pattern.visible ? '隱藏場型' : '顯示場型';
  document.querySelector('.legend').hidden = !pattern.visible;
};

let last = performance.now();
renderer.setAnimationLoop(now => {
  const dt = Math.min(0.1, (now - last) / 1000); last = now;
  if (!dragging && pts.size < 2 && !paused) angle += SPIN * dt;
  if (!dragging && pts.size === 0 && !paused && now - lastTouch > 1500 && !user.quaternion.equals(_home)) {
    user.quaternion.slerp(_home, 1 - Math.exp(-dt / 0.9));                  // back onto the orbit over a few seconds
    if (user.quaternion.angleTo(_home) < 0.001) user.quaternion.copy(_home);
  }
  spin.rotation.set(0, angle, 0);
  spin.position.y = Math.sin(now / 1400) * radius * 0.03;     // a slight float
  renderer.render(scene, camera);
});

// native AR on the table, true size
const ua = navigator.userAgent;
const ios = /iPad|iPhone|iPod/.test(ua) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
const place = document.getElementById('place');
if (ios) {
  place.rel = 'ar'; place.href = FILES.top.usdz + '#allowsContentScaling=0';
  place.appendChild(Object.assign(document.createElement('img'), { alt: '' }));
} else if (/Android/i.test(ua)) {
  place.href = 'intent://arvr.google.com/scene-viewer/1.0?file=' + encodeURIComponent(FILES.top.glb)
    + '&mode=ar_preferred&resizable=false&title=' + encodeURIComponent(CFG.title)
    + '#Intent;scheme=https;package=com.google.android.googlequicksearchbox;action=android.intent.action.VIEW;'
    + 'S.browser_fallback_url=' + encodeURIComponent(location.href) + ';end;';
} else place.style.display = 'none';
</script>
</body></html>
"""
    js_cfg = {'title': cfg['title'], 'down': cfg['down'], 'pattern': cfg['pattern'], 'roll': cfg['roll']}
    page = (page.replace('__MODEL__', f'{prefix}{glb}').replace('__FILES__', json.dumps(files))
            .replace('__CFG__', json.dumps(js_cfg, ensure_ascii=False))
            .replace('__TITLE__', cfg['title']).replace('__SUB__', cfg['sub']).replace('__PREFIX__', prefix)
            .replace('__BACK__', '../' * (depth - 1))
            .replace('__LEGEND__', LEGEND if cfg['pattern'] else '')
            .replace('__EXTRA__', '<button id="pat" class="alt" type="button">隱藏場型</button>' if cfg['pattern'] else ''))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    open(out, 'w', encoding='utf-8').write(page)
    print(os.path.relpath(out, ROOT))


LEGEND = '<div class="legend"><b>Realized Gain</b><div class="s"><div class="bar"></div><div class="t"><span>12.5</span><span>10.0</span><span>7.5</span><span>5.0</span><span>2.5</span><span>0.0</span><span>-2.5</span><span>-5.0</span><span>-7.5</span><span>-10.0</span></div></div><small>dBi · 峰值 10.02 dBi<br>依 HFSS 2024 R2 模擬結果圖重建</small></div>'


def write_link_page(src):
    """devices/ar/link/: the whole GeoTrust link in the camera view (tools/ar-link.html): laptop -> USB 3.0 -> USRP
    B210 -> SMA coax -> printed Yagi-Uda, with the antenna's radiation pattern and its main-beam coverage."""
    t = open(os.path.join(HERE, 'ar-link.html'), encoding='utf-8').read()
    t = t[t.index('<!DOCTYPE html>') + len('<!DOCTYPE html>'):]
    t = re.sub(r'^\s*<!--.*?-->', '', t, count=1, flags=re.S)
    pre = '../../../'
    b210 = re.search(r'src="\.\./(models/usrp-b210\.glb[^"]*)"', src).group(1)
    yagi = re.search(r'src="\.\./(models/yagi-printed\.glb[^"]*)"', src).group(1)
    logo = os.path.join(ROOT, 'logo.png')
    page = ('<!DOCTYPE html>' + t).replace('__PREFIX__', pre).replace('__B210__', pre + b210).replace('__YAGI__', pre + yagi)         .replace('__LOGO__', f'{pre}logo.png?v={_ver(logo)}') \
        .replace('__GE65__', f'{pre}models/ar/ge65-')
    out = os.path.join(ROOT, 'devices', 'ar', 'link', 'index.html')
    os.makedirs(os.path.dirname(out), exist_ok=True)
    open(out, 'w', encoding='utf-8').write(page)
    print(os.path.relpath(out, ROOT))


if __name__ == '__main__':
    main()
