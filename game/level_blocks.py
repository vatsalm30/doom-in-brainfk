"""The level header: numbers that differ from level to level, kept in the tape at HDR so that one Brainfuck program
can run every level (the level change swaps the map data in the tape, see bf_runtime.c and mklevels.py).

  HDR+0  N, the number of things (also the number of sprites to project)     HDR+4,5  player x (cell * 256, 16 bit)
  HDR+1  N + 1 (the program's things loop; the last thing is the fireball, which the difficulty never hides)                                                                HDR+6,7  player y
  HDR+2  ND, the number of doors                                              HDR+8,9  view angle (1/1024 turn)
  HDR+3  NEX, the number of exit switch cells                                 HDR+10   the number of items that count"""
HDR = 0x3F800
H_N, H_N1, H_ND, H_NEX, H_PXH, H_PXL, H_PYH, H_PYL, H_VAH, H_VAL, H_NIT = range(11)


class Header:
    def __init__(self, p, cells):
        self.p = p
        self.w = cells(4)

    def setup(self):
        self.p.setc(self.w, HDR >> 16); self.p.setc(self.w + 1, (HDR >> 8) & 255)

    def read(self, idx, dst):
        """dst := header byte idx (dst can be anywhere on the tape)"""
        p, w = self.p, self.w
        p.clr(dst); p.clr(w + 2); p.setc(w + 2, idx); p.load(w); p.move(w + 3, [dst])


def header_bytes(n, nd, nex, start, n1=None, items=0):
    """start: [x * 256, y * 256, angle]"""
    px, py, va = start
    b = bytes([n, n + 1 if n1 is None else n1, nd, nex, px >> 8, px & 255, py >> 8, py & 255, va >> 8, va & 255, items])
    return b.ljust(256, b"\0")
