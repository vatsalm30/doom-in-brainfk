"""Python reference for wall_demo: draws 80 textured wall columns from game.dat exactly the way the
Brainfuck program does (tables only), into a column by column picture."""
import json, struct

G = json.load(open("game.json"))
PICBUF, SH, NCOL = G["picbuf_addr"], 100, 80


def load_tape():
    tape = bytearray(1 << 24)
    dat = open("game.dat", "rb").read()
    pos = 4
    while pos < len(dat):
        a, l = struct.unpack_from(">II", dat, pos); pos += 8
        tape[a:a + l] = dat[pos:pos + l]; pos += l
    return tape


def render(tape, params, ceil_idx, floor_idx):
    """params: list of 80 tuples (texture number 1.., u, wall height px, colormap row 0..31).
    Returns the bytes of the picture area, 80 columns of 128 bytes."""
    pic = bytearray(NCOL * 128)
    for col, (t, u, hp, lv) in enumerate(params):
        base = col * 128
        for r in range(SH):
            pic[base + r] = ceil_idx if r < SH // 2 else floor_idx
        ti = t - 1
        colpage = tape[G["colhi"] + 256 * ti + u] << 16 | tape[G["colmid"] + 256 * ti + u] << 8
        cls = tape[G["texclass"] + ti]
        top = tape[G["rowtop"] + hp]; k0 = tape[G["k0"] + hp]; n = tape[G["npix"] + hp]
        for i in range(n):
            v = tape[G["vt"] + cls * 65536 + hp * 256 + k0 + i]
            texel = tape[colpage + v]
            pic[base + top + i] = tape[G["colormap_addr"] + lv * 256 + texel]
    return bytes(pic)
