"""Python reference for multi_sprites: three monsters in the pillar scene, drawn far to near."""
from sprite_model import W, H, load, pixels
import sprite_scale_model as M

NAMES = ["TROOA1", "POSSA1", "SARGA1"]
START = [(0, 0), (1, 2), (0, 4)]             # (distance level, position) of each monster at the start
MARK_Y, MARK_H, MARK_W = 2, 4, 6             # selection squares: x = 4 + 10 * monster


def scaled(a, name, lv, xi):
    e = a["sprites"][name]
    f = M.DIST[0] / M.DIST[lv]
    ws, hs = max(1, round(e["w"] * f)), max(1, round(e["h"] * f))
    yc = M.HORIZON + M.CONTACT // M.DIST[lv]
    return M.XC[xi] - ws // 2, yc - hs, ws, hs, (lambda x, y: (y * e["h"] // hs) * e["w"] + x * e["w"] // ws)


def marker_colours(a):
    return M.near(a, (60, 60, 60)), M.near(a, (255, 220, 0))


def frame(a, blob, states, sel):
    c = M.colours(a)
    pic = [c["ceil"]] * (W * H)
    for y in range(50, H):
        for x in range(W):
            pic[y * W + x] = c["floor"][y - 50]
    for y in range(M.PILLAR[2], M.PILLAR[3]):
        for x in range(M.PILLAR[0], M.PILLAR[1]):
            pic[y * W + x] = c["pil"][(x // 2) % 2]
    dim, bright = marker_colours(a)
    for s in range(3):
        for y in range(MARK_Y, MARK_Y + MARK_H):
            for x in range(4 + 10 * s, 4 + 10 * s + MARK_W):
                pic[y * W + x] = bright if s == sel else dim
    order = sorted(range(3), key=lambda s: (-states[s][0], s))      # far first, ties by number
    for s in order:
        lv, xi = states[s]
        e, px = pixels(a, blob, "sprites", NAMES[s])
        x0, y0, ws, hs, src = scaled(a, NAMES[s], lv, xi)
        for y in range(hs):
            for x in range(ws):
                v = px[src(x, y)]
                X, Y = x0 + x, y0 + y
                if v != 255 and 0 <= X < W and 0 <= Y < H and M.DIST[lv] < M.depth_of_column(X):
                    pic[Y * W + X] = v
    return bytes(pic)


def step(states, sel, keys):
    """One frame of input: keys is a set of 'up','down','left','right','new'. Returns (states, sel)."""
    states = [list(s) for s in states]
    if "new" in keys:
        sel = (sel + 1) % 3
    lv, xi = states[sel]
    if "up" in keys: lv = max(lv - 1, 0)
    if "down" in keys: lv = min(lv + 1, 3)
    if "left" in keys: xi = max(xi - 1, 0)
    if "right" in keys: xi = min(xi + 1, 4)
    states[sel] = [lv, xi]
    return [tuple(s) for s in states], sel
