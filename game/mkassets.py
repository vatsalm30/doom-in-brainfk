#!/usr/bin/env python3
"""mkassets.py WADFILE OUT_PREFIX: turn the graphics of a Doom WAD into a data file for Brainfuck
programs. Writes OUT_PREFIX.dat (loaded onto the tape before the program starts, see bf2macho -d)
and OUT_PREFIX.json (where everything is, for generators to read).

Tape layout (addresses are tape cells):
  0x20000  picture control block (see bf_runtime.c)
  0x22000  palette, 256 colours x R G B (PLAYPAL, first palette)
  0x22400  colormap, 34 light levels x 256 palette indices (COLORMAP)
  0x25000  picture buffer room (64 KB)
  0x36000  free work area for programs (up to 0x3FFFF)
  0x40000  assets, packed one after another (16 byte aligned), each stored row by row, w x h bytes
Pixels are palette indices. Transparent pixels are 255.
Assets: sprites (S_START..S_END), wall textures (TEXTURE1/2 built from PNAMES patches), flats."""
import json, struct, sys

PAL, CMAP, PICBUF, WORK, ASSETS = 0x22000, 0x22400, 0x25000, 0x36000, 0x40000
TRANSP = 255


def lumps(data):
    ident, n, off = struct.unpack_from("<4sii", data, 0)
    assert ident in (b"IWAD", b"PWAD"), "not a WAD file"
    return [(struct.unpack_from("<8s", data, off + 16 * i + 8)[0].split(b"\0")[0].decode("ascii"),
             *struct.unpack_from("<ii", data, off + 16 * i)) for i in range(n)]


def decode_patch(d):
    w, h, left, top = struct.unpack_from("<hhhh", d, 0)
    cols = struct.unpack_from("<%di" % w, d, 8)
    pix = [TRANSP] * (w * h)
    for x, off in enumerate(cols):
        q = off
        while d[q] != 255:
            t, n = d[q], d[q + 1]
            for i in range(n):
                if 0 <= t + i < h:
                    pix[(t + i) * w + x] = d[q + 3 + i]
            q += n + 4
    return w, h, left, top, pix


def convert(wad):
    """Reads a WAD and returns everything the data file needs (see main)."""
    data = open(wad, "rb").read()
    L = lumps(data)
    get = lambda name: next(data[p:p + s] for n, p, s in L if n == name)
    palette = get("PLAYPAL")[:768]
    colormap = get("COLORMAP")
    assets = {"sprites": {}, "textures": {}, "flats": {}}
    blob = bytearray()

    def add(kind, name, w, h, left, top, pix):
        addr = ASSETS + len(blob)
        blob.extend(bytes(pix))
        blob.extend(b"\0" * (-len(blob) % 16))
        assets[kind][name] = {"addr": addr, "w": w, "h": h, "left": left, "top": top}

    names = [l[0] for l in L]
    s0, s1 = names.index("S_START"), names.index("S_END")
    for n, p, s in L[s0 + 1:s1]:
        if s > 8:
            w, h, left, top, pix = decode_patch(data[p:p + s])
            add("sprites", n, w, h, left, top, pix)

    pn = get("PNAMES")
    count = struct.unpack_from("<i", pn, 0)[0]
    pnames = [pn[4 + 8 * i:12 + 8 * i].split(b"\0")[0].decode("ascii").upper() for i in range(count)]
    patch_cache = {}
    for tl in ("TEXTURE1", "TEXTURE2"):
        if tl not in names:
            continue
        td = get(tl)
        num = struct.unpack_from("<i", td, 0)[0]
        for i in range(num):
            off = struct.unpack_from("<i", td, 4 + 4 * i)[0]
            name, masked, w, h, _, pc = struct.unpack_from("<8siHHiH", td, off)
            name = name.split(b"\0")[0].decode("ascii")
            canvas = [TRANSP] * (w * h)
            for k in range(pc):
                ox, oy, pi, _, _ = struct.unpack_from("<hhHhh", td, off + 22 + 10 * k)
                pname = pnames[pi]
                if pname not in patch_cache:
                    patch_cache[pname] = decode_patch(get(pname)) if pname in names else None
                pt = patch_cache[pname]
                if not pt:
                    continue
                pw, ph, _, _, pp = pt
                for y in range(ph):
                    for x in range(pw):
                        v = pp[y * pw + x]
                        if v != TRANSP and 0 <= oy + y < h and 0 <= ox + x < w:
                            canvas[(oy + y) * w + ox + x] = v
            add("textures", name, w, h, 0, 0, canvas)

    f0, f1 = names.index("F_START"), names.index("F_END")
    for n, p, s in L[f0 + 1:f1]:
        if s == 4096:
            add("flats", n, 64, 64, 0, 0, data[p:p + 4096])

    return dict(data=data, L=L, get=get, names=names, palette=palette, colormap=colormap, blob=blob,
                assets=assets, decode=decode_patch)


def main():
    wad, prefix = sys.argv[1], sys.argv[2]
    r = convert(wad)
    palette, colormap, blob, assets = r["palette"], r["colormap"], r["blob"], r["assets"]
    assert ASSETS + len(blob) < (1 << 24), "assets do not fit in 16 MB"
    recs = [(PAL, palette), (CMAP, colormap), (ASSETS, bytes(blob))]
    with open(prefix + ".dat", "wb") as f:
        f.write(b"BFD1")
        for a, b in recs:
            f.write(struct.pack(">II", a, len(b))); f.write(b)
    out = {"palette_addr": PAL, "colormap_addr": CMAP, "picbuf_addr": PICBUF, "work_addr": WORK,
           "assets_end": ASSETS + len(blob), "transparent": TRANSP,
           "palette": [list(palette[3 * i:3 * i + 3]) for i in range(256)], **assets}
    json.dump(out, open(prefix + ".json", "w"))
    print(f"{len(assets['sprites'])} sprites, {len(assets['textures'])} textures, {len(assets['flats'])} flats; "
          f"{len(blob) // 1024} KB of pictures, data file {(len(blob) + 768 + len(colormap)) // 1024} KB, "
          f"ends at tape cell {ASSETS + len(blob)}")


if __name__ == "__main__":
    main()
