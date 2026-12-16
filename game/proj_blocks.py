"""Brainfuck for projectiles (block P). Used by gen_game.py.

The imp's fireball is one object: the last "thing" of the level (index = the header's N, so the sprite code draws it like any
other thing; its sprite is the blank one while it is idle). Its state ST (tables PSP, PNX, PFL):
  0 idle    2..13 exploding (BAL1C0, D0, E0)    20..31 flying (BAL1A0, then BAL1B0)
Launching: the enemy code (hud_blocks.py, block M) puts the index of the shooting imp into the main variable PLQ. When the
fireball is idle it starts at the imp and flies at the player's position as it was at that moment: the velocity of the longer
axis is FIRE_SPEED, the other one is scaled by the table VST (indexed by the two distances in half cells).
Every tick a flying fireball moves, and explodes when the map cell it would enter is a wall (it stays where it was, so the
explosion is drawn in front of the wall) or when it is within 0.43 cells of the player, who then takes the damage of kind 5
(the same code as the enemies' hits: difficulty, armor, flash and sounds).
Talks to the main variables with forward 'copy' and backward 'move', like the other blocks."""
import snd_blocks as snd
from sounds import ID
from level_blocks import H_N

HIT_RADIUS = 110            # 1/256 cell


class Projectiles:
    def __init__(self, p, cells, G, A, diff_cell):
        """diff_cell: the cell where block M keeps the difficulty"""
        self.p, self.G, self.A, self.diff_cell = p, G, A, diff_cell
        self.R, self.S, self.Z = G["ray"], G["spr"], G["act"]
        self.hdr = None
        wn = ["ADD", "CAR", "NOT", "LT", "EQ", "MAP2", "THXH", "THXL", "THYH", "THYL", "THSP", "PSP", "PNX", "PFL", "PXP", "PST", "PEK", "KD", "VST",
              "DMG", "DSW", "DAW", "DHW", "SSU", "EVW"]
        self.W = {n: cells(4) for n in wn}
        vn = ["Z0", "K1", "K127", "ONE", "EKV", "C20", "C2", "C110", "C4",
              "LQ", "SL", "ST", "NS", "F1", "F2", "F3", "F4", "T", "T2",
              "XL", "XH", "YL", "YH", "NXL", "NXH", "NYL", "NYH", "VXL", "VXH", "VYL", "VYH",
              "PXL", "PXH", "PYL", "PYH", "DXL", "DXH", "DYL", "DYH", "SXN", "SYN", "IX", "IY", "RL", "RH", "SG",
              "DAMG", "DIFF", "OLDH", "PA", "PB", "PC", "HIT", "WALL", "NL_", "NH_"]
        self.V = {n: cells() for n in vn}

    def tab(self, win, base, mid=True):
        self.p.setc(self.W[win], base >> 16)
        if mid: self.p.setc(self.W[win] + 1, (base >> 8) & 255)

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
        p, W, V, R, S, Z = self.p, self.W, self.V, self.R, self.S, self.Z
        p.setc(W["ADD"], R["ADD"] >> 16); p.setc(W["CAR"], R["CAR"] >> 16)
        p.setc(W["LT"], R["LT"] >> 16); p.setc(W["EQ"], R["EQ"] >> 16)
        p.setc(W["MAP2"], R["MAPT2"] >> 16)
        self.tab("NOT", S["NOT8"])
        for nm in ("THXH", "THXL", "THYH", "THYL", "THSP"):
            self.tab(nm, S[nm])
        for nm in ("PSP", "PNX", "PFL", "PXP", "PST", "PEK", "KD", "DMG"):
            self.tab(nm, Z[nm] if nm != "DMG" else Z["DMGK"])
        p.setc(W["VST"], Z["VST"] >> 16)
        p.setc(W["DSW"], Z["DMGS"] >> 16); p.setc(W["DSW"] + 1, (Z["DMGS"] >> 8) & 255)
        p.setc(W["DAW"], Z["DA"] >> 16); p.setc(W["DHW"], Z["DHL"] >> 16); p.setc(W["SSU"], Z["SSUB"] >> 16)
        snd.setup(p, W["EVW"])
        for nm, v in (("K1", 1), ("K127", 127), ("C20", 20), ("C2", 2), ("C110", HIT_RADIUS), ("C4", 4)):
            p.setc(V[nm], v)
        p.clr(V["ONE"]); p.add(V["ONE"])

    def reset(self):
        self.p.clr(self.V["ST"])
        self.p.clr(self.A["PLQ"])

    # ------------------------------------------------------------------ arithmetic helpers
    def add16(self, dl, dh, sl, sh):
        p, W, lk = self.p, self.W, self.lk
        lk("ADD", dl, sl); lk("CAR", dl, sl)
        p.copy(W["ADD"] + 3, dl)
        lk("ADD", dh, sh); p.copy(W["ADD"] + 3, dh)
        p.move(W["CAR"] + 3, [dh])

    def negate(self, l, h):
        V, lk = self.V, self.lk
        lk("NOT", None, l, l); lk("NOT", None, h, h)
        self.add16(l, h, V["ONE"], V["Z0"])

    def diff(self, pl, ph, tl, th, rl, rh, sg):          # r = |p - t|, sg = 1 when p < t
        p, V, lk = self.p, self.V, self.lk
        p.copy(pl, rl); p.copy(ph, rh); p.copy(tl, V["NL_"]); p.copy(th, V["NH_"]); self.negate(V["NL_"], V["NH_"])
        self.add16(rl, rh, V["NL_"], V["NH_"])
        lk("LT", V["K127"], rh, sg)
        p.copy(sg, V["T"]); self.if_(V["T"], lambda: self.negate(rl, rh))

    # ------------------------------------------------------------------ the player takes a hit (as in hud_blocks.hurt)
    def hurt(self):
        p, V, W, A, Z = self.p, self.V, self.W, self.A, self.Z
        lk, if_ = self.lk, self.if_
        p.clr(V["OLDH"]); p.copy(A["HEALTH"], V["OLDH"])
        lk("DMG", None, V["EKV"], V["DAMG"])
        p.copy(V["DIFF"], W["DSW"] + 1); p.add(W["DSW"] + 1, (Z["DMGS"] >> 8) & 255)
        lk("DSW", None, V["DAMG"], V["DAMG"])
        p.copy(V["DAMG"], W["DAW"] + 1); p.copy(A["ARMOR"], W["DAW"] + 2); p.load(W["DAW"])
        p.copy(V["DAMG"], W["DHW"] + 1); p.copy(A["ARMOR"], W["DHW"] + 2); p.load(W["DHW"])
        p.copy(A["HEALTH"], W["SSU"] + 1); p.copy(W["DHW"] + 3, W["SSU"] + 2); p.load(W["SSU"])
        p.clr(A["ARMOR"]); p.move(W["DAW"] + 3, [A["ARMOR"]])
        p.clr(A["HEALTH"]); p.move(W["SSU"] + 3, [A["HEALTH"]])
        p.copy(V["DAMG"], V["T"]); p.move(V["T"], [12358])                                   # screen flash
        lk("EQ", V["DAMG"], V["Z0"], V["PA"]); lk("EQ", V["PA"], V["Z0"], V["PA"])             # hurt at all
        lk("EQ", A["HEALTH"], V["Z0"], V["PB"])                                              # dead now
        lk("EQ", V["OLDH"], V["Z0"], V["PC"]); lk("EQ", V["PC"], V["Z0"], V["PC"])           # was alive
        p.copy(V["PB"], V["T"]); p.copy(V["PC"], V["T2"])
        if_(V["T"], lambda: if_(V["T2"], lambda: snd.emit_const(p, W["EVW"], ID["PLAYERDEATH"])))
        lk("EQ", V["PB"], V["Z0"], V["T"]); p.copy(V["PA"], V["T2"])
        if_(V["T"], lambda: if_(V["T2"], lambda: snd.emit_const(p, W["EVW"], ID["PLAYERPAIN"])))

    # ------------------------------------------------------------------ launching
    def put_pos(self):
        """slot position := X, Y"""
        p, W, V = self.p, self.W, self.V
        for win, src in (("THXH", "XH"), ("THXL", "XL"), ("THYH", "YH"), ("THYL", "YL")):
            p.copy(V["SL"], W[win] + 2); p.copy(V[src], W[win] + 3); p.store(W[win])

    def get_pos(self):
        V, lk = self.V, self.lk
        for win, dst in (("THXH", "XH"), ("THXL", "XL"), ("THYH", "YH"), ("THYL", "YL")):
            lk(win, None, V["SL"], V[dst])

    def launch(self):
        p, V, W, lk, if_ = self.p, self.V, self.W, self.lk, self.if_
        for win, dst in (("THXH", "XH"), ("THXL", "XL"), ("THYH", "YH"), ("THYL", "YL")):
            lk(win, None, V["LQ"], V[dst])                 # starts where the imp stands
        self.put_pos()
        for src, dst in (("PXL", "PXL"), ("PXH", "PXH"), ("PYL", "PYL"), ("PYH", "PYH")):
            p.clr(V[dst]); p.copy(self.A[src], V[dst])
        self.diff(V["PXL"], V["PXH"], V["XL"], V["XH"], V["DXL"], V["DXH"], V["SXN"])
        self.diff(V["PYL"], V["PYH"], V["YL"], V["YH"], V["DYL"], V["DYH"], V["SYN"])
        for dh, dl, ix in (("DXH", "DXL", "IX"), ("DYH", "DYL", "IY")):       # distance in half cells
            lk("ADD", V[dh], V[dh], V[ix]); lk("LT", V["K127"], V[dl], V["T"]); lk("ADD", V[ix], V["T"], V[ix])
        lk("VST", V["IX"], V["IY"], V["VXL"]); lk("VST", V["IY"], V["IX"], V["VYL"])
        p.clr(V["VXH"]); p.clr(V["VYH"])
        p.copy(V["SXN"], V["T"]); if_(V["T"], lambda: self.negate(V["VXL"], V["VXH"]))
        p.copy(V["SYN"], V["T"]); if_(V["T"], lambda: self.negate(V["VYL"], V["VYH"]))
        lk("THSP", None, V["LQ"], V["T"]); lk("KD", None, V["T"], V["T2"])        # the shooter's kind picks the fireball
        lk("PEK", None, V["T2"], V["EKV"])
        p.clr(V["ST"]); lk("PST", None, V["T2"], V["ST"])
        snd.emit_const(p, W["EVW"], ID["FIRESHOT"])

    # ------------------------------------------------------------------ per tick
    def update(self):
        p, V, W, A, lk, if_ = self.p, self.V, self.W, self.A, self.lk, self.if_
        p.note("Projectiles: launch, fly, explode")
        p.clr(V["LQ"]); p.copy(A["PLQ"], V["LQ"]); p.clr(A["PLQ"])
        p.clr(V["DIFF"]); p.copy(self.diff_cell, V["DIFF"])
        self.hdr.read(H_N, V["SL"])
        lk("EQ", V["ST"], V["Z0"], V["F2"]); p.copy(V["LQ"], V["F1"])
        if_(V["F1"], lambda: if_(V["F2"], self.launch))

        lk("PNX", None, V["ST"], V["NS"])
        lk("PFL", None, V["ST"], V["F1"])

        def fly():
            self.get_pos()
            p.copy(V["XL"], V["NXL"]); p.copy(V["XH"], V["NXH"]); self.add16(V["NXL"], V["NXH"], V["VXL"], V["VXH"])
            p.copy(V["YL"], V["NYL"]); p.copy(V["YH"], V["NYH"]); self.add16(V["NYL"], V["NYH"], V["VYL"], V["VYH"])
            lk("MAP2", V["NYH"], V["NXH"], V["T"])
            lk("EQ", V["T"], V["Z0"], V["F3"])                                  # F3: the next place is free

            def blocked():
                lk("PXP", None, V["ST"], V["NS"])
                snd.emit_const(p, W["EVW"], ID["FIREXPLODE"])

            def move():
                for src, dst in (("NXL", "XL"), ("NXH", "XH"), ("NYL", "YL"), ("NYH", "YH")):
                    p.copy(V[src], V[dst])
                self.put_pos()
                for s_, d_ in (("PXL", "PXL"), ("PXH", "PXH"), ("PYL", "PYL"), ("PYH", "PYH")):
                    p.clr(V[d_]); p.copy(A[s_], V[d_])
                self.diff(V["PXL"], V["PXH"], V["XL"], V["XH"], V["DXL"], V["DXH"], V["SXN"])
                self.diff(V["PYL"], V["PYH"], V["YL"], V["YH"], V["DYL"], V["DYH"], V["SYN"])
                lk("EQ", V["DXH"], V["Z0"], V["F4"]); lk("LT", V["DXL"], V["C110"], V["T"]); lk("ADD", V["F4"], V["T"], V["HIT"])
                lk("EQ", V["DYH"], V["Z0"], V["F4"]); lk("LT", V["DYL"], V["C110"], V["T"]); lk("ADD", V["F4"], V["T"], V["F4"])
                lk("ADD", V["HIT"], V["F4"], V["HIT"]); lk("EQ", V["HIT"], V["C4"], V["HIT"])

                def hit():
                    self.hurt()
                    lk("PXP", None, V["ST"], V["NS"])
                    snd.emit_const(p, W["EVW"], ID["FIREXPLODE"])
                if_(V["HIT"], hit)
            p.copy(V["F3"], V["F4"])
            lk("EQ", V["F3"], V["Z0"], V["WALL"])
            if_(V["WALL"], blocked)
            if_(V["F4"], move)
        if_(V["F1"], fly)
        p.clr(V["ST"]); p.copy(V["NS"], V["ST"])
        lk("PSP", None, V["ST"], V["T"])
        p.copy(V["SL"], W["THSP"] + 2); p.copy(V["T"], W["THSP"] + 3); p.store(W["THSP"])
