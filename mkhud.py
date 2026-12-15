#!/usr/bin/env python3
"""mkhud.py: adds the weapon and the status bar to flr.dat / flr.json and writes hud.dat / hud.json.

    python3 mkhud.py doom1.wad flr hud

The picture becomes 80 columns x 120 rows: rows 0..99 are the 3D view, rows 100..119 the status bar (STBAR, ARMS panel,
face, health 100%, armor 0%), baked into the picture memory once; only the ammo number is redrawn each frame.
Weapon: the pistol (PISGA0 ready, PISGB0 + flash PISFA0, PISGC0) placed like Doom places it and sampled down to
the 80 x 100 grid (4 x 1.68 Doom pixels per cell).  Tables:
  WG[frame * WCOLS + col][row]   weapon texels (255 transparent)       FW[frame] = frame * WCOLS
  BL[phase], BT[phase]           screen column / row of the weapon while it bobs (phase 0..63)
  NB[moving][phase]              next bob phase       NP[top row]  rows to draw (clipped at row 99)
  FRM[fc], NXT[fc]               weapon frame and next counter of the fire animation
  FOK[ammo][fc]                  1 when a shot may start (ammo left, animation idle)
  DH, DT, DO [ammo]              glyph block (pos * 64 + digit * 4) of the hundreds, tens and ones digit
  GL[block + col][row]           the 4 x 10 pixel digit glyphs, with the status bar behind them"""
import json, math, struct, sys
import mkassets as A

NCOL = 80
PICH = 120
FIRE_FRAMES = ((1, 7), (2, 9), (0, 9))          # (weapon frame, frames shown)
AMMO0 = 50


