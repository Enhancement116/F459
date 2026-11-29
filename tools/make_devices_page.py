"""Build the site page 設備總覽 (devices/index.html) from the 3D preview page tools/devices-3d.html.

    python -I tools/make_devices_page.py

Takes the preview's styles, content and script, scopes the styles to the page's own <main class="dv"> so they do
not touch the site's header and footer, and wraps everything in the site's shared head, header (with the
navigation, 設備總覽 marked as the current page) and footer, taken from team/index.html. Model paths stay
'../models/...', which is right from /devices/ too. Run again whenever tools/devices-3d.html changes.
"""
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


def write_ar_page(src, mv):
    """devices/ar/: the page the B210 card's QR code opens on a phone. Android goes straight into Google's AR
    viewer (Scene Viewer) at true size; iPhone / iPad get one big button into AR Quick Look (iOS asks for a tap)."""
    glb = re.search(r'src="\.\./(models/usrp-b210\.glb[^"]*)"', src).group(1)
    mv = mv.replace('../', '../../')
    file_url = f'{SITE}/{glb}'
    page = f'''<!DOCTYPE html>
<html lang="zh-Hant"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>USRP B210 · AR | GeoTrust - F459</title><meta name="robots" content="noindex">
<link rel="icon" href="../../favicon.ico?v=logo2" sizes="any">
{mv}
<style>
  html,body{{margin:0;height:100%;background:#0b1220;color:#e8eef7;font:15px/1.5 "Noto Sans TC",system-ui,sans-serif}}
  .wrap{{display:flex;flex-direction:column;height:100%}}
  header{{padding:14px 18px 6px}} h1{{margin:0;font-size:20px}} header p{{margin:4px 0 0;color:#9fb0c8;font-size:13px}}
  model-viewer{{flex:1;width:100%;background:radial-gradient(#26334a,#0b1220 70%)}}
  .go{{box-sizing:border-box;display:block;margin:12px 18px;padding:14px;border:0;border-radius:12px;background:#1a73e8;color:#fff;font:700 17px/1.2 inherit;width:calc(100% - 36px)}}
  .go[hidden]{{display:none}}
  footer{{padding:0 18px 16px;color:#9fb0c8;font-size:12px}} footer a{{color:#7fd1c7}}
</style></head><body><div class="wrap">
<header><h1>USRP B210 · AR</h1><p>100 × 154.7 mm，依實驗室這塊板子的照片 1:1 還原；放進 AR 是實際大小。</p></header>
<model-viewer id="mv" src="../../{glb}" alt="USRP B210 電路板 3D 模型" camera-controls auto-rotate
  camera-orbit="45deg 55deg auto" ar ar-modes="scene-viewer webxr quick-look" ar-scale="fixed" ar-placement="floor">
  <button slot="ar-button" class="go" type="button">開啟 AR，擺到桌上（實際尺寸）</button>
</model-viewer>
<p id="noar" class="go" style="background:#33415c;text-align:center" hidden>這個瀏覽器不支援 AR，可以直接旋轉上方的 3D 模型。</p>
<footer>Android 會自動開啟 Google 的 AR 檢視；iPhone／iPad 請點上方按鈕。<a href="../">回設備總覽</a></footer>
</div>
<script>
  // Android: straight into Scene Viewer at true size (once per visit, so Back from AR lands here, not in a loop)
  const fileUrl = {file_url!r};
  if (/Android/i.test(navigator.userAgent) && !sessionStorage.getItem('b210-ar')) {{
    sessionStorage.setItem('b210-ar', '1');
    const back = location.href.split('#')[0] + '#noauto';
    location.href = 'intent://arvr.google.com/scene-viewer/1.0?file=' + encodeURIComponent(fileUrl)
      + '&mode=ar_preferred&resizable=false&title=' + encodeURIComponent('USRP B210')
      + '#Intent;scheme=https;package=com.google.android.googlequicksearchbox;action=android.intent.action.VIEW;'
      + 'S.browser_fallback_url=' + encodeURIComponent(back) + ';end;';
  }}
  const mv = document.getElementById('mv');
  mv.addEventListener('load', () => {{ if (!mv.canActivateAR) document.getElementById('noar').hidden = false; }});
</script>
</body></html>
'''
    os.makedirs(os.path.dirname(AR_OUT), exist_ok=True)
    open(AR_OUT, 'w', encoding='utf-8').write(page)
    print(os.path.relpath(AR_OUT, ROOT))


if __name__ == '__main__':
    main()
