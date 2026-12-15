#!/usr/bin/env python3
"""mkflr.py: adds the tables for looking up/down and for textured floors and ceilings to spr.dat / spr.json
and writes flr.dat / flr.json.

    python3 mkflr.py doom1.wad spr flr

Looking up and down shifts the horizon: row 50 + s (s = -SMAX..SMAX rows). The pitch is kept as SI = s + SMAX.
  NEWSI[dy][si]            the new pitch for a mouse movement dy (signed byte), clamped
  HZ, HM1, NMIN, NREST, FLONG [si]   horizon row, horizon - 1, rows drawn above and below, rows only one side has
  ROWTOP3, K03, NPIX3 [si][hp]       wall column: first row, texture rows skipped, rows to draw (clipped to 0..99)
  TOP3, K03S, NP33 [bottom][hpx]     the same for sprites, indexed by the bottom row of the sprite
Floors and ceilings: row kk below / above the horizon sees the floor / ceiling at the perpendicular distance
K / (2 kk + 1) cells (the distance at which a wall is 2 kk + 1 pixels high), so along column c the ray distance is
that divided by cos(column angle):
  ZRH, ZRL [col][kk]       ray distance in 1/256 cell, high and low byte
  DCX, DCY [angle]         direction of the ray, signed byte * 127
  QA[zh][d], QB[zl][d]     (zh * 256 + zl) * d / 127 as two bytes that add up (mod 256) to the offset along that axis
  FLTF, FLTC [v][u]        the floor and the ceiling flat, one flat per cell, 4 x 4 times magnified so that the low
                           bytes of the position are the index"""
import json, math, struct, sys
import mkassets as A

SMAX = 36
GAIN = 1                 # rows of pitch per pixel of mouse movement (down = look down)
NCOL = 80


