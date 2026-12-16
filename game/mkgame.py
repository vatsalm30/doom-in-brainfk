#!/usr/bin/env python3
"""mkgame.py WADFILE MAPNAME OUT_PREFIX [GRID]: everything the Brainfuck Doom engine needs from a WAD, as one
data file (OUT_PREFIX.dat, loaded with bf2macho -d) and a description for the generators (OUT_PREFIX.json).

It contains what mkassets.py makes (palette, colormap, sprites, textures, flats, see there) plus:
  * wall textures again, stored column by column (a column is h bytes in a row), and for each texture a
    256 entry table  u -> address of column (u mod width)  so the engine can step with an 8 bit counter
  * texture directory (TEXTAB), 8 bytes each: column 0 address (3), width (2), height (1), 2 spare
  * trig tables: SIN (1280 entries of signed 8.8, angle unit = 1/1024 turn, cos(a) = SIN[a + 256]),
    COLOFF (angle offset of each of 80 screen columns, signed, units of 1/1024 turn),
    COSFIX (256 / cos(offset) of each column, unsigned 8.8, to remove fish eye)
  * the map as a GRID x GRID grid (default 128): MAPT one byte per cell = 0 for open, else texture number
    (1 = first texture in the directory), MAPL the light level of that wall as a COLORMAP row 0..31
  * things (monsters, items, decorations) of skill 3 with a known sprite, 8 bytes each
  * doors and exit switches: door sectors become wall cells (closed) and tables for opening them, see door_blocks.py
All numbers wider than a byte are big endian. Addresses are tape cells."""
import json, math, struct, sys
import mkassets as A

NCOL, FOV_DEG = 80, 70.0
SPRITE_OF = {   # Doom thing type -> sprite name prefix (frame A is the standing one)
    3004: "POSS", 9: "SPOS", 3001: "TROO", 3002: "SARG", 58: "SARG", 3006: "SKUL", 3005: "HEAD", 3003: "BOSS",
    69: "BOS2", 64: "VILE", 65: "CPOS", 66: "SKEL", 67: "FATT", 68: "BSPI", 71: "PAIN", 84: "SSWV", 16: "CYBR", 7: "SPID",
    2001: "SHOT", 2002: "MGUN", 2003: "LAUN", 2004: "PLAS", 2005: "CSAW", 2006: "BFUG", 82: "SGN2",
    2007: "CLIP", 2008: "SHEL", 2010: "ROCK", 2047: "CELL", 2048: "AMMO", 2049: "SBOX", 2046: "BROK", 17: "CELP", 8: "BPAK",
    2011: "STIM", 2012: "MEDI", 2013: "SOUL", 2014: "BON1", 2015: "BON2", 2018: "ARM1", 2019: "ARM2",
    2022: "PINV", 2023: "PSTR", 2024: "PINS", 2025: "SUIT", 2026: "PMAP", 2045: "PVIS", 83: "MEGA",
    5: "BKEY", 6: "YKEY", 13: "RKEY", 38: "RSKU", 39: "YSKU", 40: "BSKU",
    2035: "BAR1", 2028: "COLU", 48: "ELEC", 34: "CAND", 35: "CBRA", 43: "TRE1", 54: "TRE2", 47: "SMIT", 30: "COL1",
    31: "COL2", 32: "COL3", 33: "COL4", 36: "COL5", 37: "COL6", 41: "CEYE", 42: "FSKU", 44: "TBLU", 45: "TGRN",
    46: "TRED", 55: "SMBT", 56: "SMGT", 57: "SMRT", 70: "FCAN", 85: "TLMP", 86: "TLP2", 25: "POL1", 26: "POL6",
    27: "POL4", 28: "POL2", 29: "POL3", 10: "PLAY", 12: "PLAY", 15: "PLAY", 18: "POSS", 19: "SPOS", 20: "TROO",
    21: "SARG", 22: "HEAD", 23: "SKUL", 24: "POL5", 49: "GOR1", 50: "GOR2", 51: "GOR3", 52: "GOR4", 53: "GOR5",
    59: "GOR2", 60: "GOR4", 61: "GOR3", 62: "GOR5", 63: "GOR1", 72: "KEEN", 73: "HDB1", 74: "HDB2", 75: "HDB3",
    76: "HDB4", 77: "HDB5", 78: "HDB6", 79: "POB1", 80: "POB2", 81: "BRS1",
}
START_TYPES = {1, 2, 3, 4, 11}
MAX_THINGS = 215                                     # leaves room for the extra enemies mkact adds (at most 32)
ENEMY_SPRITES = {"POSS", "SPOS", "TROO", "SARG", "HEAD", "SKUL", "BOSS", "BOS2", "CPOS", "SKEL", "FATT", "BSPI", "PAIN", "SSWV",
                 "VILE", "CYBR", "SPID"}
