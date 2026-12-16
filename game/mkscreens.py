"""mkscreens.py: the full screen pictures of the game (title, skill menu), made from the WAD for mkact.py.

Each is the 80 x 120 picture of the engine (the same memory layout: column c, row r is at 128 * (c % 2) + 256 * (c // 2) + r, so
10240 bytes) so that a Brainfuck loop can copy it into the picture buffer. A picture is made from the 320 x 200 original
by averaging the colours in the box that a picture cell covers (4 x 1.67 pixels) and taking the nearest palette colour."""
import numpy as np
import mkassets as A

W0, H0, NCOL, NROW = 320, 200, 80, 120


class Wad:
    def __init__(self, path):
        self.data = open(path, "rb").read()
        self.ls = {n: (p, s) for n, p, s in A.lumps(self.data)}
        pal = self.data[self.ls["PLAYPAL"][0]: self.ls["PLAYPAL"][0] + 768]
        self.pal = np.array([[pal[3 * i], pal[3 * i + 1], pal[3 * i + 2]] for i in range(256)], dtype=float)

    def patch(self, name):
        p, s = self.ls[name]
        return A.decode_patch(self.data[p:p + s])

    def has(self, name):
        return name in self.ls


def canvas():
    return np.zeros((H0, W0, 3)), np.zeros((H0, W0), dtype=bool)


def put(wad, rgb, mask, name, x, y, centered_origin=True):
    w, h, left, top, pix = wad.patch(name)
    x0, y0 = (x - left, y - top) if centered_origin else (x, y)
    for yy in range(h):
        for xx in range(w):
            v = pix[yy * w + xx]
            if v != 255 and 0 <= x0 + xx < W0 and 0 <= y0 + yy < H0:
                rgb[y0 + yy, x0 + xx] = wad.pal[v]; mask[y0 + yy, x0 + xx] = True


def resample(wad, rgb):
    """320 x 200 colours -> the 10240 bytes of an 80 x 120 picture"""
    out = np.zeros((NROW, NCOL, 3))
    for r in range(NROW):
        y0, y1 = int(r * H0 / NROW), max(int(r * H0 / NROW) + 1, int(round((r + 1) * H0 / NROW)))
        for c in range(NCOL):
            out[r, c] = rgb[y0:y1, 4 * c:4 * c + 4].reshape(-1, 3).mean(axis=0)
    d = ((out[:, :, None, :] - wad.pal[None, None, :255, :]) ** 2).sum(axis=3)
    idx = d.argmin(axis=2)
    pic = bytearray(10240)
    for c in range(NCOL):
        for r in range(NROW):
            pic[128 * (c % 2) + 256 * (c // 2) + r] = int(idx[r, c])
    return bytes(pic)


def title(wad):
    rgb, mask = canvas()
    put(wad, rgb, mask, "TITLEPIC", 0, 0, centered_origin=False)
    return resample(wad, rgb)


def skill_menu(wad):
    rgb, mask = canvas()
    put(wad, rgb, mask, "TITLEPIC", 0, 0, centered_origin=False)
    rgb *= 0.35                                                   # dimmed background
    put(wad, rgb, mask, "M_SKILL", 54, 38, centered_origin=False)
    for i, nm in enumerate(("M_JKILL", "M_ROUGH", "M_HURT", "M_ULTRA", "M_NMARE")):
        put(wad, rgb, mask, nm, 48, 63 + 16 * i, centered_origin=False)
        if wad.has("STGNUM%d" % (i + 1)):
            put(wad, rgb, mask, "STGNUM%d" % (i + 1), 24, 66 + 16 * i, centered_origin=False)
    return resample(wad, rgb)


def build(path):
    wad = Wad(path)
    return {"TITLE": title(wad), "MENU": skill_menu(wad)}


# ---------------------------------------------------------------------------------------------------- intermission
# digit slots (x, y at 320 x 200): kills % and items % (three digits), time (minutes, seconds: two digits each)
INTER_SLOTS = [(176, 70), (192, 70), (208, 70), (176, 100), (192, 100), (208, 100), (128, 130), (144, 130), (168, 130), (184, 130)]
GLYPH_COLS, GLYPH_ROWS = 4, 10


def resample_region(wad, rgb, c0, c1, r0, r1):
    """like resample for the cells c0 <= c < c1, r0 <= r < r1: an array of palette indices [r - r0][c - c0]"""
    out = np.zeros((r1 - r0, c1 - c0, 3))
    for r in range(r0, r1):
        y0, y1 = int(r * H0 / NROW), max(int(r * H0 / NROW) + 1, int(round((r + 1) * H0 / NROW)))
        for c in range(c0, c1):
            out[r - r0, c - c0] = rgb[y0:y1, 4 * c:4 * c + 4].reshape(-1, 3).mean(axis=0)
    d = ((out[:, :, None, :] - wad.pal[None, None, :255, :]) ** 2).sum(axis=3)
    return d.argmin(axis=2)


def intermission(wad):
    """(picture, [glyph table per slot]); a glyph table has the 4 x 10 cells of digit g (0 to 9, 10 = blank) at
    [(g * 4 + column) * 256 + row]"""
    rgb, mask = canvas()
    if wad.has("WIMAP0"):
        put(wad, rgb, mask, "WIMAP0", 0, 0, centered_origin=False)
    rgb *= 0.4
    put(wad, rgb, mask, "WIF", 98, 8, centered_origin=False)
    for nm, y in (("WIOSTK", 70), ("WIOSTI", 100), ("WITIME", 130)):
        put(wad, rgb, mask, nm, 40, y, centered_origin=False)
    for y in (70, 100):
        put(wad, rgb, mask, "WIPCNT", 224, y, centered_origin=False)
    put(wad, rgb, mask, "WICOLON", 160, 130, centered_origin=False)
    pic = resample(wad, rgb)
    tables = []
    for x, y in INTER_SLOTS:
        c0, r0 = x // 4, int(y * NROW / H0)
        t = bytearray(65536)
        for g in range(11):
            cv = rgb.copy(); mk = mask.copy()
            if g < 10:
                put(wad, cv, mk, "WINUM%d" % g, x, y, centered_origin=False)
            idx = resample_region(wad, cv, c0, c0 + GLYPH_COLS, r0, r0 + GLYPH_ROWS)
            for c in range(GLYPH_COLS):
                for r in range(GLYPH_ROWS):
                    t[(g * 4 + c) * 256 + r] = int(idx[r, c])
        tables.append(bytes(t))
    return pic, tables
