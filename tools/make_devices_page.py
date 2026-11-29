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


if __name__ == '__main__':
    main()