BLOCKING_SPRITES = {"BAR1", "COLU", "ELEC", "CBRA"}
ITEM_TYPES = {2001, 2002, 2003, 2004, 2005, 2006, 82, 2007, 2008, 2010, 2047, 2048, 2049, 2046, 17, 8, 2011, 2012, 2013, 2014,
              2015, 2018, 2019, 2022, 2023, 2024, 2025, 2026, 2045, 83, 5, 6, 13, 38, 39, 40}
# manual door linedefs: special -> (key needed 0 none / 1 blue / 2 yellow / 3 red, stays open)
DOOR_SPECIAL = {1: (0, 0), 26: (1, 0), 27: (2, 0), 28: (3, 0), 31: (0, 1), 32: (1, 1), 33: (3, 1), 34: (2, 1)}
EXIT_SPECIAL = {11: 255, 51: 254}                    # exit switches -> number in the DID table (normal, secret)


def episode_maps(names):
    """the maps of the first episode in WAD order (E1M1..E1M9), or MAP01.. for a Doom 2 style WAD"""
    import re
    return [n for n in names if re.fullmatch(r"E1M\d", n)] or [n for n in names if re.fullmatch(r"MAP\d\d", n)]


def pool_prefixes(ls, data):
    """sprite name prefixes of every thing that can appear on any map of the episode (the sprite pool is shared, so the
    same program can run every level with only the map data swapped)"""
    found = set()
    for mp in episode_maps([l[0] for l in ls]):
        i = next(i for i, l in enumerate(ls) if l[0] == mp)
        n, pos, size = ls[i + 1]
        assert n == "THINGS"
        for k in range(size // 10):
            x, y, a, t, f = struct.unpack_from("<hhhhh", data, pos + 10 * k)
            if t in SPRITE_OF and t not in START_TYPES and (f & 2):
                found.add(SPRITE_OF[t])
    return sorted(found)


def be(v, n):
    return int(v).to_bytes(n, "big", signed=v < 0)


def align(x, n=256):
    return (x + n - 1) // n * n


def build(wad, mapname, grid):
    r = A.convert(wad)
    data, L, get, names = r["data"], r["L"], r["get"], r["names"]
    assets, blob = r["assets"], r["blob"]
    out = {"palette_addr": A.PAL, "colormap_addr": A.CMAP, "picbuf_addr": A.PICBUF, "work_addr": A.WORK,
           "transparent": A.TRANSP, "palette": [list(r["palette"][3 * i:3 * i + 3]) for i in range(256)], **assets}
    recs = [(A.PAL, r["palette"]), (A.CMAP, r["colormap"]), (A.ASSETS, bytes(blob))]
    top = align(A.ASSETS + len(blob))

    # --- wall textures, column by column, every column padded to 256 bytes so that (column address >> 8, row)
    #     are the two lower address bytes of a texel.  COLHI / COLMID: for texture t (1..) and u (0..255, wraps at
    #     the texture width) the two upper bytes of that column's address.
    def place(blob_, al=256):
        nonlocal top
        top = align(top, al)
        addr = top
        recs.append((addr, bytes(blob_)))
        top += len(blob_)
        return addr

    tex_names = sorted(assets["textures"])
    tdata, colpage, textab = bytearray(), {}, bytearray()
    tbase = align(top, 256)
    for name in tex_names:
        e = assets["textures"][name]
        assert e["h"] <= 128, name
        row = blob[e["addr"] - A.ASSETS: e["addr"] - A.ASSETS + e["w"] * e["h"]]
        colpage[name] = []
        for u in range(e["w"]):
            colpage[name].append((tbase + len(tdata)) >> 8)
            col = bytes(0 if row[v * e["w"] + u] == A.TRANSP else row[v * e["w"] + u] for v in range(e["h"]))
            tdata.extend(col + b"\0" * (256 - e["h"]))
        textab += be(colpage[name][0] << 8, 3) + be(e["w"], 2) + be(e["h"], 1) + b"\0\0"
    top = tbase
    place(tdata)
    colhi = bytearray(); colmid = bytearray()
    for name in tex_names:
        for u in range(256):
            pg = colpage[name][u % len(colpage[name])]
            colhi.append(pg >> 8); colmid.append(pg & 255)
    colhi_a = place(colhi, 65536); colmid_a = place(colmid, 65536)
    textab_addr = place(textab)
    heights = sorted({assets["textures"][n]["h"] for n in tex_names})
    texclass = bytes(heights.index(assets["textures"][n]["h"]) for n in tex_names)
    texclass_a = place(texclass)
    SH = 100                                          # picture height
    vt = bytearray()
    for th in heights:
        for hp in range(256):
            for k in range(256):
                vt.append(0 if (hp == 0 or k >= hp) else min(th - 1, k * th // hp))
    vt_a = place(vt, 65536)
    rowtop_a = place(bytes(max(0, SH // 2 - hp // 2) for hp in range(256)))
    k0_a = place(bytes(max(0, (hp - SH) // 2) for hp in range(256)))
    npix_a = place(bytes(min(hp, SH) for hp in range(256)))
    pic_mid, pic_hi = (A.PICBUF >> 8) & 255, A.PICBUF >> 16
    collo_a = place(bytes((c & 1) * 128 for c in range(NCOL)) + bytes(256 - NCOL))
    colmidt_a = place(bytes(pic_mid + (c >> 1) for c in range(NCOL)) + bytes(256 - NCOL))
    out.update(texture_order=tex_names, tex_data=tbase, colhi=colhi_a, colmid=colmid_a, textab=textab_addr,
               texclass=texclass_a, heights=heights, vt=vt_a, rowtop=rowtop_a, k0=k0_a, npix=npix_a,
               collo=collo_a, colmidt=colmidt_a, pic_h=SH)

    # --- trig tables
    tt = align(top)
    sin = b"".join(be(round(math.sin(2 * math.pi * i / 1024) * 256), 2) for i in range(1280))
    focal = (NCOL / 2) / math.tan(math.radians(FOV_DEG / 2))
    off, fix = [], []
    for i in range(NCOL):
        x = i + 0.5 - NCOL / 2
        off.append(round(math.degrees(math.atan2(x, focal)) / 360 * 1024))
        fix.append(round(256 * math.sqrt(1 + (x / focal) ** 2)))
    coloff = b"".join(be(v, 2) for v in off)
    cosfix = b"".join(be(v, 2) for v in fix)
    recs += [(tt, sin), (tt + 2560, coloff), (tt + 2560 + 160, cosfix)]
    out.update(sin=tt, coloff=tt + 2560, cosfix=tt + 2720, ncol=NCOL, fov_deg=FOV_DEG)

    # --- map
    ls = A.lumps(data)
    idx = next(i for i, l in enumerate(ls) if l[0] == mapname)
    m = {n: data[p:p + s] for n, p, s in ls[idx + 1: idx + 11]}
    verts = [struct.unpack_from("<hh", m["VERTEXES"], 4 * i) for i in range(len(m["VERTEXES"]) // 4)]
    lines = [struct.unpack_from("<hhhhhhh", m["LINEDEFS"], 14 * i) for i in range(len(m["LINEDEFS"]) // 14)]
    sides = [struct.unpack_from("<hh8s8s8sh", m["SIDEDEFS"], 30 * i) for i in range(len(m["SIDEDEFS"]) // 30)]
    sectors = [struct.unpack_from("<hh8s8shhh", m["SECTORS"], 26 * i) for i in range(len(m["SECTORS"]) // 26)]
    things = [struct.unpack_from("<hhhhh", m["THINGS"], 10 * i) for i in range(len(m["THINGS"]) // 10)]
    xs = [v[0] for v in verts]; ys = [v[1] for v in verts]
    minx, maxx, miny, maxy = min(xs), max(xs), min(ys), max(ys)
    size = math.ceil(max(maxx - minx, maxy - miny) / (grid - 4))
    ox = (grid * size - (maxx - minx)) / 2
    oy = (grid * size - (maxy - miny)) / 2

    def cell(x, y):                                  # map units -> cell coordinates, y flipped (row 0 is north)
        return ((x - minx) + ox) / size, ((maxy - y) + oy) / size

    tex_id = {n: i + 1 for i, n in enumerate(tex_names)}
    nm = lambda b: b.split(b"\0")[0].decode("ascii", "ignore").upper()
    mapt, mapl = [0] * (grid * grid), [0] * (grid * grid)
    unknown = set()
    for v1, v2, flags, special, tag, right, left in lines:
        if left != -1 and (flags & 4):
            continue
        side = right if right != -1 else left
        if side == -1:
            continue
        tn = nm(sides[side][4]) or nm(sides[side][2])
        t = tex_id.get(tn)
        if t is None:
            unknown.add(tn); t = tex_id.get(nm(sides[side][2]), 1)
        light = sectors[sides[side][5]][4]
        lvl = max(0, min(31, (255 - light) >> 3))
        (x1, y1), (x2, y2) = cell(*verts[v1]), cell(*verts[v2])
        n = int(max(abs(x2 - x1), abs(y2 - y1)) * 3) + 1
        for i in range(n + 1):
            gx = int(x1 + (x2 - x1) * i / n); gy = int(y1 + (y2 - y1) * i / n)
            if 0 <= gx < grid and 0 <= gy < grid:
                mapt[gy * grid + gx] = t; mapl[gy * grid + gx] = lvl
    # --- doors (manual door linedefs) and exit switches. A door is the set of open cells along the two faces of its
    #     sector; it starts as wall (closed) and the program opens it by clearing those cells.
    def raster(v1, v2):
        (x1, y1), (x2, y2) = cell(*verts[v1]), cell(*verts[v2])
        n = int(max(abs(x2 - x1), abs(y2 - y1)) * 3) + 1
        out_ = []
        for i in range(n + 1):
            gx = int(x1 + (x2 - x1) * i / n); gy = int(y1 + (y2 - y1) * i / n)
            if 0 <= gx < grid and 0 <= gy < grid and (gx, gy) not in out_:
                out_.append((gx, gy))
        return out_

    door_sec = {}
    for v1, v2, flags, special, tag, right, left in lines:
        if special in DOOR_SPECIAL and left != -1:
            door_sec.setdefault(sides[left][5], DOOR_SPECIAL[special])
    doors = []
    for sec, (key, stay) in sorted(door_sec.items()):
        cells_, texname = [], None
        for v1, v2, flags, special, tag, right, left in lines:
            if right == -1 or left == -1 or sec not in (sides[right][5], sides[left][5]):
                continue
            for sd in (right, left):
                if sides[sd][5] == sec and texname is None and nm(sides[sd][2]) not in ("", "-"):
                    texname = nm(sides[sd][2])
            for c in raster(v1, v2):
                if mapt[c[1] * grid + c[0]] == 0 and c not in cells_:
                    cells_.append(c)
        if not cells_:
            continue
        assert len(cells_) <= 16, "door of sector %d has %d cells" % (sec, len(cells_))
        t = tex_id.get(texname or "DOOR1") or tex_id["DOOR1"]
        lvl = max(0, min(31, (255 - sectors[sec][4]) >> 3))
        for c in cells_:
            mapt[c[1] * grid + c[0]] = t; mapl[c[1] * grid + c[0]] = lvl
        doors.append(dict(sector=sec, key=key, stay=stay, tex=t, cells=cells_))
    assert len(doors) <= 100, "more than 100 doors"
    exits = []
    switch_ids = {t for n_, t in tex_id.items() if n_.startswith("SW1")}
    for v1, v2, flags, special, tag, right, left in lines:
        if special in EXIT_SPECIAL:
            for c in raster(v1, v2):
                t = mapt[c[1] * grid + c[0]]
                if t in switch_ids and not any(e[:2] == c for e in exits):
                    exits.append((c[0], c[1], t, EXIT_SPECIAL[special]))
    assert len(exits) <= 16, "too many exit switch cells"

    common = max(set(mapt) - {0}, key=mapt.count)
    for k in range(grid):
        for c in (k, (grid - 1) * grid + k, k * grid, k * grid + grid - 1):
            mapt[c] = common; mapl[c] = 16
    p1 = next(t for t in things if t[3] == 1)
    px, py = cell(p1[0], p1[1])
    if mapt[int(py) * grid + int(px)]:
        bx, by = min(((x, y) for y in range(grid) for x in range(grid) if not mapt[y * grid + x]),
                     key=lambda c: (c[0] + 0.5 - px) ** 2 + (c[1] + 0.5 - py) ** 2)
        px, py = bx + 0.5, by + 0.5
    ang = round(p1[2] / 360 * 1024) % 1024
    mh = align(tt + 2720 + 160)
    header = be(grid, 2) + be(grid, 2) + be(size, 2) + be(int(px * 256), 2) + be(int(py * 256), 2) + be(ang, 2)
    mapt_a, mapl_a = align(mh + 16), align(align(mh + 16) + grid * grid)
    recs += [(mh, header), (mapt_a, bytes(mapt)), (mapl_a, bytes(mapl))]
    # things of skill 3 (flag 2) that have a sprite
    tl, kept = bytearray(), []
    for x, y, a, t, f in things:
        if t in START_TYPES or not (f & 2) or t not in SPRITE_OF:
            continue
        cx, cy = cell(x, y)
        tl += be(t, 2) + be(int(cx), 1) + be(int(cy), 1) + be(int((cx % 1) * 256), 1) + be(int((cy % 1) * 256), 1) \
              + be(round(a / 360 * 1024) % 1024, 2)
        kept.append({"type": t, "sprite": SPRITE_OF[t], "x": round(cx, 3), "y": round(cy, 3), "angle": a})
    ta = align(mapl_a + grid * grid)
    if len(kept) > MAX_THINGS:                       # thing numbers are one byte: leave out scenery, last ones first
        def rank(t):                                 # higher = more worth keeping
            sp = t["sprite"]
            if sp in ENEMY_SPRITES: return 3
            if sp in BLOCKING_SPRITES or t["type"] in ITEM_TYPES: return 2
            return 1
        order = sorted(range(len(kept)), key=lambda i: (rank(kept[i]), -i))      # worst first
        drop = set(order[:len(kept) - MAX_THINGS])
        tl = bytearray(b"".join(bytes(tl[8 * i:8 * i + 8]) for i in range(len(kept)) if i not in drop))
        print(f"{mapname}: {len(drop)} of {len(kept)} things left out (the limit is {MAX_THINGS})")
        kept = [t for i, t in enumerate(kept) if i not in drop]
    assert len(kept) <= 255, "more than 255 things"
    recs += [(ta, (be(len(kept), 2) + bytes(tl)).ljust(2 + 8 * 255, b"\0"))]       # fixed size: every map has the same layout
    # --- door tables. DID: [y][x] 256 per row, door number 1..15 or 255 for an exit switch. DCX, DCY: [cell k][door],
    #     DCNT/DTEX/DKEY/DSTAY: [door], DST: [door] the state the program keeps (0 closed, 1..250 open for that many
    #     ticks, 251 stays open), SWON: texture -> the same switch switched on, EXX/EXY/EXT: the exit switch cells.
    top = align(ta + 2 + 8 * 255)
    did = bytearray(65536)
    dcx, dcy = bytearray(4096), bytearray(4096)
    dcnt, dtex, dkey, dstay = (bytearray(256) for _ in range(4))
    for i, d in enumerate(doors, 1):
        dcnt[i], dtex[i], dkey[i], dstay[i] = len(d["cells"]), d["tex"], d["key"], d["stay"]
        for k, (cx, cy) in enumerate(d["cells"]):
            dcx[k * 256 + i], dcy[k * 256 + i] = cx, cy
            did[cy * 256 + cx] = i
    exx, exy, ext = bytearray(256), bytearray(256), bytearray(256)
    for i, (cx, cy, t, kind) in enumerate(exits, 1):
        exx[i], exy[i], ext[i] = cx, cy, t
        did[cy * 256 + cx] = kind
    swon = bytearray(256)
    for n_, t in tex_id.items():
        if n_.startswith("SW1") and ("SW2" + n_[3:]) in tex_id:
            swon[t] = tex_id["SW2" + n_[3:]]
    door = {}
    for nm_, blob, al in (("DID", did, 65536), ("DCX", dcx, 4096), ("DCY", dcy, 4096), ("DCNT", dcnt, 256),
                          ("DTEX", dtex, 256), ("DKEY", dkey, 256), ("DSTAY", dstay, 256), ("DST", bytes(256), 256),
                          ("SWON", swon, 256), ("EXX", exx, 256), ("EXY", exy, 256), ("EXT", ext, 256)):
        top = align(top, al)
        door[nm_] = top
        recs.append((top, bytes(blob)))
        top += len(blob)
    door.update(ND=len(doors), NEX=len(exits))
    out.update(door=door, doors=[dict(sector=d["sector"], key=d["key"], stay=d["stay"], tex=d["tex"], cells=d["cells"]) for d in doors],
               exits=exits)
    out.update(map=mapname, grid=grid, cell_units=size, map_header=mh, mapt=mapt_a, mapl=mapl_a,
               start=[px, py, ang], things_addr=ta, things=kept, pool_prefixes=pool_prefixes(ls, data), unknown_textures=sorted(unknown),
               angle_note="angle unit 1/1024 turn, counter clockwise from east as in Doom; cell rows run south (y down)",
               end=align(top))
    assert out["end"] < (1 << 24), "does not fit in 16 MB"
    return recs, out


def main():
    wad, mapname, prefix = sys.argv[1:4]
    grid = int(sys.argv[4]) if len(sys.argv) > 4 else 128
    recs, out = build(wad, mapname, grid)
    with open(prefix + ".dat", "wb") as f:
        f.write(b"BFD1")
        for a, b in recs:
            f.write(struct.pack(">II", a, len(b))); f.write(b)
    json.dump(out, open(prefix + ".json", "w"))
    print(f"{mapname}: {grid}x{grid} grid, {out['cell_units']} units per cell, {len(out['things'])} things, "
          f"{len(out['texture_order'])} textures; data ends at tape cell {out['end']} ({out['end'] >> 10} KB)")
    if out["unknown_textures"]:
        print("textures not found (used the first side's):", ", ".join(out["unknown_textures"]))


if __name__ == "__main__":
    main()
