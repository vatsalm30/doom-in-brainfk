#!/usr/bin/env python3
"""Generates multi_sprites.bf: three Doom monsters in the pillar scene. Each has its own distance (4
levels) and position (5), and they are drawn far to near so that nearer ones cover further ones.

  Space or R      choose which monster the keys move (the lit square at the top shows it)
  W / S           selected monster closer / further      A / D   selected monster left / right

Drawing order needs no sorting: the program makes four passes, distance level 3 first, then 2, 1, 0, and
in each pass draws every monster whose level equals the pass. A monster is drawn by a switch over its
5 positions. Hidden columns come from the depth masks of step 3.
Needs the data file:  bf2macho -S -d assets.dat multi_sprites.bf multi_sprites.s"""
from gen_terrain import P, finish
from sprite_model import W, H, PICBUF, load, pixels
import sprite_scale_model as M
import multi_model as MM_
from gen_sprite_scale import (CTRL, PAL, ZB, VIS, V, T, FOREVER, IDX, ELSE, T2, MM, UU, FL, V2, TA, TB, TC,
                              UP, DOWN, LEFT, RIGHT, NL, NX, copy_px, satdec, dec_if, inc_if, pixel_value)

TD = V + 14
SEL, F1, KS = V + 15, V + 16, V + 17
KU, KD, KL, KR = V + 18, V + 19, V + 20, V + 21
NEWC = 12296
LVC = [V + 24 + i for i in range(3)]
XVC = [V + 28 + i for i in range(3)]
NS = 3
blob_cache = None


def is_eq(p, v, c, f):
    """f = 1 if cell v == c (f must be 0 before). v keeps its value."""
    p.move(v, [TD, TA])
    p.move(TA, [v])
    p.setc(TD, (256 - c) % 256)
    p.add(f)
    with p.loop(TD):
        p.clr(TD); p.sub(f)


def copy_cell(p, src, dst, t):
    p.move(src, [dst, t]); p.move(t, [src])


def draw_variant(p, a, s, lv, xi):
    x0, y0, ws, hs, src = MM_.scaled(a, MM_.NAMES[s], lv, xi)
    e = a["sprites"][MM_.NAMES[s]]
    px = pixels(a, blob_cache, "sprites", MM_.NAMES[s])[1]
    p.note("Monster %d level %d position %d" % (s, lv, xi))
    for xs in range(ws):
        X = x0 + xs
        if not 0 <= X < W:
            continue
        rows = [ys for ys in range(hs) if 0 <= y0 + ys < H and px[src(xs, ys)] != 255]
        if not rows:
            continue
        p.move(VIS + 256 * lv + X, [FL, V2]); p.move(V2, [VIS + 256 * lv + X])
        with p.loop(FL):
            p.sub(FL)
            for ys in rows:
                copy_px(p, e["addr"] + src(xs, ys), PICBUF + (y0 + ys) * W + X)


def build():
    global blob_cache
    a, blob = load()
    blob_cache = blob
    c = M.colours(a)
    dim, bright = MM_.marker_colours(a)
    p = P()
    p.note("Several sprites: Space or R picks a monster, W S A D move it")
    for off, val in [(0, 1), (2, W), (4, H), (5, PICBUF >> 16), (6, (PICBUF >> 8) & 255), (7, PICBUF & 255),
                     (9, W), (10, PAL >> 16), (11, (PAL >> 8) & 255), (12, PAL & 255)]:
        p.setc(CTRL + off, val)
    p.note("Depth buffer and visibility masks, as in the scaling demo")
    for x in range(W):
        p.setc(ZB + x, M.depth_of_column(x))
    for lv, d in enumerate(M.DIST):
        for x in range(W):
            p.move(ZB + x, [TC, UU]); p.move(UU, [ZB + x])
            p.setc(MM, d)
            with p.loop(MM):
                p.sub(MM)
                satdec(p, TC, TA)
            with p.loop(TC):
                p.clr(TC); p.add(VIS + 256 * lv + x)
    p.note("Static top of the picture")
    for y in range(M.YMIN_REDRAW):
        for x in range(W):
            p.setc(PICBUF + y * W + x, pixel_value(c, x, y))
    p.note("Start positions")
    for s in range(NS):
        p.setc(LVC[s], MM_.START[s][0]); p.setc(XVC[s], MM_.START[s][1])
    p.add(FOREVER)
    with p.loop(FOREVER):
        p.note("Space or R: next monster")
        with p.loop(NEWC):
            p.sub(NEWC); p.add(SEL)
            is_eq(p, SEL, NS, F1)
            with p.loop(F1):
                p.sub(F1); p.clr(SEL)
        p.note("Keys move the selected monster")
        for s in range(NS):
            is_eq(p, SEL, s, F1)
            with p.loop(F1):
                p.sub(F1)
                for key, k in ((UP, KU), (DOWN, KD), (LEFT, KL), (RIGHT, KR)):
                    copy_cell(p, key, k, KS)
                dec_if(p, KU, LVC[s]); inc_if(p, KD, LVC[s], NL - 1)
                dec_if(p, KL, XVC[s]); inc_if(p, KR, XVC[s], NX - 1)

        p.note("Repaint the lower part of the picture")
        for y in range(M.YMIN_REDRAW, H):
            for x in range(W):
                p.clr(PICBUF + y * W + x)
                p.setc(PICBUF + y * W + x, pixel_value(c, x, y))

        p.note("Selection squares")
        for s in range(NS):
            for y in range(MM_.MARK_Y, MM_.MARK_Y + MM_.MARK_H):
                for x in range(4 + 10 * s, 4 + 10 * s + MM_.MARK_W):
                    p.clr(PICBUF + y * W + x); p.setc(PICBUF + y * W + x, dim)
            is_eq(p, SEL, s, F1)
            with p.loop(F1):
                p.sub(F1)
                for y in range(MM_.MARK_Y, MM_.MARK_Y + MM_.MARK_H):
                    for x in range(4 + 10 * s, 4 + 10 * s + MM_.MARK_W):
                        p.clr(PICBUF + y * W + x); p.setc(PICBUF + y * W + x, bright)

        p.note("Draw far to near: pass for level 3, then 2, 1, 0")
        for lv in range(NL - 1, -1, -1):
            for s in range(NS):
                is_eq(p, LVC[s], lv, F1)
                with p.loop(F1):
                    p.sub(F1)
                    copy_cell(p, XVC[s], IDX, TA)
                    for xi in range(NX):
                        p.add(ELSE)
                        with p.loop(IDX):
                            p.sub(IDX); p.move(IDX, [T2]); p.sub(ELSE)
                        p.move(T2, [IDX])
                        with p.loop(ELSE):
                            p.sub(ELSE)
                            draw_variant(p, a, s, lv, xi)
                            p.setc(IDX, 255)
                    p.clr(IDX)
        p.note("Show the frame")
        p.out.append("#")
    return finish(p)


if __name__ == "__main__":
    text = build()
    open("multi_sprites.bf", "w").write(text)
    print("wrote multi_sprites.bf,", len(text) // 1024, "KB")
