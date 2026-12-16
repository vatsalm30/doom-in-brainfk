"""Reference model of the Brainfuck Doom style raycaster (gen_doom.py).

The level is 16 x 12 cells, each cell is a 4 x 4 block of the 64 wide grid (grid cell = 1 map
unit, the tape holds one byte per grid cell, row stride 64). The camera is at an integer grid
cell (X, Y) plus a fraction that only matters for movement. 32 rays, one per view direction
m-16 .. m+15 (128 directions in a circle), each drawn 2 pixels wide. A ray steps 1 grid cell at a
time up to 32 cells and stops at the first non zero cell. Wall half height comes from the hit
distance s, divided by cos of the angle between the ray and the view centre (no fisheye)."""
import json, math, os

LEVEL = [
    "1111111111111111",
    "1....1.......2.1",
    "1....1.......2.1",
    "1....1...22..2.1",
    "1.......3......1",
    "1..1111.3..2...1",
    "1..1....3..2...1",
    "1..1....3..2.2.1",
    "1......333.....1",
    "1..2222........1",
    "1..............1",
    "1111111111111111",
]
NDIR, RAYS, STEPS, PITCH = 128, 32, 32, 320
START = (10, 10, 0)            # X, Y, m
LEVEL_FILE = None              # set below when a level.json from wad2level.py exists
if os.path.exists("level.json"):
    LEVEL_FILE = json.load(open("level.json"))
    START = tuple(LEVEL_FILE["start"])
WALL_RGB = {1: (170, 45, 35), 2: (150, 150, 150), 3: (50, 95, 185)}
SHADE = (100, 75, 55, 40)      # percent brightness per fog level


def rnd(x): return int(math.floor(x + 0.5))
def vec(dd, s):
    th = 2 * math.pi * dd / NDIR
    return rnd(s * math.cos(th)), rnd(s * math.sin(th))
def hd(s): return min(22, rnd(120 / s))
def fog(s): return 0 if s <= 8 else 1 if s <= 16 else 2 if s <= 24 else 3
def sc(c): return rnd(16 / math.cos((c - 15.5) * 2 * math.pi / NDIR))
def bg(r): return 0 if r < 32 else 1 if r < 44 else 2 if r < 56 else 3


def grid():
    if LEVEL_FILE:
        return LEVEL_FILE["grid"] + [0] * (4096 - len(LEVEL_FILE["grid"]))
    g = [0] * 4096
    for ly, row in enumerate(LEVEL):
        assert len(row) == 16
        for lx, ch in enumerate(row):
            if ch != ".":
                for y in range(4):
                    for x in range(4):
                        g[(4 * ly + y) * 64 + 4 * lx + x] = int(ch)
    return g


def palette():
    pal = [(45, 45, 65), (55, 45, 35), (80, 63, 45), (105, 82, 58)]
    for t in (1, 2, 3):
        for f in range(4):
            pal.append(tuple(WALL_RGB[t][k] * SHADE[f] // 100 for k in range(3)))
    return pal


def half_height(h, scv):
    return (((h >> 1) * scv) + (((h & 1) * scv) >> 1)) >> 3


def render(g, X, Y, m):
    buf = [[bg(r) for _ in range(PITCH)] for r in range(64)]
    for c in range(RAYS):
        dd = (m - 16 + c) % NDIR
        cols = [2 * dd] + ([2 * dd + 256] if dd < 32 else [])
        for s in range(1, STEPS + 1):
            dx, dy = vec(dd, s)
            i = (Y + dy) * 64 + X + dx
            v = g[i] if 0 <= i < 4096 else 0
            if v:
                half = half_height(hd(s), sc(c))
                idx = 4 * v + fog(s)
                for col in cols:
                    for r in range(32 - half, 32 + half):
                        buf[r][col] = buf[r][col + 1] = idx
                break
    start = (2 * m - 32) % 256
    return [[buf[r][start + cc] for cc in range(64)] for r in range(64)]
