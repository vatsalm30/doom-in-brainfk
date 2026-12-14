#!/usr/bin/env python3
"""Generates fly.bf: a Comanche style voxel fly-over written in Brainfuck.

Controls: W A S D move (A and D strafe), the mouse turns the camera (click the window to capture
the mouse), Space or R makes a new world, Esc quits. See fly_model.py for the algorithm.

How it works
  * The height map lives in the R cells of the old 64x64 frame buffer, 3 cells per map cell and
    192 per row, so the camera at map cell (X, Y) is at tape cell M = 3 X + 192 Y.
  * A pointer can only reach a variable place by walking, so every frame the pointer walks from
    a scratch sheet origin to p = S0 + M, carrying X, Y and the view angle with it. The sheet is
    empty, so the carried cells never disturb the map. At p the renderer uses fixed offsets only:
    the map is at p - S0 + (3 dx + 192 dy), the picture is built 1000 cells above p.
  * Which of the 128 view directions a ray uses is chosen by a nested if chain, and each
    direction has its own straight line code with the exact map offsets of its 15 steps.
  * The picture is a 320 pixel wide strip of colour numbers (one byte per pixel) covering all view
    directions. The runtime is told where the strip is and which 64 columns to show, so turning
    the camera is just a different start column, and the runtime turns colour numbers into RGB."""
import gen_terrain as gt
import fly_model as fm
from gen_terrain import P, RC, GC, BC, PIX, WAIT, FOREVER, NEW, SEED, ANGLE

# runtime cells
MODE, OFFH, OFFL, COLS, MOUSE, PAL = ANGLE + 16, ANGLE + 17, ANGLE + 18, ANGLE + 19, ANGLE + 20, ANGLE + 22
KEYS = ANGLE + 1                                       # W, S, A, D
# camera state and scratch in the control area
XC, YC, MC, FXC, FYC = 12400, 12401, 12402, 12403, 12404
TMP = [12410 + i for i in range(40)]                   # scratch cells, all zero between uses
S0, SH, CO = 12600, 1000, 21500                        # walker origin, picture offset, carry offset
INIT = (32, 32, 0)


def px(r, c): return SH + fm.PITCH * r + c


# ---------------------------------------------------------------- small helpers
def copy(p, src, dsts, t):
    """dsts += src, src is kept. t is a zero scratch cell."""
    p.move(src, list(dsts) + [t])
    p.move(t, [src])


def satdec(p, a, f, f2):
    """a = max(a - 1, 0). f, f2 are zero scratch cells."""
    p.move(a, [f, f2]); p.move(f2, [a])
    with p.loop(f):
        p.clr(f); p.sub(a)


# ---------------------------------------------------------------- world and map
def clamp_body(p):
    """map cell = max(height - 23, 0), computed in the pixel's own B cells."""
    s, f, f2 = 1, 4, 7
    p.move(-1, [s])
    for _ in range(fm.SEA):
        satdec(p, s, f, f2)
    p.move(s, [-1])


def set_palette(p):
    for i, c in enumerate(fm.palette()):
        for k in range(3):
            p.add(PAL + 3 * i + k, c[k])


# ---------------------------------------------------------------- walking
def walk_out(p):
    """Anchor frame (absolute cells) -> p frame (cells relative to p). Pointer ends at p + 1."""
    copy(p, XC, [S0 + 0, S0 + 2], TMP[0])
    copy(p, YC, [S0 + 1, S0 + 3], TMP[0])
    copy(p, MC, [S0 + 4], TMP[0])
    p.g(S0); p.out.append("["); p.ptr = 0            # x steps: carry the five cells 3 along
    p.sub(0)
    for k in (4, 3, 2, 1, 0):
        p.move(k, [k + 3])
    p.g(3); p.out.append("]")
    p.ptr = 0
    p.g(1); p.out.append("["); p.ptr = 0              # y steps: carry yc, X, Y, m 192 along
    p.sub(0)
    for k in (3, 2, 1, 0):
        p.move(k, [k + 192])
    p.g(192); p.out.append("]")
    p.ptr = 1                                         # now relative to p: yc at 1, X 2, Y 3, m 4


def walk_back(p):
    """p frame -> anchor frame. Leaves the payload cleared."""
    t = 5
    p.move(2, [0, t]); p.move(t, [2])                 # xc = X again
    p.move(3, [1, t]); p.move(t, [3])                 # yc = Y again
    p.g(1); p.out.append("["); p.ptr = 0
    p.sub(0)
    for k in (-1, 0, 1, 2, 3):
        p.move(k, [k - 192])
    p.g(-192); p.out.append("]")
    p.ptr = 1                                         # relative to the cell xc was moved to
    p.g(0); p.out.append("["); p.ptr = 0
    p.sub(0)
    for k in (0, 1, 2, 3, 4):
        p.move(k, [k - 3])
    p.g(-3); p.out.append("]")
    p.ptr = S0
    for k in range(5):
        p.clr(S0 + k)


