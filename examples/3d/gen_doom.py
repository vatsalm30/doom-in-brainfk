#!/usr/bin/env python3
"""Generates doom.bf: a Doom style raycaster in Brainfuck. WASD move, mouse turns (click the
window first), Esc quits. See doom_model.py for the algorithm.

It reuses the machinery of gen_fly.py (a pointer that walks to the camera cell, a 320 wide indexed
picture strip, the mouse and key code). New here: one byte per map cell (row stride 64), a wall
test per ray step, one wall strip per ray painted from the screen middle up and down, and
collision (the new position is probed with a walk and undone when it lands in a wall)."""
import math
import gen_terrain as gt
import gen_fly as gf
import doom_model as dm
from gen_terrain import P, FOREVER
from gen_fly import copy, mouse, forward, apply, dec_wrap, inc_wrap, inc16
from gen_fly import (XC, YC, MC, FXC, FYC, MB, KEYS, TMP, MODE, OFFH, OFFL, COLS, PAL, S0)

# Layout of the picture, relative to the walker position p. p moves over a range of 3071 cells
# (X + 64 Y), and old pictures stay on the tape, so the picture must start above every possible
# p (SH) and the carry sheet above every possible picture (CO). Otherwise left over picture bytes
# land in scratch cells that must be zero, and the pointer runs away.
SH = 3200
CO = 23600

SPEED = 40
gf.SPEED = SPEED
PITCH = dm.PITCH
SX, SY, NP = 1, 64, 6                      # walker strides and payload size
MAP0 = 2200                                # tape address of grid cell (0, 0)
MAPREL = MAP0 - S0                         # from p to the camera's own map cell
OXC, OFXC, OYC, OFYC, PF = 12480, 12481, 12482, 12483, 12484
T0 = TMP[0]

# cells in the p frame
FLAG, TT = 5, 16
CC, CD, CW, DC, FL = 11, 12, 13, 14, 15
DN, V, VT, F, DT, HD2, HR, FG, TP, SCc = 40, 41, 42, 43, 44, 45, 46, 47, 48, 49
SCT, PQ, Q, R1, R2, BT, BI, TN, UN, IN, HT, HE, CT, FLS = 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63


def px(r, c): return SH + PITCH * r + c


def palette_cells(p):
    for i, c in enumerate(dm.palette()):
        for k in range(3):
            p.add(PAL + 3 * i + k, c[k])


def build_map(p):
    g = dm.grid()
    for i, v in enumerate(g):
        if v:
            p.add(MAP0 + i, v)


# ---------------------------------------------------------------- walking (strides 1 and 64)
def walk_out(p):
    p.g(S0); p.out.append("["); p.ptr = 0
    p.sub(0)
    for k in reversed(range(NP)):
        p.move(k, [k + SX])
    p.g(SX); p.out.append("]")
    p.ptr = 0
    p.g(1); p.out.append("["); p.ptr = 0
    p.sub(0)
    for k in reversed(range(NP - 1)):
        p.move(k, [k + SY])
    p.g(SY); p.out.append("]")
    p.ptr = 1                                          # p frame: X at 2, Y 3, m 4, flag 5


def walk_back(p, keep):
    t = 6
    p.move(2, [0, t]); p.move(t, [2])
    p.move(3, [1, t]); p.move(t, [3])
    p.g(1); p.out.append("["); p.ptr = 0
    p.sub(0)
    for k in range(-1, NP - 1):
        p.move(k, [k - SY])
    p.g(-SY); p.out.append("]")
    p.ptr = 1
    p.g(0); p.out.append("["); p.ptr = 0
    p.sub(0)
    for k in range(NP):
        p.move(k, [k - SX])
    p.g(-SX); p.out.append("]")
    p.ptr = S0
    for k in range(NP - 1):
        p.clr(S0 + k)
    if keep:
        p.move(S0 + NP - 1, [PF])
    else:
        p.clr(S0 + NP - 1)


