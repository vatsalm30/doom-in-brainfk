"""Reference model of the Brainfuck fly-over renderer (voxel space, Comanche style).

World: the smoothed 64x64 height map from the terrain generator, with the sea raised to level SEA.
Camera: map cell (X, Y), looking along direction m (0..127, 128 directions around the circle).
32 rays, one per direction m-16 .. m+15, each drawn 2 pixels wide, so the view is 64 pixels wide.
A ray walks 15 steps out. Steps are drawn far to near; a step paints a strip from the bottom of
the screen up to the terrain top. The strip is T = K(z) + (h * mz(z)) // 8 rows tall, which fakes
perspective with a few fixed scales. Pixels are colour numbers: 0 sky, then 4 fog levels for each
of the terrain bands 2..7."""
import math
import gen_terrain as gt

SEA = 23
NDIR, RAYS, ZMAX, PITCH = 128, 32, 15, 320
CAM_MIN, CAM_MAX = 16, 47
SKY = (110, 160, 230)
FOG = (0, 15, 30, 45)          # percent of the sky colour mixed in, per fog level


def rnd(x): return int(math.floor(x + 0.5))
def vec(dd, z):
    th = 2 * math.pi * dd / NDIR
    return rnd(z * math.cos(th)), rnd(z * math.sin(th))
def hz(z): return min(63, 26 + rnd(38 / z))
def K(z): return 64 - hz(z)
def mz(z): return 6 if z <= 2 else 5 if z <= 4 else 4 if z <= 6 else 3 if z <= 9 else 2 if z <= 12 else 1
def fog(z): return 0 if z <= 4 else 1 if z <= 8 else 2 if z <= 12 else 3
def colour_index(b, z): return 1 + 4 * (b - 2) + fog(z)


def palette():
    pal = [SKY]
    for b in range(2, 8):
        for f in range(4):
            c = gt.PALETTE[b]
            pal.append(tuple((c[k] * (100 - FOG[f]) + SKY[k] * FOG[f]) // 100 for k in range(3)))
    return pal


def clamp_map(h):
    """Height above the sea, 0..40."""
    return [max(v - SEA, 0) for v in h]


def render(hm, X, Y, m):
    """hm is the clamped 64x64 map. Returns the 64x64 window of colour numbers."""
    buf = [[0] * PITCH for _ in range(64)]
    for c in range(RAYS):
        dd = (m - 16 + c) % NDIR
        cols = [2 * dd] + ([2 * dd + 256] if dd < 32 else [])
        for col in cols:
            for r in range(64):
                buf[r][col] = buf[r][col + 1] = 0
        for z in range(ZMAX, 0, -1):
            dx, dy = vec(dd, z)
            h = hm[(Y + dy) * 64 + X + dx]
            T = K(z) + ((h * mz(z)) >> 3)
            idx = colour_index((h + SEA) >> 3, z)
            for col in cols:
                for r in range(64 - T, 64):
                    buf[r][col] = buf[r][col + 1] = idx
    start = (2 * m - 32) % 256
    return [[buf[r][start + c] for c in range(64)] for r in range(64)]