# ---------------------------------------------------------------- rendering (p frame)
CM, CC, CD, CW, DC, FL, TT = 10, 11, 12, 13, 14, 15, 16
H, HC, PP, O1, O2, O3, TS, ES, B1, B2, B3 = 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50
T1, U1, T2, U2, FB = 52, 53, 54, 55, 56


def strip(p, col, idx, ts, us):
    """Paint colour number idx from the bottom row up T rows in pixel columns col and col + 1.
    T is in cell ts, a copy of it in us. Both are carried up the picture one row at a time, then
    U carries the pointer back down."""
    q = px(63, col) + CO
    p.move(ts, [q]); p.move(us, [q + 1])
    p.g(q); p.out.append("["); p.ptr = 0              # paint a row, carry T and U one row up
    for k in (-CO, -CO + 1):
        p.clr(k); p.setc(k, idx)
    p.sub(0)
    p.move(0, [-fm.PITCH]); p.move(1, [1 - fm.PITCH])
    p.g(-fm.PITCH); p.out.append("]")
    p.ptr = 0                                          # at the top row's T cell, U is next to it
    p.g(1); p.out.append("[")                          # walk back down, carrying U
    p.sub(1)
    p.move(1, [1 + fm.PITCH])
    p.g(1 + fm.PITCH); p.out.append("]")
    p.ptr = q + 1


def ray_block(p, dd):
    cols = [2 * dd] + ([2 * dd + 256] if dd < 32 else [])
    for col in cols:
        for r in range(64):
            p.clr(px(r, col)); p.clr(px(r, col + 1))
    for z in range(fm.ZMAX, 0, -1):
        dx, dy = fm.vec(dd, z)
        copy(p, -S0 + 3 * dx + 192 * dy, [H], TT)
        copy(p, H, [HC], TT)
        with p.loop(H):
            p.sub(H); p.add(PP, fm.mz(z))
        p.halve(PP, O1, TS, ES); p.halve(O1, O2, TS, ES); p.halve(O2, O3, TS, ES)
        tcells = [T1, U1] + ([T2, U2] if len(cols) > 1 else [])
        p.move(O3, tcells)
        for c in tcells:
            p.add(c, fm.K(z))
        p.add(HC, fm.SEA)
        p.halve(HC, B1, TS, ES); p.halve(B1, B2, TS, ES); p.halve(B2, B3, TS, ES)

        def pick(b):                                   # B3 holds (band - b)
            if b == 8:
                return
            p.add(FB)
            with p.loop(B3):
                p.sub(FB); p.sub(B3)
                pick(b + 1)
            with p.loop(FB):
                p.sub(FB)
                if b >= 2:
                    idx = fm.colour_index(b, z)
                    strip(p, cols[0], idx, T1, U1)
                    if len(cols) > 1:
                        strip(p, cols[1], idx, T2, U2)
        pick(0)


def dec_wrap(p, cd, cw):
    """cd = cd - 1 mod 128, cw = 127 - cd."""
    a, f, g, t = 20, 21, 22, 23
    copy(p, cd, [a], t)
    p.add(f)
    with p.loop(a):
        p.clr(a); p.sub(f); p.add(g)
    with p.loop(f):
        p.sub(f); p.add(cd, 127); p.clr(cw)
    with p.loop(g):
        p.sub(g); p.sub(cd); p.add(cw)


def inc_wrap(p, cd, cw):
    """cd = cd + 1 mod 128, cw = 127 - cd."""
    a, f, g, t = 20, 21, 22, 23
    copy(p, cw, [a], t)
    p.add(f)
    with p.loop(a):
        p.clr(a); p.sub(f); p.add(g)
    with p.loop(f):
        p.sub(f); p.clr(cd); p.add(cw, 127)
    with p.loop(g):
        p.sub(g); p.add(cd); p.sub(cw)