def probe(p, xs, ys):
    """PF = map value at grid cell (xs, ys)."""
    copy(p, xs, [S0, S0 + 2], T0)
    copy(p, ys, [S0 + 1, S0 + 3], T0)
    walk_out(p)
    copy(p, MAPREL, [FLAG], TT)
    walk_back(p, True)


# ---------------------------------------------------------------- rendering (p frame)
def dispatch(p, src, n, cnt, flag, fn):
    """Run fn(i) for the value i (0 <= i < n) held in cell src. cnt and flag are scratch."""
    copy(p, src, [cnt], TT)

    def level(i):
        if i == n:
            return
        p.add(flag)
        with p.loop(cnt):
            p.sub(flag); p.sub(cnt)
            level(i + 1)
        with p.loop(flag):
            p.sub(flag)
            fn(i)
    level(0)


def strip2(p, col, row0, step):
    """Paint idx (cell IN) into pixel columns col, col+1, T (cell TN) rows starting at row0 and
    walking by step. U (cell UN) is a copy of T used to walk back."""
    q = px(row0, col) + CO
    p.move(TN, [q]); p.move(UN, [q + 1]); p.move(IN, [q + 2])
    p.g(q); p.out.append("["); p.ptr = 0
    p.clr(-CO); p.clr(1 - CO)
    p.move(2, [-CO, 1 - CO, 3]); p.move(3, [2])
    p.sub(0)
    p.move(0, [step]); p.move(1, [1 + step]); p.move(2, [2 + step])
    p.g(step); p.out.append("]")
    p.ptr = 0
    p.clr(2)
    p.g(1); p.out.append("[")
    p.sub(1)
    p.move(1, [1 - step])
    p.g(1 - step); p.out.append("]")
    p.ptr = q + 1


def paint(p, cols):
    """A wall was hit: half = (hd2 * SC + (hr * SC) // 2) // 8, idx = 4 * type + fog."""
    p.sub(DN)
    copy(p, SCc, [SCT], TT)
    with p.loop(SCT):
        p.sub(SCT); copy(p, HD2, [PQ], TT)
    with p.loop(HR):
        p.sub(HR); copy(p, SCc, [Q], TT)
    p.halve(Q, PQ, HT, HE)
    p.halve(PQ, R1, HT, HE); p.halve(R1, R2, HT, HE); p.halve(R2, BT, HT, HE)
    with p.loop(TP):
        p.sub(TP); p.add(BI, 4)
    p.move(FG, [BI])
    p.clr(HD2)
    for col in cols:
        for row0, step in ((32, PITCH), (31, -PITCH)):
            copy(p, BT, [TN, UN], TT); copy(p, BI, [IN], TT)
            strip2(p, col, row0, step)
    p.clr(BT); p.clr(BI)


def ray_block(p, dd):
    cols = [2 * dd] + ([2 * dd + 256] if dd < 32 else [])
    for col in cols:
        for r in range(64):
            for cc in (col, col + 1):
                p.clr(px(r, cc)); p.setc(px(r, cc), dm.bg(r))
    for s in range(1, dm.STEPS + 1):
        dx, dy = dm.vec(dd, s)
        h, fg = dm.hd(s), dm.fog(s)
        copy(p, MAPREL + dx + SY * dy, [V], TT)
        copy(p, V, [VT], TT)
        with p.loop(VT):
            p.clr(VT); p.add(F)
        copy(p, DN, [DT], TT)
        with p.loop(DT):
            p.clr(DT); p.clr(F)
        with p.loop(F):
            p.sub(F); p.add(DN)
            if h >> 1: p.add(HD2, h >> 1)
            if h & 1: p.add(HR)
            if fg: p.add(FG, fg)
            p.move(V, [TP])
        p.clr(V)
    with p.loop(DN):
        paint(p, cols)


