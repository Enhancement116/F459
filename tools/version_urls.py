"""Give every model URL in tools/devices-3d.html a ?v=<content hash>, so browsers fetch a model again as soon
as its file changes instead of showing a cached copy.

    python -I tools/version_urls.py        (run after rebuilding any model)
"""
import hashlib
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
PAGE = os.path.join(HERE, 'devices-3d.html')


def main():
    s = open(PAGE, encoding='utf-8').read()
    n = 0

    def fix(m):
        nonlocal n
        attr, path = m.group(1), m.group(2)
        full = os.path.normpath(os.path.join(HERE, path))
        if not os.path.exists(full):
            return m.group(0)
        n += 1
        return f'{attr}="{path}?v={hashlib.md5(open(full, "rb").read()).hexdigest()[:8]}"'
    s = re.sub(r'(src)="(\.\./models/[^"?]+\.glb)(?:\?v=[0-9a-f]+)?"', fix, s)
    # model-viewer picks the HDR loader by the URL ending in .hdr, so environment maps get no query string
    s = re.sub(r'(environment-image="\.\./models/[^"?]+\.hdr)\?v=[0-9a-f]+"', lambda m: m.group(1) + chr(34), s)
    open(PAGE, 'w', encoding='utf-8').write(s)
    print(n, 'URLs versioned')


if __name__ == '__main__':
    main()
