#!/usr/bin/env python3
"""Generates sprite_demo.bf. It sets up a 160x100 indexed picture (sized mode), paints a ceiling,
tiles a Doom floor texture, then copies three Doom sprites onto it. Every pixel colour is read from
the data file that bf2macho -d loads onto the tape (see mkassets.py); the generator only decides where
things go and skips the transparent pixels, because it reads the same file."""
from gen_terrain import P, finish
from sprite_model import W, H, PICBUF, load, pixels, ceiling_index, layout

CTRL, PAL = 0x20000, 0x22000
T = 0x36000                                  # scratch cell, always zero between uses


def copy_px(p, src, dst):
    """tape[dst] = tape[src] without changing src (T is a zero scratch cell)."""
    p.clr(dst)
    p.move(src, [dst, T])
    p.move(T, [src])


def build():
    a, blob = load()
    p = P()
    p.note("Sprite demo: a 160 by 100 picture drawn from data loaded off a Doom WAD")
    for off, val in [(0, 1), (2, W), (4, H), (5, PICBUF >> 16), (6, (PICBUF >> 8) & 255), (7, PICBUF & 255),
                     (9, W), (10, PAL >> 16), (11, (PAL >> 8) & 255), (12, PAL & 255)]:
        p.setc(CTRL + off, val)
    p.note("Ceiling colour everywhere, then the floor tile on the lower half")
    ci = ceiling_index(a)
    for i in range(W * H):
        p.setc(PICBUF + i, ci)
    e, fl = pixels(a, blob, "flats", "FLOOR4_8")
    for y in range(50, H):
        for x in range(W):
            copy_px(p, e["addr"] + ((y - 50) % 64) * 64 + x % 64, PICBUF + y * W + x)
    for kind, n, x0, y0 in layout(a):
        p.note("Sprite " + n)
        e, px = pixels(a, blob, kind, n)
        for y in range(e["h"]):
            for x in range(e["w"]):
                if px[y * e["w"] + x] != 255 and 0 <= x0 + x < W and 0 <= y0 + y < H:
                    copy_px(p, e["addr"] + y * e["w"] + x, PICBUF + (y0 + y) * W + x0 + x)
    p.note("Show it forever")
    p.add(T + 1)
    with p.loop(T + 1):
        p.out.append("#")
    return finish(p)


if __name__ == "__main__":
    text = build()
    open("sprite_demo.bf", "w").write(text)
    print("wrote sprite_demo.bf,", len(text) // 1024, "KB")
