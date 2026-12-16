#!/usr/bin/env python3
"""Generates terrain.bf: a random terrain generator written in Brainfuck.

The program builds a 64x64 height map inside the frame buffer, colours it, shows it with #,
then waits. Press Space or R for a new world. It works like this:

  1. Block noise: 64 random heights (one per 8x8 block) from a 8 bit LCG, s = 77 s + 11.
  2. Fill: every block takes the height of its top left pixel.
  3. Smooth: several sweeps of  h = (left + right + up + down + 2) / 4.
  4. Colour: height // BAND picks water, sand, grass, forest, rock or snow.

Height is kept in the R cell of every pixel. The G cell holds a small code that tells the
sweeps what to do and when to stop, and the B cells of the pixel and its neighbours are
scratch space. Loops sweep the pointer across the map with fixed offsets. Everything is
plain Brainfuck plus # to show the frame. The Python only writes the Brainfuck."""
import re
from contextlib import contextmanager

PASSES = 5                     # smoothing sweeps
BAND = 8                       # height units per colour band
PALETTE = [                    # (R, G, B) per band, low to high
    (0, 0, 110),               # deep water
    (0, 40, 170),              # water
    (0, 110, 220),             # shallow water
    (230, 210, 130),           # sand
    (60, 160, 50),             # grass
    (20, 100, 30),             # forest
    (120, 110, 100),           # rock
    (245, 245, 250),           # snow
]
SEED0 = 37                     # seed before the first key press

PIX = 64 * 64
ANGLE = PIX * 3
NEW, SEED, WAIT, FOREVER = ANGLE + 8, ANGLE + 9, ANGLE + 10, ANGLE + 11   # cells after the frame buffer


def RC(i): return 3 * i
def GC(i): return 3 * i + 1
def BC(i): return 3 * i + 2


class P:
    """Brainfuck writer that keeps track of where the pointer is."""

    def __init__(self):
        self.out, self.ptr = [], 0

    def note(self, text):
        self.out.append("\n" + re.sub(r"[+\-<>\[\],.#{}@$=]", " ", text) + "\n")

    @staticmethod
    def run(ch, n):
        """n copies of ch; long runs use the compiler's repeat syntax, for example >{300}."""
        return ch * n if n <= 6 else f"{ch}{{{n}}}"

    def g(self, a):
        d = a - self.ptr
        if d:
            self.out.append(self.run(">" if d > 0 else "<", abs(d)))
        self.ptr = a

    def add(self, a, n=1): self.g(a); self.out.append(self.run("+", n))
    def sub(self, a, n=1): self.g(a); self.out.append(self.run("-", n))
    def clr(self, a): self.g(a); self.out.append("[-]")

    def copy(self, src, dst):
        """tape[dst] = tape[src], no loop. The distance must be within -256..4095."""
        d = dst - src
        assert -256 <= d <= 4095, "copy distance %d" % d
        self.g(src); self.out.append("=" if d == 1 else "={%d}" % d)

    def load(self, a):
        """Indirect load: tape[a+3] = tape[24 bit big endian address held in cells a, a+1, a+2]."""
        self.g(a); self.out.append("@")

    def store(self, a):
        """Indirect store: tape[address held in cells a, a+1, a+2] = tape[a+3]."""
        self.g(a); self.out.append("$")

    def setc(self, a, n):
        """Add constant n (mod 256) to cell a, using minus for large values."""
        n &= 255
        self.g(a); self.out.append(self.run("+", n) if n <= 128 else self.run("-", 256 - n))

    @contextmanager
    def loop(self, a):
        self.g(a); self.out.append("[")
        yield
        self.g(a); self.out.append("]")

    def move(self, src, dsts):
        with self.loop(src):
            self.sub(src)
            for d in dsts:
                self.add(d)

    def halve(self, a, res, t, e):
        """res += a // 2, a becomes 0. t and e are zero scratch cells."""
        with self.loop(a):
            self.sub(a); self.add(e)
            with self.loop(t):
                self.sub(t); self.sub(e); self.add(res)
            with self.loop(e):
                self.sub(e); self.add(t)
        self.clr(t)

    def rolled(self, start, iters, body, stride=3):
        """Run body once per pixel. start is the G cell of the first pixel. Inside body every
        address is an offset from the current pixel's G cell, and the loop stops when it
        reaches a pixel whose G cell is zero."""
        self.g(start); self.out.append("[")
        self.ptr = 0
        body()
        self.g(stride); self.out.append("]")
        self.ptr = start + stride * iters


# offsets inside a rolled body, relative to the G cell of the current pixel
R, G, B = -1, 0, 1
LEFT, RIGHT, UP, DOWN = -4, 2, -193, 191          # R cells of the four neighbours
B_PREV, B_NEXT, B_NEXT2 = -2, 4, 7                # B cells of the previous and next pixels


def fill_body(p):
    x, f1, f2, tmp = 1, 4, 7, 10
    p.move(G, [x, tmp])                            # copy the code in G into x
    p.move(tmp, [G])
    p.sub(x)                                       # x = code - 1: 0 up, 1 left, 2 keep
    p.add(f1)
    with p.loop(x):
        p.sub(f1); p.sub(x)
        p.add(f2)
        with p.loop(x):
            p.sub(x); p.sub(f2)
        with p.loop(f2):                           # left
            p.sub(f2)
            p.clr(R)
            p.move(LEFT, [R, tmp])
            p.move(tmp, [LEFT])
    with p.loop(f1):                               # up
        p.sub(f1)
        p.clr(R)
        p.move(UP, [R, tmp])
        p.move(tmp, [UP])


