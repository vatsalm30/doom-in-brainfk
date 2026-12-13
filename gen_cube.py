import math
import re

N = 48                    # frames per full turn, must be even
TILT = 0.5                # radians the cube leans toward the viewer
DIST = 4.0                # camera distance, the cube is 2 wide
CELLS = 64 * 64 * 3
FLAG = CELLS + 7          # loop flag cell, clear of the angle, key and offset cells
COLOURS = [(0, 0, 255), (0, 255, 255), (255, 255, 255)]    # far, middle, near

VERTS = [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
EDGES = [(a, b) for a in range(8) for b in range(a + 1, 8)
         if sum(p != q for p, q in zip(VERTS[a], VERTS[b])) == 1]


def note(text):
    return re.sub(r"[+\-<>\[\],.#]", " ", text) + "\n"


def transform(k):
    ay = 2 * math.pi * k / N
    out = []
    for x, y, z in VERTS:
        x1 = x * math.cos(ay) + z * math.sin(ay)
        z1 = -x * math.sin(ay) + z * math.cos(ay)
        y2 = y * math.cos(TILT) - z1 * math.sin(TILT)
        z2 = y * math.sin(TILT) + z1 * math.cos(TILT) + DIST
        out.append((x1, y2, z2))
    return out


FOCAL = 29 / max(max(abs(x / z), abs(y / z)) for k in range(N) for x, y, z in transform(k))


def line(x0, y0, x1, y1):
    dx, dy = abs(x1 - x0), -abs(y1 - y0)
    sx, sy = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
    err = dx + dy
    while True:
        yield x0, y0
        if (x0, y0) == (x1, y1):
            return
        e2 = 2 * err
        if e2 >= dy: err += dy; x0 += sx
        if e2 <= dx: err += dx; y0 += sy


def render(k):
    pts = transform(k)
    scr = [(round(31.5 + FOCAL * x / z), round(31.5 - FOCAL * y / z)) for x, y, z in pts]
    fb = [0] * CELLS
    far_first = sorted(EDGES, key=lambda e: -(pts[e[0]][2] + pts[e[1]][2]))
    for rank, (a, b) in enumerate(far_first):
        for x, y in line(*scr[a], *scr[b]):
            fb[(y * 64 + x) * 3: (y * 64 + x) * 3 + 3] = COLOURS[rank // 4]
    return fb


def build():
    frames = [render(k) for k in range(N)]
    cur = [0] * CELLS
    pos = 0
    code = [note("Wireframe cube: the frames are worked out ahead of time and played in a loop")]

    def sweep(target, ascending):
        nonlocal pos
        changed = [i for i in range(CELLS) if cur[i] != target[i]]
        for i in (changed if ascending else reversed(changed)):
            code.append((">" if i > pos else "<") * abs(i - pos))
            pos = i
            d = (target[i] - cur[i]) & 255
            code.append("+" * d if d <= 128 else "-" * (256 - d))
            cur[i] = target[i]
        code.append("\n")

    sweep(frames[N - 1], True)                      # start from the last frame on a blank screen
    code.append(">" * (FLAG - pos) + "+\n")         # set the loop flag
    pos = FLAG
    code.append("[\n")
    for k in range(N):
        sweep(frames[k], ascending=(k % 2 == 1))    # even frames sweep down, odd frames up
        code.append("#\n")
    code.append(">" * (FLAG - pos) + "]\n")         # back to the flag and repeat
    return "".join(code)


if __name__ == "__main__":
    text = build()
    open("cube.bf", "w").write(text)
    print("wrote cube.bf,", len(text) // 1024, "KB")
