"""Python reference for sprite_demo: builds the expected 160x100 picture from assets.json/assets.dat."""
import json, struct

W, H = 160, 100
PICBUF = 0x25000
SPRITES = ["TROOA1", "POSSA1", "SARGA1"]


def load(prefix="assets"):
    a = json.load(open(prefix + ".json"))
    dat = open(prefix + ".dat", "rb").read()
    pos, recs = 4, {}
    while pos < len(dat):
        ad, ln = struct.unpack_from(">II", dat, pos); pos += 8
        recs[ad] = dat[pos:pos + ln]; pos += ln
    return a, recs[0x40000]


def pixels(a, blob, kind, name):
    e = a[kind][name]; o = e["addr"] - 0x40000
    return e, blob[o:o + e["w"] * e["h"]]


def ceiling_index(a):
    best = min(range(256), key=lambda i: sum((a["palette"][i][k] - c) ** 2 for k, c in enumerate((70, 70, 90))))
    return best


def layout(a):
    """(kind, name, x0, y0) of every picture drawn on top of the background."""
    items, x = [], 4
    for n in SPRITES:
        e = a["sprites"][n]
        items.append(("sprites", n, x, 96 - e["h"]))
        x += e["w"] + 6
    return items


def expected(prefix="assets"):
    a, blob = load(prefix)
    pic = [ceiling_index(a)] * (W * H)
    e, fl = pixels(a, blob, "flats", "FLOOR4_8")
    for y in range(50, H):
        for x in range(W):
            pic[y * W + x] = fl[((y - 50) % 64) * 64 + x % 64]
    for kind, n, x0, y0 in layout(a):
        e, px = pixels(a, blob, kind, n)
        for y in range(e["h"]):
            for x in range(e["w"]):
                v = px[y * e["w"] + x]
                if v != 255 and 0 <= x0 + x < W and 0 <= y0 + y < H:
                    pic[(y0 + y) * W + x0 + x] = v
    return bytes(pic)
