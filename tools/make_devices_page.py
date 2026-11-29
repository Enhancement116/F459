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


SITE = 'https://enhancement-social.org/F459'
AR_OUT = os.path.join(ROOT, 'devices', 'ar', 'index.html')
AR_POSES = [('top', '正面朝上'), ('bottom', '背面朝上'), ('upright', '直立')]


def _ver(path):
    import hashlib
    return hashlib.md5(open(path, 'rb').read()).hexdigest()[:8]


def write_ar_page(src, mv):
    """devices/ar/: what the B210 card's QR code opens on a phone. It goes straight to the live camera with the
    board floating in the middle of the screen, facing the viewer, leaning back slightly and turning slowly; it stays
    in the middle however the phone moves (screen-locked), and a drag turns it by hand. It is drawn with a phone
    camera's field of view at a distance where a real B210 would look the same size. A button opens the native AR
    (Scene Viewer / Quick Look) that puts it on the table at true size."""
    glb = re.search(r'src="\.\./(models/usrp-b210\.glb[^"]*)"', src).group(1)
    files = {}
    for pose in ('top', 'showcase'):
        g = os.path.join(ROOT, 'models', 'ar', f'b210-{pose}.glb')
        u = os.path.join(ROOT, 'models', 'ar', f'b210-{pose}.usdz')
        files[pose] = {'glb': f'{SITE}/models/ar/b210-{pose}.glb?v={_ver(g)}', 'usdz': f'../../models/ar/b210-{pose}.usdz?v={_ver(u)}'}
    page = """<!DOCTYPE html>
<html lang="zh-Hant"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover,user-scalable=no">
<meta name="theme-color" content="#000"><meta name="robots" content="noindex">
<title>USRP B210 · AR | GeoTrust - F459</title>
<link rel="icon" href="../../favicon.ico?v=logo2" sizes="any">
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
</style>
<script type="importmap">{"imports":{"three":"https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.module.js",
"three/addons/":"https://cdn.jsdelivr.net/npm/three@0.160.0/examples/jsm/"}}</script>
</head><body>
<video id="cam" playsinline muted autoplay></video>
<canvas id="gl"></canvas>
<div class="top"><b>USRP B210</b><span>F459 Lab · 1:1 還原 · 拖曳 360° 轉動 · 雙指縮放 · 點兩下復原</span></div>
<div id="msg">正在開啟相機…</div>
<div class="bot"><a id="place" href="#">放到桌上（實際尺寸）</a><button id="pause" class="alt" type="button">暫停旋轉</button><a class="alt" href="../">設備總覽</a></div>
<script type="module">
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

const MODEL = '__MODEL__';
const FILES = __FILES__;
const LEAN = 15 * Math.PI / 180;      // leaning back from facing the viewer, rear connectors (USB, DC, GPS, 10 MHz, PPS) pointing down
const SPIN = 2 * Math.PI / 10;        // one turn every 10 s
const VFOV = 62;                      // a phone's main camera, portrait, vertical field of view (deg)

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
const camera = new THREE.PerspectiveCamera(VFOV, 1, 0.01, 10);

const user = new THREE.Group();      // the viewer's own turning: a free trackball, any direction, all the way round
const spin = new THREE.Group();      // the slow turn about the screen's vertical axis
const tilt = new THREE.Group();      // the board facing the viewer, its rear connector edge pointing down
user.add(spin); spin.add(tilt); scene.add(user);
let radius = 0.09;

new GLTFLoader().load(MODEL, g => {
  const m = g.scene;
  const box = new THREE.Box3().setFromObject(m);
  const c = box.getCenter(new THREE.Vector3());
  m.position.sub(c);                                  // turn about its own middle
  radius = box.getSize(new THREE.Vector3()).length() / 2;
  tilt.add(m);
  // orient: board face (its +Y) toward the viewer leaning back by LEAN, the rear connector edge (USB 3.0, DC jack,
  // GPS / 10 MHz / PPS) straight down
  m.updateMatrixWorld(true);
  const rf = new THREE.Box3();
  m.traverse(o => { if (o.isMesh && /^(USB|DC jack|10MHz|PPS)/.test(o.name)) rf.expandByObject(o); });
  const up = new THREE.Vector3(0, 1, 0);
  const r = rf.isEmpty() ? new THREE.Vector3(0, 0, -1) : rf.getCenter(new THREE.Vector3());
  r.addScaledVector(up, -r.dot(up)).normalize();                       // rear-edge direction in the board's plane
  const sideM = new THREE.Vector3().crossVectors(up, r);
  const n = new THREE.Vector3(0, Math.sin(LEAN), Math.cos(LEAN));     // board face, toward the viewer
  const down = new THREE.Vector3(0, -Math.cos(LEAN), Math.sin(LEAN)); // rear edge: down (and a little forward)
  const sideW = new THREE.Vector3().crossVectors(n, down);
  const W = new THREE.Matrix4().makeBasis(down, n, sideW), B = new THREE.Matrix4().makeBasis(r, up, sideM);
  tilt.quaternion.setFromRotationMatrix(W.multiply(B.transpose()));
  fit();
}, undefined, () => { msg.textContent = '模型載入失敗，請重新整理。'; });

// distance: as far as a real board would be to fill about 70 % of the narrower side (at least 25 cm)
function fit() {
  const w = innerWidth, h = innerHeight;
  renderer.setSize(w, h, false);
  camera.aspect = w / h;
  const v = VFOV * Math.PI / 180, hf = 2 * Math.atan(Math.tan(v / 2) * camera.aspect);
  const narrow = Math.min(v, hf);
  baseD = Math.max(0.25, radius / (0.7 * Math.tan(narrow / 2)));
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
}
addEventListener('resize', fit);

// one finger (or mouse) drags to turn it any way, all the way round; two fingers pinch to zoom; wheel zooms; double tap resets
let dragging = false, lx = 0, ly = 0, paused = false;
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
canvas.addEventListener('pointerdown', e => {
  pts.set(e.pointerId, { x: e.clientX, y: e.clientY });
  try { canvas.setPointerCapture(e.pointerId); } catch (_) {}
  if (pts.size === 2) { dragging = false; pinch0 = dist(); zoom0 = zoom; }
  else if (pts.size === 1) {
    dragging = true; lx = e.clientX; ly = e.clientY;
    const now = performance.now();
    if (now - lastTap < 300) { zoom = 1; user.quaternion.identity(); applyZoom(); }
    lastTap = now;
  }
});
canvas.addEventListener('pointermove', e => {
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

let last = performance.now(), angle = 0;
renderer.setAnimationLoop(now => {
  const dt = Math.min(0.1, (now - last) / 1000); last = now;
  if (!dragging && pts.size < 2 && !paused) angle += SPIN * dt;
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
    + '&mode=ar_preferred&resizable=false&title=' + encodeURIComponent('USRP B210')
    + '#Intent;scheme=https;package=com.google.android.googlequicksearchbox;action=android.intent.action.VIEW;'
    + 'S.browser_fallback_url=' + encodeURIComponent(location.href) + ';end;';
} else place.style.display = 'none';
</script>
</body></html>
"""
    page = page.replace('__MODEL__', f'../../{glb}').replace('__FILES__', json.dumps(files))
    os.makedirs(os.path.dirname(AR_OUT), exist_ok=True)
    open(AR_OUT, 'w', encoding='utf-8').write(page)
    print(os.path.relpath(AR_OUT, ROOT))


if __name__ == '__main__':
    main()