def build(wad, prefix_in, prefix_out):
    G = json.load(open(prefix_in + ".json"))
    dat = open(prefix_in + ".dat", "rb").read()
    tape = bytearray(1 << 24)
    pos, recs = 4, []
    while pos < len(dat):
        a, l = struct.unpack_from(">II", dat, pos); pos += 8
        tape[a:a + l] = dat[pos:pos + l]; recs.append((a, bytes(dat[pos:pos + l]))); pos += l
    top = (G["spr_end"] + 65535) & ~65535
    F = {}

    def place(name, blob, al=256):
        nonlocal top
        top = (top + al - 1) & ~(al - 1)
        F[name] = top
        recs.append((top, bytes(blob)))
        top += len(blob)

    # ---- which flats: the most common floor and ceiling of the map
    data = open(wad, "rb").read()
    ls = A.lumps(data)
    idx = next(i for i, l in enumerate(ls) if l[0] == G["map"])
    sec = next(data[p:p + s] for n, p, s in ls[idx + 1: idx + 11] if n == "SECTORS")
    nm = lambda b: b.split(b"\0")[0].decode("ascii", "ignore").upper()
    fl, ce = {}, {}
    for i in range(len(sec) // 26):
        f, c = struct.unpack_from("<hh8s8shhh", sec, 26 * i)[2:4]
        fl[nm(f)] = fl.get(nm(f), 0) + 1; ce[nm(c)] = ce.get(nm(c), 0) + 1
    floor_name = max((n for n in fl if n in G["flats"]), key=fl.get)
    ceil_name = max((n for n in ce if n in G["flats"] and "SKY" not in n), key=ce.get)

    def magnified(name):
        a0 = G["flats"][name]["addr"]
        fb = tape[a0:a0 + 4096]
        return bytes(fb[(v >> 2) * 64 + (u >> 2)] for v in range(256) for u in range(256))
    place("FLTF", magnified(floor_name), 65536)
    place("FLTC", magnified(ceil_name), 65536)

    # ---- pitch
    ns = 2 * SMAX + 1
    rng = range(256)
    newsi = bytearray(65536)
    for dy in rng:
        sdy = dy - 256 if dy >= 128 else dy
        for si in rng:
            newsi[dy * 256 + si] = max(0, min(2 * SMAX, si - sdy * GAIN)) if si <= 2 * SMAX else SMAX
    place("NEWSI", newsi, 65536)
    hz, hm1, nmin, nrest, flong = (bytearray(256) for _ in range(5))
    for si in range(ns):
        h = 50 + si - SMAX
        hz[si], hm1[si] = h, h - 1
        nmin[si], nrest[si], flong[si] = min(h, 100 - h), abs(100 - 2 * h), 1 if 100 - h > h else 0
    for nme, b in (("HZ", hz), ("HM1", hm1), ("NMIN", nmin), ("NREST", nrest), ("FLONG", flong)):
        place(nme, b)
    rt, k0, npx = bytearray(65536), bytearray(65536), bytearray(65536)
    for si in range(ns):
        h = 50 + si - SMAX
        for hp in rng:
            tr = h - hp // 2
            t0, kk0 = max(0, tr), max(0, -tr)
            rt[si * 256 + hp], k0[si * 256 + hp] = t0, kk0
            npx[si * 256 + hp] = 0 if (hp == 0 or t0 >= 100) else max(0, min(hp - kk0, 100 - t0))
    place("ROWTOP3", rt, 65536); place("K03", k0, 65536); place("NPIX3", npx, 65536)
    t3, k3, n3 = bytearray(65536), bytearray(65536), bytearray(65536)
    for b in rng:
        for hpx in rng:
            tr = b - hpx
            t0, kk0 = max(0, tr), max(0, -tr)
            t3[b * 256 + hpx], k3[b * 256 + hpx] = min(t0, 255), min(kk0, 255)
            n3[b * 256 + hpx] = 0 if t0 >= 100 else max(0, min(hpx - kk0, 100 - t0))
    place("TOP3", t3, 65536); place("K03S", k3, 65536); place("NP33", n3, 65536)

    # ---- floors and ceilings
    K = G["K"]
    coloff = [struct.unpack_from(">h", tape, G["coloff"] + 2 * i)[0] for i in range(NCOL)]
    zrh, zrl = bytearray(65536), bytearray(65536)
    for c in range(NCOL):
        cb = math.cos(coloff[c] * 2 * math.pi / 1024)
        for kk in range(128):
            z = min(65535, round(256 * K / ((2 * kk + 1) * cb)))
            zrh[c * 256 + kk], zrl[c * 256 + kk] = z >> 8, z & 255
    place("ZRH", zrh, 65536); place("ZRL", zrl, 65536)
    dcx, dcy = bytearray(1024), bytearray(1024)
    for a in range(1024):
        dcx[a] = round(127 * math.cos(2 * math.pi * a / 1024)) & 255
        dcy[a] = round(-127 * math.sin(2 * math.pi * a / 1024)) & 255
    place("DC", bytes(dcx) + bytes(dcy), 65536)            # DCX at +0, DCY at +1024
    qa, qb = bytearray(65536), bytearray(65536)
    for x in rng:
        for d in rng:
            sd = d - 256 if d >= 128 else d
            qa[x * 256 + d] = round(x * 256 * sd / 127) & 255
            qb[x * 256 + d] = round(x * sd / 127) & 255
    place("QA", qa, 65536); place("QB", qb, 65536)

    out = dict(G)
    F.update(SMAX=SMAX, floor_flat=floor_name, ceil_flat=ceil_name)
    out.update(flr=F, flr_end=top)
    assert top < (1 << 24), "does not fit in 16 MB"
    with open(prefix_out + ".dat", "wb") as f:
        f.write(b"BFD1")
        for a, b in recs:
            f.write(struct.pack(">II", a, len(b))); f.write(b)
    json.dump(out, open(prefix_out + ".json", "w"))
    print(f"floors: floor {floor_name}, ceiling {ceil_name}; data ends at tape cell {top} ({top >> 10} KB of 16384 KB)")


if __name__ == "__main__":
    build(*sys.argv[1:4])