def render(p):
    """p frame. The view angle m is in cell 4."""
    AA = 24
    copy(p, 4, [CD], TT)
    p.add(CW, 127)
    copy(p, 4, [AA], TT)
    with p.loop(AA):
        p.sub(AA); p.sub(CW)
    for _ in range(16):
        dec_wrap(p, CD, CW)
    p.add(CC, fm.RAYS)
    with p.loop(CC):
        copy(p, CD, [DC], TT)

        def level(i):
            if i == fm.NDIR:
                return
            p.add(FL)
            with p.loop(DC):
                p.sub(FL); p.sub(DC)
                level(i + 1)
            with p.loop(FL):
                p.sub(FL)
                ray_block(p, i)
        level(0)
        p.sub(CC)
        inc_wrap(p, CD, CW)
    p.clr(CD); p.clr(CW)


# ---------------------------------------------------------------- the frame, at the anchor
def inc16(p, lo, hi, a, f):
    p.add(lo)
    copy(p, lo, [a], TT_A)
    p.add(f)
    with p.loop(a):
        p.clr(a); p.sub(f)
    with p.loop(f):
        p.sub(f); p.add(hi)


TT_A = TMP[0]


def set_view(p):
    """OFF = S0 + SH + 3 X + 192 Y, COLSTART = 2 m - 32 (mod 256)."""
    a, f, n, q, r, d, w, z = TMP[1:9]
    base = S0 + SH
    p.clr(OFFH); p.clr(OFFL)
    p.add(OFFH, base >> 8); p.add(OFFL, base & 255)
    copy(p, XC, [n], TT_A)
    with p.loop(n):
        p.sub(n)
        for _ in range(3):
            inc16(p, OFFL, OFFH, a, f)
    copy(p, YC, [n, n, n], TT_A)                       # n = 3 Y, then 192 Y = 64 n
    p.add(d, 4)
    with p.loop(n):                                    # q = n div 4, r = n mod 4
        p.sub(n); p.add(r); p.sub(d); p.add(z)
        with p.loop(d):
            p.sub(z)
            with p.loop(d):
                p.sub(d); p.add(w)
        p.move(w, [d])
        with p.loop(z):
            p.sub(z); p.add(q); p.clr(r); p.add(d, 4)
    p.clr(d)
    p.move(q, [OFFH])
    with p.loop(r):
        p.sub(r)
        for _ in range(64):
            inc16(p, OFFL, OFFH, a, f)
    p.clr(COLS)
    copy(p, MC, [COLS, COLS], TT_A)
    p.setc(COLS, -32)


# ---------------------------------------------------------------- input, at the anchor
SPEED = 51                                              # 51/256 of a cell per frame
MB = 12440                                              # mouse accumulator, biased by 128
IA, IB, IC, ID, IE, IF, IG, IH = [12450 + i for i in range(8)]
VXM, VXS, VYM, VYS = 12460, 12461, 12462, 12463         # forward vector: magnitude, 1 if negative
DCm, FLm = 12464, 12465


def satdec_n(p, a, n, f, f2):
    for _ in range(n):
        satdec(p, a, f, f2)


def m_inc(p):
    """m = (m + 1) mod 128"""
    copy(p, MC, [IA], IG)
    satdec_n(p, IA, 126, IE, IF)                       # IA > 0 only if m == 127
    p.add(IB)
    with p.loop(IA):
        p.clr(IA); p.sub(IB); p.clr(MC)
    with p.loop(IB):
        p.sub(IB); p.add(MC)


def m_dec(p):
    """m = (m - 1) mod 128"""
    copy(p, MC, [IA], IG)
    p.add(IB)
    with p.loop(IA):
        p.clr(IA); p.sub(IB)
    with p.loop(IB):
        p.sub(IB); p.add(MC, 128)                      # 0 -> 127 (mod 256 after the minus)
    p.sub(MC)


def mouse(p):
    """B += dx (wraps), then every 4 counts of B away from 128 turn the camera one step."""
    p.move(MOUSE, [MB])
    p.add(IC)
    with p.loop(IC):
        p.clr(IC)
        copy(p, MB, [IA], IG)
        satdec_n(p, IA, 124, IE, IF)                   # IA == 0  <=>  B <= 124  (turn left)
        p.add(ID)
        with p.loop(IA):
            p.clr(IA); p.sub(ID)
        with p.loop(ID):
            p.sub(ID); p.add(MB, 4); m_dec(p); p.add(IC)
        copy(p, MB, [IA], IG)
        satdec_n(p, IA, 131, IE, IF)                   # IA > 0  <=>  B >= 132  (turn right)
        with p.loop(IA):
            p.clr(IA); p.sub(MB, 4); m_inc(p); p.add(IC)


