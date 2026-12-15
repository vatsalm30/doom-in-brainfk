#!/usr/bin/env python3
"""Generates wall_demo.bf: draws 80 textured wall columns using only table lookups and copies, the
pipeline the Doom engine uses for every wall column:

  parameters of the column (texture, u, wall height, light)      from a small table, indexed by column
  column address                  COLHI / COLMID tables           [texture][u]
  texture height class            TEXCLASS table
  first row, rows to skip, rows   ROWTOP / K0 / NPIX tables       [height]
  for every pixel of the column:  VT table -> texture row v       [class][height][k]
                                  texel = texture[column][v]      (column pages are 256 bytes)
                                  shaded = COLORMAP[light][texel]
                                  picture[column][row] = shaded   ($ store, row counter + 1)
Every lookup is  copy the index bytes into an address window, @ , copy the result out.
Needs game.dat / game.json from mkgame.py:  bf2macho -S -d game.dat wall_demo.bf wall_demo.s"""
import json
from gen_terrain import P, finish
import wall_model as WM

G = WM.G
B = 0x36000
PT = 0x37000                      # parameter table: 4 planes of 256 bytes (texture, u, height, colormap row)
CTRL, PAL = 0x20000, G["palette_addr"]
PICBUF, CMAP = G["picbuf_addr"], G["colormap_addr"]


def near(rgb):
    return min(range(256), key=lambda i: sum((G["palette"][i][k] - rgb[k]) ** 2 for k in range(3)))


CEIL_IDX, FLOOR_IDX = near((50, 50, 60)), near((80, 70, 60))


def demo_params():
    names = G["texture_order"]
    pick = [names.index(n) + 1 for n in ("STARTAN3", "BROWN1", "COMP2", "STARGR1")]
    out = []
    for col in range(80):
        hp = 24 + 2 * col if col < 40 else 24 + 2 * (79 - col)        # a wall that comes towards you, then away
        if col in (10, 30, 50):
            hp = 160 + col                                            # tall columns that are cut off by the screen
        out.append((pick[col // 20], (col * 5) & 255, hp, (col // 3) % 32))
    return out


class Alloc:
    def __init__(self): self.n = 0
    def __call__(self, k=1):
        a = B + self.n; self.n += k; return a


def build():
    p = P()
    al = Alloc()
    COL, CNT, TI, U, HP, LV, CLASS, CHI, CMID, ROW0, N, DLO, CEILC, FLOORC, TMP = (al() for _ in range(15))
    win = {}
    for name in ("PT_TI", "PT_U", "PT_HP", "PT_LV", "CHI", "CMID", "CLASS", "VT", "ROWTOP", "K0", "NPIX",
                 "COLLO", "COLMIDT", "TEXEL", "CM", "ST"):
        win[name] = al(4)
    w = win

    p.note("Wall column demo: setup")
    for off, val in [(0, 1), (2, 80), (4, 100), (5, PICBUF >> 16), (6, (PICBUF >> 8) & 255), (7, PICBUF & 255),
                     (9, 128), (10, PAL >> 16), (11, (PAL >> 8) & 255), (12, PAL & 255), (13, 1), (14, 2)]:
        p.setc(CTRL + off, val)

    def table(win_name, base):
        p.setc(w[win_name], base >> 16); p.setc(w[win_name] + 1, (base >> 8) & 255)

    for i, nm in enumerate(("PT_TI", "PT_U", "PT_HP", "PT_LV")):
        p.setc(w[nm], (PT + 256 * i) >> 16); p.setc(w[nm] + 1, ((PT + 256 * i) >> 8) & 255)
    p.setc(w["CHI"], G["colhi"] >> 16);   p.setc(w["CMID"], G["colmid"] >> 16)       # mid byte = texture, low = u
    for nm, key in (("CLASS", "texclass"), ("ROWTOP", "rowtop"), ("K0", "k0"), ("NPIX", "npix"),
                    ("COLLO", "collo"), ("COLMIDT", "colmidt")):
        table(nm, G[key])
    p.setc(w["VT"], G["vt"] >> 16)
    p.setc(w["CM"], CMAP >> 16)
    p.setc(w["ST"], PICBUF >> 16)
    p.setc(CEILC, CEIL_IDX); p.setc(FLOORC, FLOOR_IDX)

    p.note("Parameter table")
    for col, (t, u, hp, lv) in enumerate(demo_params()):
        for plane, v in enumerate((t - 1, u, hp, 0x24 + lv)):
            p.setc(PT + 256 * plane + col, v)

    def lookup(name, idx_copies, result):
        """idx_copies: [(window cell offset, source cell)]; then @ and copy the result out."""
        for off, src in idx_copies:
            p.copy(src, w[name] + off)
        p.load(w[name])
        if result is not None:
            p.copy(w[name] + 3, result)

    p.setc(CNT, 80)
    with p.loop(CNT):
        p.sub(CNT)
        p.note("Column parameters")
        lookup("PT_TI", [(2, COL)], TI); lookup("PT_U", [(2, COL)], U)
        lookup("PT_HP", [(2, COL)], HP); lookup("PT_LV", [(2, COL)], LV)
        p.note("Column page, height class, first row, rows to skip, rows, picture column")
        lookup("CHI", [(1, TI), (2, U)], CHI); lookup("CMID", [(1, TI), (2, U)], CMID)
        lookup("CLASS", [(2, TI)], CLASS)
        lookup("ROWTOP", [(2, HP)], ROW0); lookup("K0", [(2, HP)], TMP); lookup("NPIX", [(2, HP)], N)
        lookup("COLLO", [(2, COL)], DLO); lookup("COLMIDT", [(2, COL)], w["ST"] + 1)

        p.note("Background: 50 ceiling and 50 floor pixels")
        p.copy(DLO, w["ST"] + 2)
        for colour, count in ((CEILC, 50), (FLOORC, 50)):
            p.copy(colour, w["ST"] + 3)
            for _ in range(count):
                p.store(w["ST"]); p.add(w["ST"] + 2)

        p.note("Set up the wall pixels")
        p.copy(DLO, w["ST"] + 2)
        p.move(ROW0, [w["ST"] + 2])
        # VT window: [VT hi + class][height][k]; k starts at the number of rows to skip
        p.clr(w["VT"]); p.setc(w["VT"], G["vt"] >> 16); p.move(CLASS, [w["VT"]])
        p.copy(HP, w["VT"] + 1)
        p.copy(TMP, w["VT"] + 2)
        p.copy(CHI, w["TEXEL"]); p.copy(CMID, w["TEXEL"] + 1)
        p.clr(w["CM"] + 1); p.move(LV, [w["CM"] + 1])

        p.note("Pixel loop")
        with p.loop(N):
            p.sub(N)
            p.load(w["VT"])
            p.copy(w["VT"] + 3, w["TEXEL"] + 2)
            p.load(w["TEXEL"])
            p.copy(w["TEXEL"] + 3, w["CM"] + 2)
            p.load(w["CM"])
            p.copy(w["CM"] + 3, w["ST"] + 3)
            p.store(w["ST"])
            p.add(w["ST"] + 2); p.add(w["VT"] + 2)
        p.note("Next column")
        p.add(COL)
    p.out.append("#")
    return finish(p)


if __name__ == "__main__":
    text = build()
    open("wall_demo.bf", "w").write(text)
    print("wrote wall_demo.bf,", len(text) // 1024, "KB")
