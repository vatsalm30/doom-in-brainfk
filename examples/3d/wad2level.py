#!/usr/bin/env python3
"""wad2level.py WADFILE MAPNAME [out.json]: turn a Doom map into a grid for the Brainfuck raycaster.

Reads the map's VERTEXES, LINEDEFS, SIDEDEFS and THINGS lumps, draws every solid (one sided) wall
line onto a 64 x 48 grid (one grid cell = a block of Doom map units), colours it by texture
name, adds a border, and finds the player 1 start. Two sided lines (doors, windows, steps) stay
open. Writes level.json: {"grid": 3072 numbers, "start": [x, y, m]}."""
import json, struct, sys, zlib

W, H = 64, 48


def lumps(data):
    ident, n, off = struct.unpack_from("<4sii", data, 0)
    assert ident in (b"IWAD", b"PWAD"), "not a WAD file"
    out = []
    for i in range(n):
        pos, size, name = struct.unpack_from("<ii8s", data, off + 16 * i)
        out.append((name.split(b"\0")[0].decode("ascii"), pos, size))
    return out


def read_map(data, name):
    ls = lumps(data)
    idx = next(i for i, l in enumerate(ls) if l[0] == name)
    got = {}
    for nm, pos, size in ls[idx + 1: idx + 11]:
        got[nm] = data[pos: pos + size]
    return got


def main():
    wad, mapname = sys.argv[1], sys.argv[2]
    outname = sys.argv[3] if len(sys.argv) > 3 else "level.json"
    data = open(wad, "rb").read()
    m = read_map(data, mapname)
    verts = [struct.unpack_from("<hh", m["VERTEXES"], 4 * i) for i in range(len(m["VERTEXES"]) // 4)]
    lines = [struct.unpack_from("<hhhhhhh", m["LINEDEFS"], 14 * i) for i in range(len(m["LINEDEFS"]) // 14)]
    sides = [struct.unpack_from("<hh8s8s8sh", m["SIDEDEFS"], 30 * i) for i in range(len(m["SIDEDEFS"]) // 30)]
    things = [struct.unpack_from("<hhhhh", m["THINGS"], 10 * i) for i in range(len(m["THINGS"]) // 10)]

    xs = [v[0] for v in verts]; ys = [v[1] for v in verts]
    minx, maxx, miny, maxy = min(xs), max(xs), min(ys), max(ys)
    scale = max((maxx - minx) / (W - 6), (maxy - miny) / (H - 6))
    ox = (W - (maxx - minx) / scale) / 2
    oy = (H - (maxy - miny) / scale) / 2

    def cell(x, y):
        return (x - minx) / scale + ox, (maxy - y) / scale + oy      # y flips: Doom north is up

    def tex_type(side):
        name = sides[side][4].split(b"\0")[0].decode("ascii", "ignore").upper()
        if name in ("", "-"):
            name = sides[side][2].split(b"\0")[0].decode("ascii", "ignore").upper()
        return 1 + zlib.crc32(name.encode()) % 3

    grid = [0] * (W * H)
    for v1, v2, flags, special, tag, right, left in lines:
        if left != -1 and (flags & 4):
            continue                                                 # two sided: open
        side = right if right != -1 else left
        t = tex_type(side) if side != -1 else 1
        (x1, y1), (x2, y2) = cell(*verts[v1]), cell(*verts[v2])
        n = int(max(abs(x2 - x1), abs(y2 - y1)) * 2) + 1
        for i in range(n + 1):
            gx = int(x1 + (x2 - x1) * i / n); gy = int(y1 + (y2 - y1) * i / n)
            if 0 <= gx < W and 0 <= gy < H:
                grid[gy * W + gx] = t
    for x in range(W):
        grid[x] = grid[(H - 1) * W + x] = 1
    for y in range(H):
        grid[y * W] = grid[y * W + W - 1] = 1

    start = next(t for t in things if t[3] == 1)
    sx, sy = cell(start[0], start[1])
    sx, sy = int(sx), int(sy)
    best = min(((x, y) for y in range(1, H - 1) for x in range(1, W - 1) if grid[y * W + x] == 0),
               key=lambda c: (c[0] - sx) ** 2 + (c[1] - sy) ** 2)
    ang = round(-start[2] / 360 * 128) % 128
    json.dump({"grid": grid, "start": [best[0], best[1], ang], "map": mapname}, open(outname, "w"))
    open_cells = sum(1 for v in grid if v == 0)
    print(f"{mapname}: {maxx - minx} x {maxy - miny} Doom units, {scale:.0f} units per cell, "
          f"{open_cells} open cells, start {best} facing {ang}")
    for y in range(H):
        print("".join(".123"[grid[y * W + x]] if (x, y) != best else "@" for x in range(W)))


main()
