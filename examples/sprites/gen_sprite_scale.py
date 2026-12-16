#!/usr/bin/env python3
"""Generates sprite_scale.bf: a Doom imp that is drawn smaller the further away it is, with a depth
buffer so that a pillar hides it when the imp is behind the pillar.

  W / S (or up / down)    move the imp closer / further away  (4 distances)
  A / D (or left / right) move it sideways                     (5 positions)

Needs the data file:  bf2macho -S -d assets.dat sprite_scale.bf sprite_scale.s"""
from gen_terrain import P, finish
from sprite_model import W, H, PICBUF, load, pixels
import sprite_scale_model as M

CTRL, PAL = 0x20000, 0x22000
ZB, VIS = 0x30000, 0x30100                      # depth buffer, visibility masks (256 cells per level)
V = 0x36000
T, FOREVER, LV, XV, IDX, ELSE, T2, MM, UU, FL, V2, TA, TB, TC = (V + i for i in range(14))
UP, DOWN, LEFT, RIGHT = 12289, 12290, 12291, 12292
NL, NX = len(M.DIST), len(M.XC)


def copy_px(p, src, dst):
    p.clr(dst)
    p.move(src, [dst, T])
    p.move(T, [src])


def satdec(p, a, t):
    """a = max(a - 1, 0); t is a zero scratch cell."""
    with p.loop(a):
        p.sub(a)
        p.move(a, [t])
    p.move(t, [a])


def dec_if(p, key, v):
    with p.loop(key):
        p.sub(key)
        satdec(p, v, TA)


def inc_if(p, key, v, limit):
    """if key: v = min(v + 1, limit)"""
    with p.loop(key):
        p.sub(key)
        p.setc(MM, limit)
        p.move(v, [TA, TB])
        p.move(TB, [v])
        p.move(TA, [UU])            # UU = v, MM = limit
        with p.loop(UU):
            p.sub(UU); p.sub(MM)
        with p.loop(MM):            # limit - v > 0
            p.clr(MM); p.add(v)


def pixel_value(c, x, y):
    if M.PILLAR[0] <= x < M.PILLAR[1] and M.PILLAR[2] <= y < M.PILLAR[3]:
        return c["pil"][(x // 2) % 2]
    return c["ceil"] if y < 50 else c["floor"][y - 50]


def build():
    a, blob = load()
    global blob_cache
    blob_cache = blob
    c = M.colours(a)
    p = P()
    p.note("Sprite scaling demo, keys W S A D")
    for off, val in [(0, 1), (2, W), (4, H), (5, PICBUF >> 16), (6, (PICBUF >> 8) & 255), (7, PICBUF & 255),
                     (9, W), (10, PAL >> 16), (11, (PAL >> 8) & 255), (12, PAL & 255)]:
        p.setc(CTRL + off, val)

    p.note("Depth buffer: wall depth for every column")
    for x in range(W):
        p.setc(ZB + x, M.depth_of_column(x))
    p.note("Visibility masks: VIS is 1 where the wall is further away than the sprite at that level")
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

    p.note("State: distance level 0, position 2")
    p.setc(XV, 2)
    p.add(FOREVER)
    with p.loop(FOREVER):
        p.note("Keys")
        dec_if(p, UP, LV); inc_if(p, DOWN, LV, NL - 1)
        dec_if(p, LEFT, XV); inc_if(p, RIGHT, XV, NX - 1)

        p.note("Repaint the lower part of the picture")
        for y in range(M.YMIN_REDRAW, H):
            for x in range(W):
                p.clr(PICBUF + y * W + x)
                p.setc(PICBUF + y * W + x, pixel_value(c, x, y))

        p.note("Variant number = level * positions + position")
        with p.loop(LV):
            p.sub(LV); p.add(TA); p.add(IDX, NX)
        p.move(TA, [LV])
        with p.loop(XV):
            p.sub(XV); p.add(TA); p.add(IDX)
        p.move(TA, [XV])

        p.note("Switch: run the draw routine whose number is IDX, count it down one step per routine")
        for lv in range(NL):
            for xi in range(NX):
                p.add(ELSE)
                with p.loop(IDX):
                    p.sub(IDX); p.move(IDX, [T2]); p.sub(ELSE)
                p.move(T2, [IDX])
                with p.loop(ELSE):
                    p.sub(ELSE)
                    draw_variant(p, a, lv, xi)
                    p.setc(IDX, 255)
        p.clr(IDX)

        p.note("Show the frame")
        p.out.append("#")
    return finish(p)


def draw_variant(p, a, lv, xi):
    x0, y0, ws, hs, src = M.scaled(a, lv, xi)
    e = a["sprites"][M.SPRITE]
    px = pixels(a, blob_cache, "sprites", M.SPRITE)[1]
    p.note("Sprite level %d position %d" % (lv, xi))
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


blob_cache = None


if __name__ == "__main__":
    blob_cache = load()[1]
    text = build()
    open("sprite_scale.bf", "w").write(text)
    print("wrote sprite_scale.bf,", len(text) // 1024, "KB")
