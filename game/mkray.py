#!/usr/bin/env python3
"""mkray.py: adds the ray caster tables to game.dat / game.json (made by mkgame.py) and writes ray.dat / ray.json.

All arithmetic of the engine is done by lookups, so this file makes the tables:
  per ray angle (1024 angles, angle unit = 1/1024 turn, direction (cos a, -sin a), y points south):
    DX, DY      16 bit  t distance (1/64 cell) for the ray to cross one whole cell in x / y direction
    WYS, WXS    16 bit signed, 1/256 cell: how far the hit position slides along the other axis per cell step
    SGX, SGY    1 if the ray goes towards smaller x / smaller y
    FLY         1 if dy > 0 (texture flip on y sides)
  per angle and fractional position (256 values), 16 bit as lo and hi tables of 4 x 64 KB each:
    T0X[a][fx]  t until the first vertical grid line,   D0Y[a][fx]  y movement until it
    T0Y[a][fy]  t until the first horizontal grid line, D0X[a][fy]  x movement until it
  8 bit arithmetic tables, 64 KB each: ADD (a+b mod 256), CAR (carry of a+b), ADDS (a+b, at most 255),
    MULHI ((a*b)>>8), LT (a<b), EQ (a==b);  MASK3 (x & 3);  HT (wall height in pixels for 16 bit distance t)
  UT (texture position: frac or cell, normal or flipped), LTAB (light row from side, distance and sector light)
  the map again with 256 cells per row (MAPT2, MAPL2) and texture tables indexed by texture number (COLHI2, ...)
  per screen column: NEGO (minus the column's angle offset, 16 bit), GFIX (fish eye correction)"""
import json, math, struct, sys

NCOL = 80


