"""Brainfuck for doors, keys and the exit switch (block D). Used by gen_game.py.

How it works. The ray caster notes which map cell the centre column of the screen hit last (HITX, HITY) and how
far away it was (HITH:HITL, 1/64 cell). When Use is pressed (cell 12295: E, F, Enter or the right mouse button) and that
cell is within 2 cells, the table DID tells what it is: a door number 1..15, or 255 for an exit switch.

A door is a handful of wall cells (table DCX/DCY). Opening one writes 0 into the map (MAPT2 for the picture, MAPB for
walkers); closing writes its texture back. DST[door] is the state: 0 closed, 1..250 open for that many more ticks,
251 stays open. A door that is about to close waits while the player is next to one of its cells.
Doors that need a key check KEYB / KEYY / KEYR (set by picking up the key). The exit switch changes to its
switched on texture and, two seconds later, the level starts over (the same code as the restart after death).

Everything here talks to the main variables with 'copy' forwards and 'move' backwards (a copy reaches only 256
cells back), like the other blocks."""

import snd_blocks as snd
from sounds import ID
from level_blocks import H_ND, H_NEX

OPEN_TICKS, STAY_STATE, RETRY_TICKS, EXIT_TICKS = 240, 251, 30, 120


class Doors:
    def __init__(self, p, cells, G, A, key_colors=None, bar_pixel=None):
        """key_colors: palette index of the blue, yellow and red key; bar_pixel(address): what the status bar picture holds
        there (so a missing key shows the bar again)"""
        self.p, self.G, self.A = p, G, A
        self.key_colors, self.bar_pixel = key_colors, bar_pixel
        self.D, self.R = G["door"], G["ray"]
        self.hdr = None                             # the level header (level_blocks.py), set by gen_game
        self.hud_restart = None
        self.on_exit = None                         # called (it emits code) when the level ends, before the next one is asked for
        wn = ["LT", "EQ", "ADD", "DID", "DCX", "DCY", "DCNT", "DTEX", "DKEY", "DSTAY", "DST", "MT", "MB", "SWON",
              "EXX", "EXY", "EXT", "EVW", "KW"]
        self.W = {n: cells(4) for n in wn}
        vn = ["Z0", "K1", "K2", "K3", "C128", "C251", "C254", "ND", "NEX",
              "USE", "HX", "HY", "HH", "HL", "ID", "NEAR", "NZ", "GO", "GOD", "GOE", "ISEX", "NOTEX",
              "ST", "CL", "NEED", "OK", "STAY", "NEWST", "TEXV", "ONV",
              "K", "CNT", "X", "Y", "I", "CNTI", "PXH", "PYH", "BLK", "FREE", "TX", "EXITT", "EXITK",
              "F1", "F2", "F3", "F4", "F5", "T", "EL", "N1", "N2", "N3", "N4", "N5", "N6"]
        self.V = {n: cells() for n in vn}

    # ------------------------------------------------------------------ helpers
    def lk(self, win, mid=None, lo=None, dst=None):
        p, W = self.p, self.W
        if mid is not None: p.copy(mid, W[win] + 1)
        if lo is not None: p.copy(lo, W[win] + 2)
        p.load(W[win])
        if dst is not None: p.copy(W[win] + 3, dst)

    def if_(self, flag, body):
        with self.p.loop(flag):
            body(); self.p.clr(flag)

    def ifelse(self, flag, a, b):
        p, V = self.p, self.V
        p.copy(flag, V["T"]); p.clr(V["EL"]); p.add(V["EL"])
        with p.loop(V["T"]):
            a(); p.clr(V["EL"]); p.clr(V["T"])
        with p.loop(V["EL"]):
            b(); p.clr(V["EL"])

    def tab(self, win, base, mid=True):
        self.p.setc(self.W[win], base >> 16)
        if mid: self.p.setc(self.W[win] + 1, (base >> 8) & 255)

    def peek(self, src, dst):                       # main variable -> local copy (a forward copy)
        self.p.clr(dst); self.p.copy(src, dst)

    def setup(self):
        p, W, V, D, R = self.p, self.W, self.V, self.D, self.R
        for nm in ("LT", "EQ", "ADD"):
            p.setc(W[nm], R[nm] >> 16)
        p.setc(W["DID"], D["DID"] >> 16)
        p.setc(W["MT"], R["MAPT2"] >> 16); p.setc(W["MB"], self.G["act"]["MAPB"] >> 16)
        p.setc(W["DCX"], D["DCX"] >> 16); p.setc(W["DCY"], D["DCY"] >> 16)
        for nm in ("DCNT", "DTEX", "DKEY", "DSTAY", "DST", "SWON", "EXX", "EXY", "EXT"):
            self.tab(nm, D[nm])
        for nm, v in (("K1", 1), ("K2", 2), ("K3", 3), ("C128", 128), ("C251", STAY_STATE), ("C254", 254)):
            p.setc(V[nm], v)
        snd.setup(p, W["EVW"])
        self.counts()

    def counts(self):
        self.hdr.read(H_ND, self.V["ND"]); self.hdr.read(H_NEX, self.V["NEX"])

    # ------------------------------------------------------------------ writing the map
    def put(self, xv, yv, valv=None):
        """MAPT2 and MAPB at (x, y) := valv (0 when None)"""
        p, W = self.p, self.W
        for win in ("MT", "MB"):
            p.copy(yv, W[win] + 1); p.copy(xv, W[win] + 2)
            p.clr(W[win] + 3)
            if valv is not None: p.copy(valv, W[win] + 3)
            p.store(W[win])

    def cell_loop(self, idv, action):
        """action() once for every cell of door idv, with its position in X, Y"""
        p, W, V, D = self.p, self.W, self.V, self.D
        p.clr(V["K"])
        self.lk("DCNT", None, idv, V["CNT"])
        with p.loop(V["CNT"]):
            p.sub(V["CNT"])
            for win, dst in (("DCX", "X"), ("DCY", "Y")):
                p.copy(V["K"], W[win] + 1); p.setc(W[win] + 1, (D[win] >> 8) & 255)
                p.copy(idv, W[win] + 2); p.load(W[win]); p.copy(W[win] + 3, V[dst])
            action()
            p.add(V["K"])

    def set_state(self, idv, valv):
        p, W = self.p, self.W
        p.copy(idv, W["DST"] + 2); p.copy(valv, W["DST"] + 3); p.store(W["DST"])

    # ------------------------------------------------------------------ per frame
    def update(self):
        p, W, V, A = self.p, self.W, self.V, self.A
        lk, if_, ifelse = self.lk, self.if_, self.ifelse
        p.note("Doors: what is in front of the player, Use")
        p.clr(V["USE"]); p.move(12295, [V["USE"]])
        for src, dst in (("HITX", "HX"), ("HITY", "HY"), ("HITH", "HH"), ("HITL", "HL")):
            self.peek(A[src], V[dst])
        lk("EQ", V["HH"], V["Z0"], V["F1"]); lk("LT", V["HL"], V["C128"], V["F2"])
        lk("ADD", V["F1"], V["F2"], V["F3"]); lk("EQ", V["F3"], V["K2"], V["NEAR"])
        lk("DID", V["HY"], V["HX"], V["ID"])
        lk("EQ", V["ID"], V["Z0"], V["F1"]); lk("EQ", V["F1"], V["Z0"], V["NZ"])
        lk("ADD", V["USE"], V["NEAR"], V["F2"]); lk("ADD", V["F2"], V["NZ"], V["F3"]); lk("EQ", V["F3"], V["K3"], V["GO"])
        lk("LT", V["ID"], V["C254"], V["NOTEX"]); lk("EQ", V["NOTEX"], V["Z0"], V["ISEX"])      # 254, 255: exit switches
        lk("ADD", V["GO"], V["ISEX"], V["F4"]); lk("EQ", V["F4"], V["K2"], V["GOE"])
        lk("ADD", V["GO"], V["NOTEX"], V["F5"]); lk("EQ", V["F5"], V["K2"], V["GOD"])
        if_(V["GOD"], self.door_use)
        if_(V["GOE"], self.exit_use)

        self.draw_keys()

        p.note("Doors: open ones count down and close")
        for src, dst in (("PXH", "PXH"), ("PYH", "PYH")):
            self.peek(A[src], V[dst])
        p.clr(V["I"]); p.add(V["I"]); p.copy(V["ND"], V["CNTI"])
        with p.loop(V["CNTI"]):
            p.sub(V["CNTI"])
            lk("DST", None, V["I"], V["ST"])
            lk("EQ", V["ST"], V["Z0"], V["N1"]); lk("EQ", V["ST"], V["C251"], V["N2"])
            lk("ADD", V["N1"], V["N2"], V["N3"]); lk("EQ", V["N3"], V["Z0"], V["N4"])

            def active():
                p.sub(V["ST"])
                self.set_state(V["I"], V["ST"])
                lk("EQ", V["ST"], V["Z0"], V["N5"])
                if_(V["N5"], self.try_close)
            if_(V["N4"], active)
            p.add(V["I"])

        p.note("Exit switch: a moment later the level starts over")
        lk("EQ", V["EXITT"], V["Z0"], V["F1"]); lk("EQ", V["F1"], V["Z0"], V["F2"])

        def counting():
            p.sub(V["EXITT"])
            lk("EQ", V["EXITT"], V["Z0"], V["F3"])
            def go():                                       # ask the runtime for the next level (cell 12312)
                if self.on_exit: self.on_exit()
                p.clr(12312); p.move(V["EXITK"], [12312])
            if_(V["F3"], go)
        if_(V["F2"], counting)

    def draw_keys(self):
        """the keys you hold, as small coloured squares in the three key slots of the status bar (80 x 120 picture, column
        layout: pixel (x, y) is at PICBUF + 128 x + y); without the key the slot shows the bar again"""
        if not self.key_colors:
            return
        p, V, W, A = self.p, self.V, self.W, self.A
        pic = self.G["picbuf_addr"]
        p.note("Status bar: keys")
        for k, (var, color) in enumerate(zip(("KEYB", "KEYY", "KEYR"), self.key_colors)):
            self.peek(A[var], V["F1"])
            for col in (60, 61):
                for row in range(102 + 6 * k, 106 + 6 * k):
                    addr = pic + 128 * col + row
                    p.clr(W["KW"] + 3); p.setc(W["KW"] + 3, self.bar_pixel(addr))
                    p.copy(V["F1"], V["F2"])
                    self.if_(V["F2"], lambda c=color: (p.clr(W["KW"] + 3), p.setc(W["KW"] + 3, c)))
                    for off, v in ((0, addr >> 16), (1, (addr >> 8) & 255), (2, addr & 255)):
                        p.clr(W["KW"] + off); p.setc(W["KW"] + off, v)
                    p.store(W["KW"])
            p.clr(V["F1"])

    def door_use(self):
        p, V, A = self.p, self.V, self.A
        lk, if_ = self.lk, self.if_
        lk("DST", None, V["ID"], V["ST"]); lk("EQ", V["ST"], V["Z0"], V["CL"])

        def closed():
            lk("DKEY", None, V["ID"], V["NEED"])
            p.clr(V["OK"]); p.add(V["OK"])
            for k, var in ((1, "KEYB"), (2, "KEYY"), (3, "KEYR")):
                lk("EQ", V["NEED"], V["K%d" % k], V["F1"])
                if_(V["F1"], lambda var=var: (p.clr(V["OK"]), p.copy(A[var], V["OK"])))
            p.copy(V["OK"], V["F2"])
            if_(V["OK"], self.open_door)
            lk("EQ", V["F2"], V["Z0"], V["F3"])                           # no key: a refusal
            if_(V["F3"], lambda: snd.emit_const(p, self.W["EVW"], ID["NOWAY"]))
        if_(V["CL"], closed)

    def open_door(self):
        p, V = self.p, self.V
        self.lk("DSTAY", None, V["ID"], V["STAY"])
        p.clr(V["NEWST"]); p.setc(V["NEWST"], OPEN_TICKS)
        self.if_(V["STAY"], lambda: p.setc(V["NEWST"], STAY_STATE - OPEN_TICKS))
        self.set_state(V["ID"], V["NEWST"])
        self.cell_loop(V["ID"], lambda: self.put(V["X"], V["Y"]))
        snd.emit_const(p, self.W["EVW"], ID["DOOROPEN"])

    def try_close(self):
        p, V = self.p, self.V
        lk, if_ = self.lk, self.if_
        p.clr(V["BLK"])

        def check():                                # is the player within one cell of this door cell?
            far = []
            for c, pv, nm in (("X", "PXH", "F1"), ("Y", "PYH", "F3")):
                lk("ADD", V[c], V["K1"], V["T"]); lk("LT", V["T"], V[pv], V[nm])
                lk("ADD", V[pv], V["K1"], V["T"]); lk("LT", V["T"], V[c], V[nm.replace("1", "2").replace("3", "4")])
            lk("ADD", V["F1"], V["F2"], V["F5"]); lk("ADD", V["F3"], V["F4"], V["T"]); lk("ADD", V["F5"], V["T"], V["F5"])
            lk("EQ", V["F5"], V["Z0"], V["F5"])
            if_(V["F5"], lambda: p.add(V["BLK"]))
        self.cell_loop(V["I"], check)
        lk("EQ", V["BLK"], V["Z0"], V["FREE"])

        def close():
            lk("DTEX", None, V["I"], V["TEXV"])
            self.cell_loop(V["I"], lambda: self.put(V["X"], V["Y"], V["TEXV"]))
            p.clr(V["N6"]); self.set_state(V["I"], V["N6"])
            snd.emit_const(p, self.W["EVW"], ID["DOORCLOSE"])

        def wait():
            p.clr(V["N6"]); p.setc(V["N6"], RETRY_TICKS); self.set_state(V["I"], V["N6"])
        self.ifelse(V["FREE"], close, wait)

    def exit_use(self):
        p, V = self.p, self.V
        lk, if_ = self.lk, self.if_
        lk("EQ", V["EXITT"], V["Z0"], V["F1"])

        def switch():
            lk("MT", V["HY"], V["HX"], V["TEXV"])
            lk("SWON", None, V["TEXV"], V["ONV"])
            lk("EQ", V["ONV"], V["Z0"], V["F2"]); lk("EQ", V["F2"], V["Z0"], V["F3"])

            def on():
                p.copy(V["HY"], self.W["MT"] + 1); p.copy(V["HX"], self.W["MT"] + 2)
                p.copy(V["ONV"], self.W["MT"] + 3); p.store(self.W["MT"])
                snd.emit_const(p, self.W["EVW"], ID["SWITCH"])
                p.clr(V["EXITT"]); p.setc(V["EXITT"], EXIT_TICKS)
                p.clr(V["EXITK"]); p.add(V["EXITK"])                      # 1 normal exit, 2 secret exit
                lk("EQ", V["ID"], V["C254"], V["F4"])
                if_(V["F4"], lambda: p.add(V["EXITK"]))
            if_(V["F3"], on)
        if_(V["F1"], switch)

    # ------------------------------------------------------------------ restart: everything as it was
    def reset(self):
        p, V, A, D = self.p, self.V, self.A, self.D
        lk = self.lk
        p.note("Doors: closed again, no keys, switch off")
        self.counts()
        p.clr(V["I"]); p.add(V["I"]); p.copy(V["ND"], V["CNTI"])
        with p.loop(V["CNTI"]):
            p.sub(V["CNTI"])
            lk("DTEX", None, V["I"], V["TEXV"])
            self.cell_loop(V["I"], lambda: self.put(V["X"], V["Y"], V["TEXV"]))
            p.clr(V["N6"]); self.set_state(V["I"], V["N6"])
            p.add(V["I"])
        p.clr(V["I"]); p.add(V["I"]); p.copy(V["NEX"], V["CNTI"])
        with p.loop(V["CNTI"]):
            p.sub(V["CNTI"])
            lk("EXX", None, V["I"], V["X"]); lk("EXY", None, V["I"], V["Y"]); lk("EXT", None, V["I"], V["TEXV"])
            self.put_map(V["X"], V["Y"], V["TEXV"])
            p.add(V["I"])
        for nm in ("KEYB", "KEYY", "KEYR"):
            p.clr(A[nm])
        p.clr(V["EXITT"])

    def put_map(self, xv, yv, valv):                # picture map only (the switch stays a wall either way)
        p, W = self.p, self.W
        p.copy(yv, W["MT"] + 1); p.copy(xv, W["MT"] + 2); p.copy(valv, W["MT"] + 3); p.store(W["MT"])