def build(wad, prefix_in, prefix_out):
    G = json.load(open(prefix_in + ".json"))
    dat = open(prefix_in + ".dat", "rb").read()
    tape = bytearray(1 << 24)
    pos, recs = 4, []
    while pos < len(dat):
        a, l = struct.unpack_from(">II", dat, pos); pos += 8
        tape[a:a + l] = dat[pos:pos + l]; recs.append((a, bytes(dat[pos:pos + l]))); pos += l
    top = (G["flr_end"] + 65535) & ~65535
    H = {}

    def place(name, blob, al=256):
        nonlocal top
        top = (top + al - 1) & ~(al - 1)
        H[name] = top
        recs.append((top, bytes(blob)))
        top += len(blob)

    data = open(wad, "rb").read()
    ls = {n: (p, s) for n, p, s in A.lumps(data)}
    patch = lambda n: A.decode_patch(data[ls[n][0]: ls[n][0] + ls[n][1]])

    def spr(n):
        s = G["sprites"][n]
        return s["w"], s["h"], s["left"], s["top"], list(tape[s["addr"]: s["addr"] + s["w"] * s["h"]])

    # ---- weapon: Doom places a sprite at x = 1 - left, y = 16 - top (view 320 x 168)
    def compose(parts):
        cv = [255] * (320 * 200)
        for name in parts:
            w, h, left, tp, pix = spr(name)
            x0, y0 = 1 - left, 16 - tp
            for y in range(h):
                for x in range(w):
                    v = pix[y * w + x]
                    if v != 255 and 0 <= x0 + x < 320 and 0 <= y0 + y < 200:
                        cv[(y0 + y) * 320 + x0 + x] = v
        return cv
    frames = [compose(["PISGA0"]), compose(["PISGB0", "PISFA0"]), compose(["PISGC0"])]
    xs, ys = [], []
    for nm in ("PISGA0", "PISGB0", "PISGC0", "PISFA0"):
        w, h, left, tp, _ = spr(nm)
        xs += [1 - left, 1 - left + w - 1]; ys += [16 - tp]
    cmin, cmax = min(xs) // 4, max(xs) // 4
    rmin, rmax = int(min(ys) / 1.68), 105
    WC, WR = cmax - cmin + 1, rmax - rmin + 1
    assert 3 * WC < 256 and WR < 256

    def sample(cv, sc, r):
        for yy in (0.42, 1.26):
            for xx in (1, 3):
                y = int(r * 1.68 + yy)
                if y < 200:
                    v = cv[y * 320 + 4 * sc + xx]
                    if v != 255: return v
        return 255
    wg = bytearray(b"\xff" * 65536)
    for f, cv in enumerate(frames):
        for c in range(WC):
            for r in range(WR):
                wg[(f * WC + c) * 256 + r] = sample(cv, cmin + c, rmin + r)
    place("WG", wg, 65536)
    fw = bytearray(256)
    for f in range(len(frames)): fw[f] = f * WC
    place("FW", fw)
    bl, bt = bytearray(256), bytearray(256)
    for ph in range(64):
        bl[ph] = cmin + round(3 * math.sin(2 * math.pi * ph / 64))
        bt[ph] = rmin - round(1.5 - 1.5 * math.cos(2 * math.pi * ph / 32))
        assert 0 <= bl[ph] and bl[ph] + WC <= NCOL
    place("BL", bl); place("BT", bt)
    nb = bytearray(512)
    for ph in range(64):
        nb[256 + ph] = (ph + 1) % 64
        nb[ph] = (ph + 1) % 64 if ph else 0
    place("NB", nb, 512)
    npw = bytearray(256)
    for t in range(256): npw[t] = max(0, min(WR, 100 - t))
    place("NP", npw)
    frm, nxt = bytearray(256), bytearray(256)
    seq = [f for f, n in FIRE_FRAMES for _ in range(n)]
    for i, f in enumerate(seq, 1):
        frm[i] = f; nxt[i] = i + 1 if i < len(seq) else 0
    place("FRM", frm); place("NXT", nxt)
    fok = bytearray(65536)
    for a in range(1, 256): fok[a * 256] = 1
    place("FOK", fok, 65536)

    # ---- status bar, composed in Doom's 320 x 32 bar coordinates
    bar = [0] * (320 * 32)

    def put(n, x, y):
        w, h, left, tp, pix = patch(n)
        x, y = x - left, y - tp
        for yy in range(h):
            for xx in range(w):
                v = pix[yy * w + xx]
                if v != 255 and 0 <= x + xx < 320 and 0 <= y + yy < 32:
                    bar[(y + yy) * 320 + x + xx] = v
    put("STBAR", 0, 0)
    put("STARMS", 104, 0); put("STFST01", 143, 0)
    for i, d in enumerate("100"): put("STTNUM" + d, 48 + 14 * i, 3)
    put("STTPRCNT", 90, 3)
    put("STTNUM0", 207, 3); put("STTPRCNT", 221, 3)
    base = list(bar)

    def bar_sample(b, c, r):
        return b[min(31, int(1.6 * r + 0.8)) * 320 + 4 * c + 2]
    pic_mid = (G["picbuf_addr"] >> 8) & 255
    for c in range(NCOL):
        col = bytes(bar_sample(bar, c, r) for r in range(PICH - 100))
        a = G["picbuf_addr"] + (c >> 1) * 256 + (c & 1) * 128 + 100
        recs.append((a, col))
    # ---- ammo glyphs: 3 slots of 4 columns, rows 2..11 of the bar, over the bar without numbers
    gl = bytearray(65536)
    for p_ in range(3):
        for g in range(11):
            b = list(base)
            if g < 10:
                w, h, left, tp, pix = patch("STTNUM%d" % g)
                for yy in range(h):
                    for xx in range(w):
                        v = pix[yy * w + xx]
                        if v != 255 and 3 + yy < 32 and 16 * p_ + 1 + xx < 320:
                            b[(3 + yy) * 320 + 16 * p_ + 1 + xx] = v
            for c in range(4):
                for r in range(10):
                    gl[(p_ * 64 + g * 4 + c) * 256 + r] = bar_sample(b, 4 * p_ + c, 2 + r)
    place("GL", gl, 65536)
    dh, dt, do = bytearray(256), bytearray(256), bytearray(256)
    for a in range(256):
        h_, t_, o_ = a // 100, a // 10 % 10, a % 10
        dh[a] = 0 * 64 + (h_ if a >= 100 else 10) * 4
        dt[a] = 1 * 64 + (t_ if a >= 10 else 10) * 4
        do[a] = 2 * 64 + o_ * 4
    place("DH", dh); place("DT", dt); place("DO", do)

    out = dict(G)
    H.update(WCOLS=WC, WROWS=WR, ammo0=AMMO0, pich=PICH)
    out.update(hud=H, hud_end=top)
    assert top < (1 << 24), "does not fit in 16 MB"
    with open(prefix_out + ".dat", "wb") as f:
        f.write(b"BFD1")
        for a, b in recs:
            f.write(struct.pack(">II", a, len(b))); f.write(b)
    json.dump(out, open(prefix_out + ".json", "w"))
    print(f"hud: weapon {WC} x {WR} cells, 3 frames; data ends at tape cell {top} ({top >> 10} KB of 16384 KB)")


if __name__ == "__main__":
    build(*sys.argv[1:4])