def build(prefix_in, prefix_out):
    G = json.load(open(prefix_in + ".json"))
    dat = open(prefix_in + ".dat", "rb").read()
    tape = bytearray(1 << 24)
    pos, recs = 4, []
    while pos < len(dat):
        a, l = struct.unpack_from(">II", dat, pos); pos += 8
        tape[a:a + l] = dat[pos:pos + l]; recs.append((a, bytes(dat[pos:pos + l]))); pos += l
    top = (G["end"] + (1 << 18) - 1) & ~((1 << 18) - 1)
    R = {}

    def place(name, blob, al=256):
        nonlocal top
        top = (top + al - 1) & ~(al - 1)
        R[name] = top
        recs.append((top, bytes(blob)))
        top += len(blob)

    # ---- per angle tables
    names = ("DXL", "DXH", "DYL", "DYH", "WYSL", "WYSH", "WXSL", "WXSH", "SGX", "SGY", "FLY")
    pa = {n: bytearray(1024) for n in names}
    t0 = {n: bytearray(1 << 18) for n in ("T0XL", "T0XH", "D0YL", "D0YH", "T0YL", "T0YH", "D0XL", "D0XH")}

    def clamp16(v): return max(-32767, min(32767, v)) & 0xFFFF

    for a in range(1024):
        dx, dy = math.cos(2 * math.pi * a / 1024), -math.sin(2 * math.pi * a / 1024)
        if abs(dx) < 1e-6: dx = 0.0
        if abs(dy) < 1e-6: dy = 0.0
        for axis in (0, 1):
            d, o = (dx, dy) if axis == 0 else (dy, dx)         # d = movement along the stepping axis, o = the other
            ad = abs(d)
            step = 65535 if ad == 0 else min(65535, round(64 / ad))
            slide = 0 if ad == 0 else clamp16(round(256 * o / ad))
            sl, sh, wl, wh = ("DXL", "DXH", "WYSL", "WYSH") if axis == 0 else ("DYL", "DYH", "WXSL", "WXSH")
            pa[sl][a], pa[sh][a] = step & 255, step >> 8
            pa[wl][a], pa[wh][a] = slide & 255, slide >> 8
            tl, th, dl, dh = (("T0XL", "T0XH", "D0YL", "D0YH") if axis == 0 else ("T0YL", "T0YH", "D0XL", "D0XH"))
            for f in range(256):
                dist = (256 - f) / 256 if d > 0 else f / 256
                if ad == 0:
                    t, disp = 65535, 0
                else:
                    t = min(65535, round(dist * 64 / ad)); disp = clamp16(round(dist * o / ad * 256))
                i = a * 256 + f
                t0[tl][i], t0[th][i], t0[dl][i], t0[dh][i] = t & 255, t >> 8, disp & 255, disp >> 8
        pa["SGX"][a] = 1 if dx < 0 else 0
        pa["SGY"][a] = 1 if dy < 0 else 0
        pa["FLY"][a] = 1 if dy > 0 else 0
    for n in ("T0XL", "T0XH", "D0YL", "D0YH", "T0YL", "T0YH", "D0XL", "D0XH"):
        place(n, t0[n], 1 << 18)
    pa_blob = b"".join(bytes(pa[n]) for n in names)          # block k at PA + k * 1024
    place("PA", pa_blob, 65536)

    # ---- walking: movement per frame (1/256 cell, 16 bit signed) for each angle, and mouse turning
    SPEED = 24
    mv = [bytearray(1024) for _ in range(4)]
    for a in range(1024):
        vx = round(SPEED * math.cos(2 * math.pi * a / 1024)) & 0xFFFF
        vy = round(-SPEED * math.sin(2 * math.pi * a / 1024)) & 0xFFFF
        mv[0][a], mv[1][a], mv[2][a], mv[3][a] = vx & 255, vx >> 8, vy & 255, vy >> 8
    place("MV", b"".join(bytes(b) for b in mv), 65536)          # blocks MVXL, MVXH, MVYL, MVYH
    mnl, mnh = bytearray(256), bytearray(256)
    for x in range(256):
        sx = x - 256 if x > 127 else x                             # mouse movement, signed
        v = (-2 * sx) & 0xFFFF                                     # turn right for positive movement, 2 units per pixel
        mnl[x], mnh[x] = v & 255, v >> 8
    place("MNL", mnl); place("MNH", mnh)

    # ---- 8 bit arithmetic
    rng = range(256)
    place("ADD", bytes((a + b) & 255 for a in rng for b in rng), 65536)
    place("CAR", bytes((a + b) >> 8 for a in rng for b in rng), 65536)
    place("ADDS", bytes(min(255, a + b) for a in rng for b in rng), 65536)
    place("MULHI", bytes((a * b) >> 8 for a in rng for b in rng), 65536)
    place("LT", bytes(1 if a < b else 0 for a in rng for b in rng), 65536)
    place("EQ", bytes(1 if a == b else 0 for a in rng for b in rng), 65536)

    # ---- wall height, texture position, light
    focal = (NCOL * 2 / 2) / math.tan(math.radians(G["fov_deg"] / 2))            # pixels, picture is 160 wide
    K = 128 * focal / G["cell_units"]
    ht = bytes(255 if t == 0 else min(255, round(K * 64 / t)) for t in range(65536))
    place("HT", ht, 65536)
    cu = G["cell_units"]
    ut = bytearray(1024)                                     # [kind*2+flip][x]
    for x in rng:
        f, c = (x * cu) >> 8, (x * cu) & 255
        ut[0 * 256 + x], ut[1 * 256 + x] = f, (-f) & 255
        ut[2 * 256 + x], ut[3 * 256 + x] = c, (-(x * cu)) & 255
    place("UT", ut)
    lt = bytearray()
    for hp in rng:
        for lv in rng:
            lt.append(0x24 + min(31, lv + ((255 - hp) >> 5)))
    place("LTAB", lt, 65536)
    place("MASK3", bytes(x & 3 for x in rng))

    # ---- map with 256 cells per row, textures indexed by texture number
    g = G["grid"]
    mapt = tape[G["mapt"]: G["mapt"] + g * g]; mapl = tape[G["mapl"]: G["mapl"] + g * g]
    m2t, m2l = bytearray(65536), bytearray(65536)
    for y in range(g):
        for x in range(g):
            m2t[y * 256 + x] = mapt[y * g + x]; m2l[y * 256 + x] = mapl[y * g + x]
    place("MAPT2", m2t, 65536); place("MAPL2", m2l, 65536)
    nt = len(G["texture_order"])
    chi, cmid = bytearray(65536), bytearray(65536)
    for t in range(1, nt + 1):
        chi[t * 256: t * 256 + 256] = tape[G["colhi"] + (t - 1) * 256: G["colhi"] + t * 256]
        cmid[t * 256: t * 256 + 256] = tape[G["colmid"] + (t - 1) * 256: G["colmid"] + t * 256]
    place("COLHI2", chi, 65536); place("COLMID2", cmid, 65536)
    cls = bytearray(256); cls[1:nt + 1] = tape[G["texclass"]: G["texclass"] + nt]
    place("CLASS2", cls)

    # ---- per screen column (256 byte tables)
    coloff = [struct.unpack_from(">h", tape, G["coloff"] + 2 * i)[0] for i in range(NCOL)]
    nego = [(-o) & 0xFFFF for o in coloff]
    place("NEGOL", bytes(v & 255 for v in nego) + bytes(256 - NCOL))
    place("NEGOH", bytes(v >> 8 for v in nego) + bytes(256 - NCOL))
    gf = []
    for i in range(NCOL):
        x = i + 0.5 - NCOL / 2
        fl = (NCOL / 2) / math.tan(math.radians(G["fov_deg"] / 2))
        gf.append(min(255, round(256 * (math.sqrt(1 + (x / fl) ** 2) - 1))))
    place("GFIX", bytes(gf) + bytes(256 - NCOL))
    out = dict(G)
    out.update(ray=R, ray_end=top, K=K)
    assert top < (1 << 24), "tables do not fit in 16 MB"
    with open(prefix_out + ".dat", "wb") as f:
        f.write(b"BFD1")
        for a, b in recs:
            f.write(struct.pack(">II", a, len(b))); f.write(b)
    json.dump(out, open(prefix_out + ".json", "w"))
    print(f"ray tables added, data ends at tape cell {top} ({top >> 10} KB of 16384 KB)")


if __name__ == "__main__":
    build(sys.argv[1] if len(sys.argv) > 1 else "game", sys.argv[2] if len(sys.argv) > 2 else "ray")
