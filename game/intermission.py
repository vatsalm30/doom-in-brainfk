"""Brainfuck for the intermission after a level and the statistics it shows (block I). Used by gen_game.py.

Counters (main variables): KILLS (a monster died: hud_blocks.py), ITEMS (health / armor items picked up: spr_blocks.py), and
the time of the level as TICKS (0..59), SECS, MINS; hud.restart clears them. The total of monsters is what the difficulty
put into the level (block M's NEV), the total of items is in the level header.
show() is what the exit switch runs before it asks the runtime for the next level: it saves the picture buffer, copies the
intermission picture in, draws the percentages and the time with digit glyphs (tables IG0 .. IG9 of mkscreens.py, one per
digit place) and presents the picture until fire / use is pressed, then puts the picture buffer back."""
from level_blocks import H_NIT
from mkscreens import INTER_SLOTS, GLYPH_COLS, GLYPH_ROWS, NROW, H0


class Intermission:
    def __init__(self, p, cells, G, A, screens, nev_cell):
        self.p, self.G, self.A, self.Z, self.scr, self.nev_cell = p, G, A, G["act"], screens, nev_cell
        self.hdr = None
        self.W = {n: cells(4) for n in ("PW", "HW", "TW", "OW", "SW", "GW", "SD", "EQ")}
        self.V = {n: cells() for n in ("TOTK", "TOTI", "KP", "IP", "OFF", "T", "F", "Z0", "K60", "Q")}

    def lk(self, win, mid=None, lo=None, dst=None):
        p, W = self.p, self.W
        if mid is not None: p.copy(mid, W[win] + 1)
        if lo is not None: p.copy(lo, W[win] + 2)
        p.load(W[win])
        if dst is not None: p.copy(W[win] + 3, dst)

    def if_(self, flag, body):
        with self.p.loop(flag):
            body(); self.p.clr(flag)

    def setup(self):
        p, W, V, Z, G = self.p, self.W, self.V, self.Z, self.G
        p.setc(W["PW"], Z["PCT"] >> 16)
        for nm, key in (("HW", "IGH"), ("TW", "IGT"), ("OW", "IGO"), ("SW", "IGS")):
            p.setc(W[nm], Z[key] >> 16); p.setc(W[nm] + 1, (Z[key] >> 8) & 255)
        p.setc(W["EQ"], G["ray"]["EQ"] >> 16)
        p.setc(V["K60"], 60)

    def tick(self):
        """the time of the level: one more tick"""
        p, V, A, lk, if_ = self.p, self.V, self.A, self.lk, self.if_
        p.note("Level time")
        p.add(A["TICKS"])
        p.clr(V["T"]); p.copy(A["TICKS"], V["T"]); lk("EQ", V["T"], V["K60"], V["F"])

        def second():
            p.clr(A["TICKS"]); p.add(A["SECS"])
            p.clr(V["T"]); p.copy(A["SECS"], V["T"]); lk("EQ", V["T"], V["K60"], V["F"])

            def minute():
                p.clr(A["SECS"]); p.add(A["MINS"])
            if_(V["F"], minute)
        if_(V["F"], second)

    def digit(self, slot, off):
        """draw the glyph at offset off (glyph * 4) of the table of this slot into its place of the picture"""
        p, W = self.p, self.W
        x, y = INTER_SLOTS[slot]
        c0, r0 = x // 4, int(y * NROW / H0)
        base = self.Z["IG%d" % slot]
        p.clr(W["GW"]); p.setc(W["GW"], base >> 16)
        for c in range(GLYPH_COLS):
            p.clr(W["GW"] + 1); p.copy(off, W["GW"] + 1); p.add(W["GW"] + 1, c)
            p.clr(W["GW"] + 2)
            col = c0 + c
            a = self.G["picbuf_addr"] + 128 * (col % 2) + 256 * (col // 2) + r0
            for k, v in enumerate((a >> 16, (a >> 8) & 255, a & 255)):
                p.clr(W["SD"] + k)
                if v: p.setc(W["SD"] + k, v)
            for _ in range(GLYPH_ROWS):
                p.load(W["GW"]); p.copy(W["GW"] + 3, W["SD"] + 3); p.store(W["SD"])
                p.add(W["GW"] + 2); p.add(W["SD"] + 2)

    def number(self, slots, value, tables):
        V = self.V
        for slot, tab in zip(slots, tables):
            self.lk(tab, None, value, V["OFF"])
            self.digit(slot, V["OFF"])

    def show(self):
        p, V, W, A, Z, G = self.p, self.V, self.W, self.A, self.Z, self.G
        lk = self.lk
        pic = G["picbuf_addr"]
        p.note("Intermission")
        p.clr(V["TOTK"]); p.copy(self.nev_cell, V["TOTK"])
        self.hdr.read(H_NIT, V["TOTI"])
        self.scr.copy(pic, Z["INSAVE"])
        self.scr.copy(Z["INTER"], pic)
        p.clr(V["T"]); p.copy(A["KILLS"], V["T"]); lk("PW", V["T"], V["TOTK"], V["KP"])
        p.clr(V["T"]); p.copy(A["ITEMS"], V["T"]); lk("PW", V["T"], V["TOTI"], V["IP"])
        self.number((0, 1, 2), V["KP"], ("HW", "TW", "OW"))
        self.number((3, 4, 5), V["IP"], ("HW", "TW", "OW"))
        p.clr(V["T"]); p.copy(A["MINS"], V["T"])
        self.number((6, 7), V["T"], ("TW", "OW"))
        p.clr(V["T"]); p.copy(A["SECS"], V["T"])
        self.number((8, 9), V["T"], ("SW", "OW"))
        self.scr.present_until((12295, 12296))
        self.scr.copy(Z["INSAVE"], pic)
