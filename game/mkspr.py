#!/usr/bin/env python3
"""mkspr.py: adds the sprite tables to ray.dat / ray.json (from mkray.py) and writes spr.dat / spr.json.

  * every sprite used by a thing of the map (front view), stored column by column, columns padded to 256 bytes
    (255 = transparent), with tables SCOLHI / SCOLMID [sprite][u] -> column page, STW / STH [sprite] width, height
  * the things of the map: THXH THXL THYH THYL THSP, 256 entry tables indexed 1..N (position 16 bit, cell*256+frac)
  * trig for the view transform: per angle |cos|, |sin| (x 127) and the signs: TCM TCS TSM TSS TNS (TNS = sign of -sin)
  * arithmetic: MULLO (a*b & 255), SUB (a-b), VF (k*256 // n), HTF (hps for 16 bit forward distance),
    CENTER (screen column + 64 for 16 bit lateral*scale), TOP2 / K02 / NP2 (first row, rows skipped, rows to draw for
    sprite height in pixels hpx on a screen where the 128 unit wall is hps pixels), and small ones: NOT8, INS, SCC,
    SHR1, SHR5, TR"""
import json, math, re, struct, sys


def build(prefix_in="ray", prefix_out="spr"):
    G = json.load(open(prefix_in + ".json"))
    dat = open(prefix_in + ".dat", "rb").read()
    tape = bytearray(1 << 24)
    pos, recs = 4, []
    while pos < len(dat):
        a, l = struct.unpack_from(">II", dat, pos); pos += 8
        tape[a:a + l] = dat[pos:pos + l]; recs.append((a, bytes(dat[pos:pos + l]))); pos += l
    top = (G["ray_end"] + 65535) & ~65535
    S = {}

    def place(name, blob, al=256):
        nonlocal top
        top = (top + al - 1) & ~(al - 1)
        S[name] = top
        recs.append((top, bytes(blob)))
        top += len(blob)

    # ---- sprites
    sprites = G["sprites"]
    prefixes = sorted(set(G["pool_prefixes"]) | {t["sprite"] for t in G["things"]})   # the whole episode's sprites
    chosen = {}
    for pf in prefixes:
        for cand in (pf + "A1", pf + "A0", pf + "B0", pf + "B1"):
            if cand in sprites:
                chosen[pf] = cand; break
        else:
            names = [n for n in sprites if n.startswith(pf)]
            print("no front view for", pf, "found", names[:4])
    order = [pf for pf in prefixes if pf in chosen]
    sid = {pf: i + 1 for i, pf in enumerate(order)}
    assert len(order) < 255
    cols, chi, cmid, stw, sth = bytearray(), bytearray(65536), bytearray(65536), bytearray(256), bytearray(256)
    cbase = (top + 255) & ~255
    # place the column data first: remember where it starts
    colpages = {}
    data = bytearray()
    for pf in order:
        e = sprites[chosen[pf]]
        w, h = e["w"], e["h"]
        assert w < 256 and h < 256, (pf, w, h)
        stw[sid[pf]], sth[sid[pf]] = w, h
        pix = tape[e["addr"]: e["addr"] + w * h]
        colpages[pf] = []
        for u in range(w):
            colpages[pf].append((cbase + len(data)) >> 8)
            col = bytes(pix[y * w + u] for y in range(h))
            data += col + b"\xff" * (256 - h)
    place("SPRDATA", data)
    assert S["SPRDATA"] == cbase
    for pf in order:
        for u in range(256):
            pg = colpages[pf][min(u, len(colpages[pf]) - 1)]
            chi[sid[pf] * 256 + u], cmid[sid[pf] * 256 + u] = pg >> 8, pg & 255
    place("SCOLHI", chi, 65536); place("SCOLMID", cmid, 65536)
    place("STW", stw); place("STH", sth)

    # ---- things
    th = G["things"]
    dthings = tape[G["things_addr"]: G["things_addr"] + 2 + 8 * len(th)]
    assert struct.unpack_from(">H", dthings, 0)[0] == len(th)
    tabs = {n: bytearray(256) for n in ("THXH", "THXL", "THYH", "THYL", "THSP")}
    n = 0
    for i, t in enumerate(th):
        if t["sprite"] not in sid: continue
        n += 1
        assert n < 255
        r = dthings[2 + 8 * i: 2 + 8 * i + 8]
        tabs["THXH"][n], tabs["THYH"][n], tabs["THXL"][n], tabs["THYL"][n] = r[2], r[3], r[4], r[5]
        tabs["THSP"][n] = sid[t["sprite"]]
    for k in ("THXH", "THXL", "THYH", "THYL", "THSP"):
        place(k, tabs[k])
    S["NTHINGS"] = n

    # ---- trig
    tg = [bytearray(1024) for _ in range(5)]
    for a in range(1024):
        c, s = math.cos(2 * math.pi * a / 1024), math.sin(2 * math.pi * a / 1024)
        tg[0][a] = min(127, round(abs(c) * 127)); tg[1][a] = 1 if c < -1e-9 else 0
        tg[2][a] = min(127, round(abs(s) * 127)); tg[3][a] = 1 if s < -1e-9 else 0
        tg[4][a] = 1 if s > 1e-9 else 0
    place("TG", b"".join(bytes(b) for b in tg), 65536)       # TCM TCS TSM TSS TNS, 1024 each

    # ---- arithmetic and projection
    rng = range(256)
    place("MULLO", bytes((a * b) & 255 for a in rng for b in rng), 65536)
    place("SUB", bytes((a - b) & 255 for a in rng for b in rng), 65536)
    place("VF", bytes(0 if n_ == 0 else min(255, k * 256 // n_) for n_ in rng for k in rng), 65536)
    K = G["K"]
    htf = bytearray(65536)
    for f in range(1, 32768):
        v = round(K * 127 / f)
        htf[f] = 0 if v < 2 else min(255, v)
    place("HTF", htf, 65536)
    focal = (80 * 2 / 2) / math.tan(math.radians(G["fov_deg"] / 2))
    D = 2 * K * 127 / focal                                   # lateral * hps / 256 divided by D/256 is the column offset
    cen = bytearray(65536)
    for v in range(65536):
        sv = v - 65536 if v >= 32768 else v
        cen[v] = max(0, min(255, 104 + round(sv / (D / 256))))
    place("CENTER", cen, 65536)
    top2, k02, np2 = bytearray(65536), bytearray(65536), bytearray(65536)
    for hps in rng:
        bottom = 50 + hps // 2
        for hpx in rng:
            tr = bottom - hpx
            t0, k0 = max(0, tr), max(0, -tr)
            npx = 0 if t0 >= 100 else max(0, min(hpx - k0, 100 - t0))
            top2[hps * 256 + hpx], k02[hps * 256 + hpx], np2[hps * 256 + hpx] = min(t0, 255), min(k0, 255), npx
    place("TOP2", top2, 65536); place("K02", k02, 65536); place("NP2", np2, 65536)
    place("NOT8", bytes(255 - x for x in rng))
    place("INS", bytes(1 if 64 <= x < 144 else 0 for x in rng))
    place("SCC", bytes(x - 64 if 64 <= x < 144 else 0 for x in rng))
    place("SHR1", bytes(x >> 1 for x in rng))
    place("SHR5", bytes(x >> 5 for x in rng))
    place("TR", bytes(0 if x == 255 else 1 for x in rng))
    out = dict(G)
    out.update(spr=S, spr_end=top, spr_ids=sid, spr_lumps=chosen, hdiv=D / 256)
    assert top < (1 << 24), "does not fit in 16 MB"
    with open(prefix_out + ".dat", "wb") as f:
        f.write(b"BFD1")
        for a, b in recs:
            f.write(struct.pack(">II", a, len(b))); f.write(b)
    json.dump(out, open(prefix_out + ".json", "w"))
    print(f"sprites: {len(order)} kinds, {n} things placed, data ends at tape cell {top} ({top >> 10} KB of 16384 KB)")


if __name__ == "__main__":
    build(*(sys.argv[1:3]))