def render(p):
    AA = 24
    copy(p, 4, [CD], TT)
    p.add(CW, 127)
    copy(p, 4, [AA], TT)
    with p.loop(AA):
        p.sub(AA); p.sub(CW)
    for _ in range(16):
        dec_wrap(p, CD, CW)
    p.add(CC, dm.RAYS)
    with p.loop(CC):
        def set_sc(i):                                 # i = CC value 1..32, ray column c = 32 - i
            p.clr(SCc)
            if i >= 1:
                p.add(SCc, dm.sc(32 - i))
        dispatch(p, CC, dm.RAYS + 1, CT, FLS, set_sc)
        dispatch(p, CD, dm.NDIR, DC, FL, lambda i: ray_block(p, i))
        p.clr(SCc)
        p.sub(CC)
        inc_wrap(p, CD, CW)
    p.clr(CD); p.clr(CW)


# ---------------------------------------------------------------- the frame, at the anchor
def set_view(p):
    """OFF = S0 + SH + X + 64 Y, COLSTART = 2 m - 32 (mod 256)."""
    a, f, n = TMP[1:4]
    base = S0 + SH
    p.clr(OFFH); p.clr(OFFL)
    p.add(OFFH, base >> 8); p.add(OFFL, base & 255)
    copy(p, XC, [n], T0)
    with p.loop(n):
        p.sub(n); inc16(p, OFFL, OFFH, a, f)
    copy(p, YC, [n], T0)
    with p.loop(n):
        p.sub(n)
        for _ in range(64):
            inc16(p, OFFL, OFFH, a, f)
    p.clr(COLS)
    copy(p, MC, [COLS, COLS], T0)
    p.setc(COLS, -32)


def move_cam(p):
    forward(p)
    K_W, K_S, K_A, K_D = KEYS, KEYS + 1, KEYS + 2, KEYS + 3
    VXM, VXS, VYM, VYS = gf.VXM, gf.VXS, gf.VYM, gf.VYS
    for key, fl in ((K_W, False), (K_S, True)):
        apply(p, key, VXM, VXS, fl, FXC, XC)
        apply(p, key, VYM, VYS, fl, FYC, YC)
    apply(p, K_D, VYM, VYS, True, FXC, XC); apply(p, K_D, VXM, VXS, False, FYC, YC)
    apply(p, K_A, VYM, VYS, False, FXC, XC); apply(p, K_A, VXM, VXS, True, FYC, YC)
    for c in (VXM, VXS, VYM, VYS):
        p.clr(c)


def undo_if_wall(p, pairs):
    with p.loop(PF):
        p.clr(PF)
        for cur, old in pairs:
            p.clr(cur); copy(p, old, [cur], T0)


def frame(p):
    mouse(p)
    for src, dst in ((XC, OXC), (FXC, OFXC), (YC, OYC), (FYC, OFYC)):
        copy(p, src, [dst], T0)
    move_cam(p)
    probe(p, XC, OYC)                                  # slide: undo x alone if it hits a wall
    undo_if_wall(p, [(XC, OXC), (FXC, OFXC)])
    probe(p, XC, YC)
    undo_if_wall(p, [(YC, OYC), (FYC, OFYC)])
    for c in (OXC, OFXC, OYC, OFYC):
        p.clr(c)
    set_view(p)
    copy(p, XC, [S0, S0 + 2], T0)
    copy(p, YC, [S0 + 1, S0 + 3], T0)
    copy(p, MC, [S0 + 4], T0)
    walk_out(p)
    render(p)
    walk_back(p, False)


def build():
    p = P()
    p.note("Doom style raycaster: WASD move, mouse turns")
    palette_cells(p)
    p.add(MODE)
    build_map(p)
    x, y, m = dm.START
    p.add(XC, x); p.add(YC, y); p.add(MC, m); p.add(FXC, 128); p.add(FYC, 128)
    p.add(MB, 128)
    p.add(FOREVER)
    with p.loop(FOREVER):
        frame(p)
        p.out.append("#")
    return gt.finish(p)


if __name__ == "__main__":
    text = build()
    open("doom.bf", "w").write(text)
    print("wrote doom.bf,", len(text) // 1024, "KB")