def smooth_body(p):
    a, b, t, e = B, B_PREV, B_NEXT, B_NEXT2
    p.clr(R)
    for n in (LEFT, RIGHT, UP, DOWN):
        p.move(n, [a, b])                          # add the neighbour into a, keep it in b
        p.move(b, [n])
    p.add(a, 2)                                    # rounding
    p.halve(a, b, t, e)
    p.halve(b, R, t, e)


def colour_body(p):
    band, d, w, z = B, 4, 7, 10
    btmp = 13 + 3 * len(PALETTE)               # holds the blue value until the very end
    flags = [13 + 3 * k for k in range(len(PALETTE) - 1)]
    p.add(d, BAND)
    with p.loop(R):                                # band = height // BAND, one unit at a time
        p.sub(R); p.sub(d); p.add(z)
        with p.loop(d):
            p.sub(z)
            with p.loop(d):
                p.sub(d); p.add(w)
        p.move(w, [d])
        with p.loop(z):
            p.sub(z); p.add(band); p.add(d, BAND)
    p.clr(d)
    p.clr(G)

    def paint(k):
        r, g, bl = PALETTE[k]
        p.setc(R, r); p.setc(G, g); p.setc(btmp, bl)

    def pick(level):                               # band holds (band - level) here
        if level == len(PALETTE) - 1:
            p.clr(band)                                # last band is also the clamp
            paint(level)
            return
        f = flags[level]
        p.add(f)
        with p.loop(band):
            p.sub(f); p.sub(band)
            pick(level + 1)
        with p.loop(f):
            p.sub(f)
            paint(level)
    pick(0)
    p.move(btmp, [band])


def start_screen(p):
    p.setc(SEED, SEED0)
    p.note("Start screen: blank until Space or R, the seed counts frames meanwhile")
    p.add(WAIT)
    with p.loop(WAIT):
        p.out.append("#")
        p.add(SEED)
        with p.loop(NEW):
            p.sub(NEW); p.sub(WAIT)
    p.add(FOREVER)


def wait_for_key(p):
    p.add(WAIT)
    with p.loop(WAIT):
        p.out.append("#")
        p.add(SEED)                                # seed ticks up once per frame while waiting
        with p.loop(NEW):
            p.sub(NEW); p.sub(WAIT)


def world_heights(p):
    """Leaves a smoothed height map in the R cell of every pixel (0..63)."""
    p.note("Clear the frame buffer")
    for a in range(PIX * 3):
        p.clr(a)

    p.note("Block noise: one random height per 8 by 8 block")
    prev = None
    for br in range(8):
        for bc in range(8):
            pk = (8 * br) * 64 + 8 * bc
            s, t1 = BC(pk), GC(pk)
            if prev is None:
                p.move(SEED, [s])
            else:
                p.move(BC(prev), [s])
            with p.loop(s):                    # t1 = 77 * s
                p.sub(s); p.add(t1, 77)
            p.add(t1, 11)
            p.move(t1, [s])                    # s = 77 s + 11, the new random state
            a, t0 = GC(pk + 1), BC(pk + 1)
            p.move(s, [a, t0])
            p.move(t0, [s])
            p.halve(a, RC(pk + 1), GC(pk + 2), BC(pk + 2))
            p.halve(RC(pk + 1), RC(pk), GC(pk + 2), BC(pk + 2))   # height = state // 4
            prev = pk
    p.move(BC(prev), [SEED])

    p.note("Sweep codes in the G cells: 1 copy from above, 2 copy from the left, 3 keep")
    for i in range(4032):
        r, c = divmod(i, 64)
        p.add(GC(i), (3 if c % 8 == 0 else 2) if r % 8 == 0 else 1)

    p.note("Fill each block with the height of its top left pixel")
    p.rolled(GC(0), 4032, lambda: fill_body(p))

    p.note("Top and bottom rows are sea")
    for i in list(range(64)) + list(range(4032, 4096)):
        p.clr(RC(i))

    for n in range(PASSES):
        p.note(f"Smoothing sweep {n + 1}")
        p.rolled(GC(64), 3968, lambda: smooth_body(p))


def build():
    p = P()
    p.note("Terrain generator: press Space or R for a new world")
    start_screen(p)
    with p.loop(FOREVER):
        world_heights(p)

        p.note("Colour by height")
        p.rolled(GC(0), 4032, lambda: colour_body(p))
        for i in range(4032, 4096):
            for ch in range(3):
                p.setc(3 * i + ch, PALETTE[0][ch])

        p.note("Show the world and wait for Space or R, the seed counts frames meanwhile")
        wait_for_key(p)

    return finish(p)


def finish(p):
    text = "".join(p.out)
    lines, cur, inside = [], "", False
    for i, ch in enumerate(text):
        if ch == "\n":
            lines.append(cur); cur = ""
            continue
        cur += ch
        inside = True if ch == "{" else False if ch == "}" else inside
        nxt = text[i + 1] if i + 1 < len(text) else ""
        if len(cur) >= 100 and not inside and nxt != "{":   # wrap long lines, never inside or before {..}
            lines.append(cur); cur = ""
    lines.append(cur)
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    text = build()
    open("terrain.bf", "w").write(text)
    print("wrote terrain.bf,", len(text) // 1024, "KB")
