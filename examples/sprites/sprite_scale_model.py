"""Python reference for sprite_scale: a Doom imp drawn at 4 distances and 5 screen positions, hidden
behind a pillar where the pillar is nearer. Mirrors gen_sprite_scale.py."""
from sprite_model import W, H, load, pixels

SPRITE = "TROOA1"
DIST = [10, 20, 30, 40]                     # distance of the sprite at each level
XC = [25, 55, 80, 105, 135]                 # screen x of the sprite centre at each position
PILLAR = (72, 88, 20, 68)                   # x0, x1, y0, y1 (the wall column), at depth PDEPTH
PDEPTH = 25
HORIZON = 50
CONTACT = 460                               # contact row of the feet is HORIZON + CONTACT / dist
YMIN_REDRAW = 38                            # rows from here down are redrawn every frame


def near(a, rgb):
    return min(range(256), key=lambda i: sum((a["palette"][i][k] - rgb[k]) ** 2 for k in range(3)))


def colours(a):
    return {"ceil": near(a, (70, 70, 90)), "pil": (near(a, (120, 100, 80)), near(a, (80, 65, 50))),
            "floor": [near(a, (30 + (y - 50) * 2, 30 + (y - 50) * 2, 36 + (y - 50) * 2)) for y in range(50, 100)]}


def depth_of_column(x):
    return PDEPTH if PILLAR[0] <= x < PILLAR[1] else 255


def scaled(a, lv, xi):
    """(x0, y0, ws, hs, src_pixel_offset_for(x, y)) for a variant."""
    e = a["sprites"][SPRITE]
    f = DIST[0] / DIST[lv]
    ws, hs = max(1, round(e["w"] * f)), max(1, round(e["h"] * f))
    yc = HORIZON + CONTACT // DIST[lv]
    return XC[xi] - ws // 2, yc - hs, ws, hs, (lambda x, y: (y * e["h"] // hs) * e["w"] + x * e["w"] // ws)


def frame(a, blob, lv, xi):
    c = colours(a)
    pic = [c["ceil"]] * (W * H)
    for y in range(50, H):
        for x in range(W):
            pic[y * W + x] = c["floor"][y - 50]
    for y in range(PILLAR[2], PILLAR[3]):
        for x in range(PILLAR[0], PILLAR[1]):
            pic[y * W + x] = c["pil"][(x // 2) % 2]
    e, px = pixels(a, blob, "sprites", SPRITE)
    x0, y0, ws, hs, src = scaled(a, lv, xi)
    for y in range(hs):
        for x in range(ws):
            v = px[src(x, y)]
            X, Y = x0 + x, y0 + y
            if v != 255 and 0 <= X < W and 0 <= Y < H and DIST[lv] < depth_of_column(X):
                pic[Y * W + X] = v
    return bytes(pic)
