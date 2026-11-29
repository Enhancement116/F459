"""Writes models/studio.hdr: a small product-photography studio as an equirectangular HDR environment.

    python tools/build_studio_hdr.py

A large warm key softbox front right, a cooler fill on the left, a tall strip light behind for rim highlights and
an overhead panel, all with soft edges, in a near-black room with a dark grey desk underneath. Metals pick up the
softboxes as clean highlights; model-viewer can project the lower half as the floor (skybox-height).
No third-party image: every pixel is computed here.
"""
import math
import os

import numpy as np

W, H = 1024, 512
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'models', 'studio.hdr')

# direction for every pixel: azimuth 0 = towards -z (behind the model as model-viewer faces it), elevation up
u = (np.arange(W) + 0.5) / W
v = (np.arange(H) + 0.5) / H
az = (u - 0.5) * 2 * math.pi                    # -pi .. pi
el = (0.5 - v) * math.pi                        # +pi/2 (up) .. -pi/2 (down)
AZ, EL = np.meshgrid(az, el)
D = np.stack([np.cos(EL) * np.sin(AZ), np.sin(EL), -np.cos(EL) * np.cos(AZ)], -1)

img = np.zeros((H, W, 3), np.float32)
# the room: almost black walls, a little lighter towards the ceiling
img += (0.012 + 0.02 * np.clip(EL / (math.pi / 2), 0, 1))[..., None] * np.array([0.95, 1.0, 1.08])

# the desk: dark grey, with a faint fine grain and a soft falloff into the dark at the horizon
rng = np.random.default_rng(3)
grain = rng.normal(0, 1, (H, W)).astype(np.float32)
for _ in range(3):
    grain = (grain + np.roll(grain, 1, 0) + np.roll(grain, -1, 0) + np.roll(grain, 1, 1) + np.roll(grain, -1, 1)) / 5
below = EL < 0
pool = np.clip(-EL / (math.pi / 2), 0, 1) ** 2.2          # brightest straight under the product, dark at the edges
desk = (0.006 + 0.075 * pool) * (1 + 0.025 * grain)
img[below] = (desk[..., None] * np.array([0.92, 0.95, 1.0]))[below]


def softbox(az_c, el_c, w, h, radiance, colour, soft=0.18):
    """A rectangular light centred at (azimuth, elevation) in degrees, w x h degrees, with feathered edges."""
    a, e = math.radians(az_c), math.radians(el_c)
    dz = np.angle(np.exp(1j * (AZ - a)))         # wrapped azimuth difference
    x = dz * np.cos(EL) / math.radians(w / 2)
    y = (EL - e) / math.radians(h / 2)
    edge = lambda t: np.clip((1 - np.abs(t)) / soft, 0, 1)
    m = edge(x) * edge(y)
    m = m * m * (3 - 2 * m)
    img[...] += (m * radiance)[..., None] * np.array(colour, np.float32)


softbox(140, 32, 46, 30, 9.0, (1.0, 0.96, 0.9))     # key, front right (model-viewer's camera sits towards +z)
softbox(-130, 24, 38, 24, 2.2, (0.88, 0.94, 1.0))   # fill, front left
softbox(10, 22, 12, 44, 6.0, (1.0, 1.0, 1.0), 0.25) # rim strip, behind
softbox(0, 78, 70, 22, 2.6, (1.0, 1.0, 1.0), 0.3)   # overhead panel
softbox(-40, 10, 20, 8, 0.8, (1.0, 0.98, 0.95))     # a small kicker low behind left


def write_hdr(path, a):
    """Radiance RGBE, uncompressed scanlines."""
    mx = a.max(-1)
    e = np.where(mx > 1e-32, np.floor(np.log2(np.maximum(mx, 1e-32))) + 1, 0)
    scale = np.where(mx > 1e-32, 256.0 / np.exp2(e), 0)
    rgbe = np.zeros(a.shape[:2] + (4,), np.uint8)
    rgbe[..., :3] = np.clip(a * scale[..., None], 0, 255).astype(np.uint8)
    rgbe[..., 3] = np.where(mx > 1e-32, e + 128, 0).astype(np.uint8)
    with open(path, 'wb') as f:
        f.write(b'#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n')
        f.write(f'-Y {a.shape[0]} +X {a.shape[1]}\n'.encode())
        f.write(rgbe.tobytes())


write_hdr(OUT, img)
print(OUT, f'{os.path.getsize(OUT) // 1024} KB')
