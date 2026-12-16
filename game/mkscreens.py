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
