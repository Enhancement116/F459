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
    """devices/ar/: the page the B210 card's QR code opens on a phone. It goes straight into AR at true size:
    Android into Google's Scene Viewer, iPhone / iPad into AR Quick Look (a static .usdz, so no tap is needed).
    The AR files (tools/build_ar.py) are re-centred: the board's middle over the origin, its lowest point on the
    floor, so it lands under the phone's aiming point and rests on the table. Back on the page: a 3D view that stays
    centred on the board (no panning), turns to any angle, and buttons for the three AR poses."""
    mv = mv.replace('../', '../../')
    files = {}
    for pose, _ in AR_POSES:
        g = os.path.join(ROOT, 'models', 'ar', f'b210-{pose}.glb')
        u = os.path.join(ROOT, 'models', 'ar', f'b210-{pose}.usdz')
        files[pose] = (f'models/ar/b210-{pose}.glb?v={_ver(g)}', f'models/ar/b210-{pose}.usdz?v={_ver(u)}')
    js_files = json.dumps({k: {'glb': f'{SITE}/{g}', 'usdz': f'../../{u}'} for k, (g, u) in files.items()})
    pose_btns = ''.join(f'<a class="pose" data-pose="{k}" href="#"><img alt="" src="data:image/gif;base64,R0lGODlhAQABAAAAACw=">'
                        f'AR：{label}</a>' for k, label in AR_POSES)
    top_glb, top_usdz = files['top']
    page = f"""<!DOCTYPE html>
<html lang="zh-Hant"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>USRP B210 · AR | GeoTrust - F459</title><meta name="robots" content="noindex">
<link rel="icon" href="../../favicon.ico?v=logo2" sizes="any">
{mv}
<style>
  html,body{{margin:0;height:100%;background:#0b1220;color:#e8eef7;font:15px/1.5 "Noto Sans TC",system-ui,sans-serif}}
  .wrap{{display:flex;flex-direction:column;height:100%;height:100dvh}}
  header{{padding:12px 16px 4px}} h1{{margin:0;font-size:19px}} header p{{margin:3px 0 0;color:#9fb0c8;font-size:12.5px}}
  model-viewer{{flex:1;width:100%;min-height:0;background:radial-gradient(#26334a,#0b1220 70%);--poster-color:transparent}}
  .bar{{display:flex;flex-wrap:wrap;gap:8px;padding:8px 16px}}
  .bar button,.pose{{flex:1 1 auto;min-width:64px;padding:10px 8px;border:1px solid #33415c;border-radius:10px;background:#152036;color:#e8eef7;
    font:600 14px/1.2 inherit;text-align:center;text-decoration:none;cursor:pointer}}
  .bar button:active,.pose:active{{background:#22314f}}
  .pose{{background:#1a73e8;border-color:#1a73e8;color:#fff}} .pose img{{display:none}}
  .poses[hidden],#noar[hidden]{{display:none}}
  #noar{{margin:0 16px 8px;padding:10px;border-radius:10px;background:#33415c;font-size:13px;text-align:center}}
  footer{{padding:2px 16px 14px;color:#9fb0c8;font-size:12px}} footer a{{color:#7fd1c7}}
</style></head><body><div class="wrap">
<header><h1>USRP B210 · AR</h1><p>依實驗室這塊板子的照片 1:1 還原（板 100 × 154.7 mm，含接頭 176.9 mm）。AR 裡是實際大小，平放在桌面上、由接頭著地。</p></header>
<model-viewer id="mv" src="../../{top_glb}" ios-src="../../{top_usdz}" alt="USRP B210 電路板 3D 模型"
  camera-controls disable-pan touch-action="none" interaction-prompt="none"
  camera-target="0m 0.0085m 0m" camera-orbit="35deg 55deg 0.32m" field-of-view="30deg"
  min-camera-orbit="-Infinity 0deg 0.14m" max-camera-orbit="Infinity 180deg 0.7m"
  shadow-intensity="1" shadow-softness="0.6" exposure="1.05" environment-image="neutral"
  ar ar-modes="scene-viewer quick-look webxr" ar-scale="fixed" ar-placement="floor" xr-environment></model-viewer>
<div class="bar" aria-label="視角">
  <button type="button" data-orbit="35deg 55deg 0.32m">斜看</button>
  <button type="button" data-orbit="0deg 0.01deg 0.30m">俯視</button>
  <button type="button" data-orbit="0deg 88deg 0.30m">平視</button>
  <button type="button" data-orbit="0deg 179.99deg 0.30m">底面</button>
  <button type="button" data-turn="-45">↺ 45°</button>
  <button type="button" data-turn="45">45° ↻</button>
</div>
<div class="bar poses" hidden>{pose_btns}</div>
<p id="noar" hidden>這個瀏覽器不支援 AR；上方的 3D 模型可以拖曳轉到任何角度、雙指縮放。</p>
<footer>掃描 QR code 會直接開啟 AR；從 AR 回來後可以換另一個擺放方式再看。<a href="../">回設備總覽</a></footer>
</div>
<script>
  const FILES = {js_files};
  const ua = navigator.userAgent;
  const ios = /iPad|iPhone|iPod/.test(ua) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  const android = /Android/i.test(ua);
  const back = location.href.split('#')[0] + '#noauto';
  function androidUrl(pose) {{
    return 'intent://arvr.google.com/scene-viewer/1.0?file=' + encodeURIComponent(FILES[pose].glb)
      + '&mode=ar_preferred&resizable=false&enable_vertical_placement=' + (pose === 'upright')
      + '&title=' + encodeURIComponent('USRP B210')
      + '#Intent;scheme=https;package=com.google.android.googlequicksearchbox;action=android.intent.action.VIEW;'
      + 'S.browser_fallback_url=' + encodeURIComponent(back) + ';end;';
  }}
  const iosUrl = pose => FILES[pose].usdz + '#allowsContentScaling=0';

  // straight into AR when the page is opened (once per visit: coming back from AR lands on this page, not in a loop)
  if ((ios || android) && location.hash !== '#noauto' && !sessionStorage.getItem('b210-ar')) {{
    sessionStorage.setItem('b210-ar', '1');
    location.href = ios ? iosUrl('top') : androidUrl('top');
  }}

  // the three AR poses: plain AR links (rel="ar" is how Safari hands a .usdz to Quick Look)
  const poses = document.querySelector('.poses');
  if (ios || android) {{
    poses.hidden = false;
    for (const a of poses.querySelectorAll('a')) {{
      const pose = a.dataset.pose;
      if (ios) {{ a.rel = 'ar'; a.href = iosUrl(pose); }} else a.href = androidUrl(pose);
    }}
  }}

  // the 3D view: always centred on the board, any angle
  const mv = document.getElementById('mv');
  mv.addEventListener('load', () => {{ if (!ios && !android && !mv.canActivateAR) document.getElementById('noar').hidden = false; }});
  for (const b of document.querySelectorAll('.bar button')) {{
    b.addEventListener('click', () => {{
      if (b.dataset.orbit) mv.cameraOrbit = b.dataset.orbit;
      else {{
        const o = mv.getCameraOrbit();
        mv.cameraOrbit = `${{o.theta * 180 / Math.PI + Number(b.dataset.turn)}}deg ${{o.phi * 180 / Math.PI}}deg ${{o.radius}}m`;
      }}
      mv.cameraTarget = '0m 0.0085m 0m';
    }});
  }}
</script>
</body></html>
"""
    os.makedirs(os.path.dirname(AR_OUT), exist_ok=True)
    open(AR_OUT, 'w', encoding='utf-8').write(page)
    print(os.path.relpath(AR_OUT, ROOT))


if __name__ == '__main__':
    main()