def forward(p):
    """VXM VXS VYM VYS = round(SPEED * (cos, sin)) of direction m, by 128 way dispatch."""
    import math
    copy(p, MC, [DCm], IG)

    def level(i):
        if i == fm.NDIR:
            return
        p.add(FLm)
        with p.loop(DCm):
            p.sub(FLm); p.sub(DCm)
            level(i + 1)
        with p.loop(FLm):
            p.sub(FLm)
            th = 2 * math.pi * i / fm.NDIR
            for mag, sg, v in ((VXM, VXS, SPEED * math.cos(th)), (VYM, VYS, SPEED * math.sin(th))):
                r = fm.rnd(v)
                p.clr(mag); p.clr(sg)
                p.add(mag, abs(r))
                if r < 0:
                    p.add(sg)
    level(0)


def dec16(p, lo, hi):
    p.add(IA)                                          # IA = 1 if lo == 0 (borrow)
    copy(p, lo, [IB], IG)
    with p.loop(IB):
        p.clr(IB); p.sub(IA)
    with p.loop(IA):
        p.sub(IA); p.sub(hi)
    p.sub(lo)


def inc16c(p, lo, hi):
    p.add(lo)
    copy(p, lo, [IB], IG)
    p.add(IA)                                          # IA = 1 if lo wrapped to 0 (carry)
    with p.loop(IB):
        p.clr(IB); p.sub(IA)
    with p.loop(IA):
        p.sub(IA); p.add(hi)


def apply(p, key, mag, sign, flip, lo, hi):
    """If key is held, move lo.hi by +-mag/256, negative when sign xor flip."""
    k, n, neg, e = IH, 12470, 12471, 12472
    copy(p, key, [k], IG)
    with p.loop(k):
        p.clr(k)
        copy(p, mag, [n], IG)
        copy(p, sign, [neg], IG)
        if flip:                                       # neg = 1 - neg
            p.add(e)
            with p.loop(neg):
                p.clr(neg); p.sub(e)
            p.move(e, [neg])
        p.add(e)
        with p.loop(neg):
            p.clr(neg); p.sub(e)
            with p.loop(n):
                p.sub(n); dec16(p, lo, hi)
        with p.loop(e):
            p.sub(e)
            with p.loop(n):
                p.sub(n); inc16c(p, lo, hi)
        p.clr(n)


def clamp_cam(p, ic, fc):
    """Keep the integer part in [16, 47]: it can only fall to 15 or rise to 48 in one frame."""
    for bad, ok, frac in ((15, 16, 0), (48, 47, 255)):
        t, f = 12473, 12474
        copy(p, ic, [t], IG)
        p.sub(t, bad)
        p.add(f)
        with p.loop(t):
            p.clr(t); p.sub(f)
        with p.loop(f):
            p.sub(f)
            p.clr(ic); p.add(ic, ok)
            p.clr(fc); p.add(fc, frac)


def move_cam(p):
    forward(p)
    K_W, K_S, K_A, K_D = KEYS, KEYS + 1, KEYS + 2, KEYS + 3
    for key, ax, ay in ((K_W, False, False), (K_S, True, True)):
        apply(p, key, VXM, VXS, ax, FXC, XC)
        apply(p, key, VYM, VYS, ay, FYC, YC)
    apply(p, K_D, VYM, VYS, True, FXC, XC); apply(p, K_D, VXM, VXS, False, FYC, YC)
    apply(p, K_A, VYM, VYS, False, FXC, XC); apply(p, K_A, VXM, VXS, True, FYC, YC)
    p.clr(VXM); p.clr(VXS); p.clr(VYM); p.clr(VYS)
    clamp_cam(p, XC, FXC); clamp_cam(p, YC, FYC)


def frame(p):
    mouse(p)
    move_cam(p)
    set_view(p)
    walk_out(p)
    render(p)
    walk_back(p)


def build():
    p = P()
    p.note("Voxel fly over: WASD move, mouse turns, Space or R new world")
    set_palette(p)
    p.add(MODE)
    for cell, v in zip((XC, YC, MC), INIT):
        p.add(cell, v)
    p.add(MB, 128)
    gt.start_screen(p)
    with p.loop(FOREVER):
        gt.world_heights(p)
        p.note("Map height above the sea")
        p.rolled(GC(0), 4032, lambda: clamp_body(p))
        p.add(WAIT)
        with p.loop(WAIT):
            frame(p)
            p.out.append("#")
            p.add(SEED)
            with p.loop(NEW):
                p.sub(NEW); p.sub(WAIT)
    return gt.finish(p)


if __name__ == "__main__":
    text = build()
    open("fly.bf", "w").write(text)
    print("wrote fly.bf,", len(text) // 1024, "KB")
