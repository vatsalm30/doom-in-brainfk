#!/usr/bin/env python3
"""Generates iso.bf: an isometric voxel terrain viewer written in Brainfuck.

It builds the same height map as terrain.bf (gen_terrain.py), then draws it as a 16 by 16 grid
of voxel columns seen from an isometric camera. Press Space or R for a new world.

How the drawing works
  * Every column (x, y) is drawn by the same Brainfuck code. Two nested loops walk the pointer
    over the 256 columns: moving one column in x is 198 cells (2 pixels right, 1 down) and one
    in y is 186 cells (2 pixels left, 1 down).
  * The height of each column, and the loop end markers, sit in three "sheets" far out on the
    tape that use the same 198 and 186 spacing, so they are always at a fixed distance from the
    column being drawn.
  * Inside a column the code adds voxels from the ground up. A voxel level is 2 pixel rows
    (384 cells) so every pixel it touches is at a fixed offset. A level is drawn only while a
    countdown copy of the height lasts. Colours are constants because a level's colour only
    depends on its height."""
import gen_terrain as gt
from gen_terrain import P, RC, PIX, WAIT, FOREVER, NEW, PALETTE

T0 = 31                         # screen row of the ground voxel of column (0, 0)
SEA = 5                         # water surface level, levels 1..SEA are always drawn
LEVELS = 15
BG = (16, 20, 40)
LEFT, RIGHT = (11, 20), (4, 5)  # shading of the left and right faces
DT, DM1, DM2 = 6300, 12300, 18300       # data sheet, inner loop markers, outer loop markers


def pcell(x, y):
    """R cell of the top left pixel of the ground voxel of column (x, y)."""
    return 3 * ((T0 + x + y) * 64 + 30 + 2 * (x - y))


def shade(c, f):
    return tuple(v * f[0] // f[1] for v in c)


def column_body(p):
    """Offsets are relative to the inner loop marker, which is DM1 cells after the column base."""
    base = -DM1
    d = lambda k: DT - DM1 + k
    T, T2, T3, ts, es, F, F2 = (d(k) for k in range(7))

    def px(dr, dc, ch):
        return base + 3 * (dr * 64 + dc) + ch

    def paint(l):
        band = l // 2
        top, left, right = PALETTE[band], shade(PALETTE[band], LEFT), shade(PALETTE[band], RIGHT)
        for dr, dc, col in ((-2 * l, 0, top), (-2 * l, 1, top), (-2 * l, 2, top), (-2 * l, 3, top),
                            (-2 * l + 1, 0, top), (-2 * l + 1, 1, top), (-2 * l + 1, 2, top), (-2 * l + 1, 3, top),
                            (-2 * l + 2, 0, left), (-2 * l + 2, 1, left), (-2 * l + 3, 0, left), (-2 * l + 3, 1, left),
                            (-2 * l + 2, 2, right), (-2 * l + 2, 3, right), (-2 * l + 3, 2, right), (-2 * l + 3, 3, right)):
            for ch in range(3):
                p.clr(px(dr, dc, ch)); p.setc(px(dr, dc, ch), col[ch])

    p.halve(T, T2, ts, es)                      # level = height div 4
    p.halve(T2, T3, ts, es)
    for _ in range(SEA):                        # T3 = max(level - SEA, 0)
        p.move(T3, [F, F2]); p.move(F2, [T3])
        with p.loop(F):
            p.clr(F); p.sub(T3)
    for l in range(1, SEA + 1):                 # the sea floor and water are always there
        paint(l)
    for l in range(SEA + 1, LEVELS + 1):        # land levels, one while the countdown lasts
        p.move(T3, [F, F2]); p.move(F2, [T3])
        with p.loop(F):
            p.clr(F); p.sub(T3)
            paint(l)


def build():
    p = P()
    p.note("Isometric voxel terrain: press Space or R for a new world")
    marks = [DM2 + pcell(0, y) for y in range(16)] + [DM1 + pcell(x, y) for y in range(16) for x in range(16)]
    for a in sorted(marks):                      # loop markers, set in address order
        p.add(a)
    gt.start_screen(p)
    with p.loop(FOREVER):
        gt.world_heights(p)

        p.note("Take one height per column from the map")
        for y in range(16):
            for x in range(16):
                p.move(RC((4 * y + 2) * 64 + 4 * x + 2), [DT + pcell(x, y)])
        p.note("Clear the frame buffer to the sky colour")
        for i in range(PIX * 3):
            p.clr(i)
        for i in range(PIX):
            for ch in range(3):
                p.setc(3 * i + ch, BG[ch])

        p.note("Draw every column, row by row, back to front")
        p.rolled(DM2 + pcell(0, 0), 16,
                 lambda: p.rolled(DM1 - DM2, 16, lambda: column_body(p), stride=198),
                 stride=186)

        p.note("Show the world and wait for Space or R, the seed counts frames meanwhile")
        gt.wait_for_key(p)
    return gt.finish(p)


if __name__ == "__main__":
    text = build()
    open("iso.bf", "w").write(text)
    print("wrote iso.bf,", len(text) // 1024, "KB")
