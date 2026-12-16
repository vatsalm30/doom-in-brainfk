"""Brainfuck for projectiles (block P). Used by gen_game.py.

The projectiles are NSLOT "things" at the end of the level (indices SL0 .. SL0 + NSLOT - 1, SL0 = the header's N1), so the sprite
code draws them like any other thing; an idle one has the blank sprite. Per slot the state lives in the tape table PRAM
(state, velocity as two 16 bit numbers, the kind it hurts with); the position is in the things tables. States (see mkact.py):
  0 idle, flying 20..31 imp fireball, 50..61 baron fireball, 100..111 rocket, exploding 2..13, 36..47, 66..83.
Launching, both asked for through main variables:
  PLQ = thing index of an imp or baron that shoots: the projectile starts at it and flies at the player's position as it was
        then (the longer axis moves FIRE_SPEED, the other one is scaled by the table VST of the two distances in half cells);
  PLR = 1 when the player fires the rocket launcher: it starts a little in front of the player and flies along the view angle
        (the walking step table MV, the same speed as walking).
Every tick a flying projectile moves one step. A fireball explodes when the map cell it would enter is a wall (MAPT2) or when it
is within 0.43 cells of the player, who then takes the damage of its kind (difficulty, armor, flash and sounds as in hurt()).
A rocket explodes when the cell it would enter is anything that blocks walkers (MAPB: walls, closed doors, barrels, living
enemies). It stays in front of that cell, then the explosion hurts: the main variables SPX, SPY get its cell (block L hurts the
monsters near it, hud_blocks.py) and the player takes damage of kinds 8, 9, 10 by distance (table SPLK).
Talks to the main variables with forward 'copy' and backward 'move', like the other blocks."""
import snd_blocks as snd
from sounds import ID
from level_blocks import H_N1

HIT_RADIUS = 110            # 1/256 cell
NSLOT = 4
ROCKET_START = 4            # the rocket starts this many steps in front of the player
R_PRAM = dict(ST=0, VXL=1, VXH=2, VYL=3, VYH=4, EKS=5)


class Projectiles:
    def __init__(self, p, cells, G, A, diff_cell):
        """diff_cell: the cell where block M keeps the difficulty"""
        self.p, self.G, self.A, self.diff_cell = p, G, A, diff_cell
        self.R, self.S, self.Z = G["ray"], G["spr"], G["act"]
        self.hdr = None
        wn = ["ADD", "CAR", "NOT", "LT", "EQ", "SUB", "MAP2", "MAPB", "THXH", "THXL", "THYH", "THYL", "THSP", "TW", "RW", "VST",
              "DMG", "DSW", "DAW", "DHW", "SSU", "EVW", "MXL", "MXH", "MYL", "MYH"]
        self.W = {n: cells(4) for n in wn}
        vn = ["Z0", "K1", "K127", "ONE", "EKV", "C110", "C4", "NSL",
              "LQ", "LR", "SL", "I", "FS", "CNT", "ST", "NS", "F1", "F2", "F3", "F4", "T", "T2", "TA", "RK",
              "XL", "XH", "YL", "YH", "NXL", "NXH", "NYL", "NYH", "VXL", "VXH", "VYL", "VYH",
              "PXL", "PXH", "PYL", "PYH", "DXL", "DXH", "DYL", "DYH", "SXN", "SYN", "IX", "IY", "NL_", "NH_",
              "DAMG", "DIFF", "OLDH", "PA", "PB", "PC", "HIT", "WALL", "DSUM", "DD"]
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

    def table(self, name, idx, dst):
        """dst := the byte idx of the small table `name` in PTAB (one window, the page is the mid byte)"""
        p, W = self.p, self.W
        p.clr(W["TW"] + 1); p.setc(W["TW"] + 1, ((self.Z["PTAB"] >> 8) & 255) + self.Z["PT"][name])
        p.copy(idx, W["TW"] + 2); p.load(W["TW"]); p.copy(W["TW"] + 3, dst)

    def ram_load(self, field, idx, dst):
        p, W = self.p, self.W
        p.clr(W["RW"] + 1); p.setc(W["RW"] + 1, ((self.Z["PRAM"] >> 8) & 255) + R_PRAM[field])
        p.copy(idx, W["RW"] + 2); p.load(W["RW"]); p.copy(W["RW"] + 3, dst)

    def ram_store(self, field, idx, src):
        p, W = self.p, self.W
        p.clr(W["RW"] + 1); p.setc(W["RW"] + 1, ((self.Z["PRAM"] >> 8) & 255) + R_PRAM[field])
        p.copy(idx, W["RW"] + 2); p.copy(src, W["RW"] + 3); p.store(W["RW"])

    def setup(self):
        p, W, V, R, S, Z = self.p, self.W, self.V, self.R, self.S, self.Z
        p.setc(W["ADD"], R["ADD"] >> 16); p.setc(W["CAR"], R["CAR"] >> 16)
        p.setc(W["LT"], R["LT"] >> 16); p.setc(W["EQ"], R["EQ"] >> 16)
        p.setc(W["SUB"], Z["SSUB"] >> 16)             # saturating: max(0, a - b)
        p.setc(W["MAP2"], R["MAPT2"] >> 16); p.setc(W["MAPB"], Z["MAPB"] >> 16)
        self.tab("NOT", S["NOT8"])
        for nm in ("THXH", "THXL", "THYH", "THYL", "THSP"):
            self.tab(nm, S[nm])
        p.setc(W["TW"], Z["PTAB"] >> 16); p.setc(W["RW"], Z["PRAM"] >> 16)
        self.tab("DMG", Z["DMGK"])
        p.setc(W["VST"], Z["VST"] >> 16)
        p.setc(W["DSW"], Z["DMGS"] >> 16); p.setc(W["DSW"] + 1, (Z["DMGS"] >> 8) & 255)
        p.setc(W["DAW"], Z["DA"] >> 16); p.setc(W["DHW"], Z["DHL"] >> 16); p.setc(W["SSU"], Z["SSUB"] >> 16)
        snd.setup(p, W["EVW"])
        for k, nm in enumerate(("MXL", "MXH", "MYL", "MYH")):
            p.setc(W[nm], R["MV"] >> 16)
        for nm, v in (("K1", 1), ("K127", 127), ("C110", HIT_RADIUS), ("C4", 4), ("NSL", NSLOT)):
            p.setc(V[nm], v)
        p.clr(V["ONE"]); p.add(V["ONE"])

    def reset(self):
        p, V = self.p, self.V
        p.clr(self.A["PLQ"]); p.clr(self.A["PLR"]); p.clr(self.A["SPX"]); p.clr(self.A["SPY"])
        self.hdr.read(H_N1, V["SL"])
        p.copy(V["NSL"], V["CNT"]); p.copy(V["SL"], V["I"])
        with p.loop(V["CNT"]):
            p.sub(V["CNT"])
            p.clr(V["T"]); self.ram_store("ST", V["I"], V["T"])
            p.add(V["I"])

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

    def load_player(self):
        p, V, A = self.p, self.V, self.A
        for nm in ("PXL", "PXH", "PYL", "PYH"):
            p.clr(V[nm]); p.copy(A[nm], V[nm])

    # ------------------------------------------------------------------ the player takes a hit (as in hud_blocks.hurt); EKV is the kind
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

    # ------------------------------------------------------------------ positions
    def put_pos(self, idv):
        p, W, V = self.p, self.W, self.V
        for win, src in (("THXH", "XH"), ("THXL", "XL"), ("THYH", "YH"), ("THYL", "YL")):
            p.copy(idv, W[win] + 2); p.copy(V[src], W[win] + 3); p.store(W[win])

    def get_pos(self, idv):
        V, lk = self.V, self.lk
        for win, dst in (("THXH", "XH"), ("THXL", "XL"), ("THYH", "YH"), ("THYL", "YL")):
            lk(win, None, idv, V[dst])

    def save_motion(self, idv):
        V = self.V
        for fld, src in (("VXL", "VXL"), ("VXH", "VXH"), ("VYL", "VYL"), ("VYH", "VYH"), ("ST", "ST"), ("EKS", "EKV")):
            self.ram_store(fld, idv, V[src])

    def free_slot(self):
        """FS := the first idle slot (0 when all fly)"""
        p, V, lk, if_ = self.p, self.V, self.lk, self.if_
        p.clr(V["FS"]); p.copy(V["NSL"], V["CNT"]); p.copy(V["SL"], V["I"])
        with p.loop(V["CNT"]):
            p.sub(V["CNT"])
            self.ram_load("ST", V["I"], V["T"])
            lk("EQ", V["T"], V["Z0"], V["F1"]); lk("EQ", V["FS"], V["Z0"], V["F2"])

            def take():
                p.clr(V["FS"]); p.copy(V["I"], V["FS"])
            if_(V["F1"], lambda: if_(V["F2"], take))
            p.add(V["I"])

    # ------------------------------------------------------------------ launching
    def launch_monster(self):
        p, V, W, lk, if_ = self.p, self.V, self.W, self.lk, self.if_
        for win, dst in (("THXH", "XH"), ("THXL", "XL"), ("THYH", "YH"), ("THYL", "YL")):
            lk(win, None, V["LQ"], V[dst])                 # starts where the imp stands
        self.put_pos(V["FS"])
        self.load_player()
        self.diff(V["PXL"], V["PXH"], V["XL"], V["XH"], V["DXL"], V["DXH"], V["SXN"])
        self.diff(V["PYL"], V["PYH"], V["YL"], V["YH"], V["DYL"], V["DYH"], V["SYN"])
        for dh, dl, ix in (("DXH", "DXL", "IX"), ("DYH", "DYL", "IY")):       # distance in half cells
            lk("ADD", V[dh], V[dh], V[ix]); lk("LT", V["K127"], V[dl], V["T"]); lk("ADD", V[ix], V["T"], V[ix])
        lk("VST", V["IX"], V["IY"], V["VXL"]); lk("VST", V["IY"], V["IX"], V["VYL"])
        p.clr(V["VXH"]); p.clr(V["VYH"])
        p.copy(V["SXN"], V["T"]); if_(V["T"], lambda: self.negate(V["VXL"], V["VXH"]))
        p.copy(V["SYN"], V["T"]); if_(V["T"], lambda: self.negate(V["VYL"], V["VYH"]))
        lk("THSP", None, V["LQ"], V["T"]); self.table("KD", V["T"], V["T2"])      # the shooter's kind picks the fireball
        self.table("PEK", V["T2"], V["EKV"])
        p.clr(V["ST"]); self.table("PST", V["T2"], V["ST"])
        self.save_motion(V["FS"])
        snd.emit_const(p, W["EVW"], ID["FIRESHOT"])

    def launch_rocket(self):
        p, V, W, A, lk, if_ = self.p, self.V, self.W, self.A, self.lk, self.if_
        # the step of walking along the view angle (blocks of the table MV: x low, x high, y low, y high)
        for k, nm in enumerate(("MXL", "MXH", "MYL", "MYH")):
            p.copy(A["VAL"], W[nm] + 2); p.clr(W[nm] + 1); p.setc(W[nm] + 1, k * 4)
        p.clr(V["TA"]); p.copy(A["VAH"], V["TA"])
        with p.loop(V["TA"]):
            p.sub(V["TA"])
            for nm in ("MXL", "MXH", "MYL", "MYH"): p.add(W[nm] + 1)
        for nm, dst in (("MXL", "VXL"), ("MXH", "VXH"), ("MYL", "VYL"), ("MYH", "VYH")):
            p.load(W[nm]); p.clr(V[dst]); p.copy(W[nm] + 3, V[dst])
        for nm, src in (("XL", "PXL"), ("XH", "PXH"), ("YL", "PYL"), ("YH", "PYH")):
            p.clr(V[nm]); p.copy(A[src], V[nm])
        for _ in range(ROCKET_START):                                   # a few steps in front of the player
            self.add16(V["XL"], V["XH"], V["VXL"], V["VXH"]); self.add16(V["YL"], V["YH"], V["VYL"], V["VYH"])
        self.put_pos(V["FS"])
        p.clr(V["EKV"])
        p.clr(V["ST"]); p.setc(V["ST"], 100)
        self.save_motion(V["FS"])

    # ------------------------------------------------------------------ one slot
    def step(self):
        """the slot I"""
        p, V, W, A, lk, if_ = self.p, self.V, self.W, self.A, self.lk, self.if_
        self.ram_load("ST", V["I"], V["ST"])
        self.table("PNX", V["ST"], V["NS"])
        self.table("PFL", V["ST"], V["F1"])

        def fly():
            self.table("PRK", V["ST"], V["RK"])
            self.ram_load("EKS", V["I"], V["EKV"])
            for fld in ("VXL", "VXH", "VYL", "VYH"): self.ram_load(fld, V["I"], V[fld])
            self.get_pos(V["I"])
            p.copy(V["XL"], V["NXL"]); p.copy(V["XH"], V["NXH"]); self.add16(V["NXL"], V["NXH"], V["VXL"], V["VXH"])
            p.copy(V["YL"], V["NYL"]); p.copy(V["YH"], V["NYH"]); self.add16(V["NYL"], V["NYH"], V["VYL"], V["VYH"])
            lk("MAP2", V["NYH"], V["NXH"], V["T"])
            lk("MAPB", V["NYH"], V["NXH"], V["T2"])
            p.copy(V["RK"], V["F2"])
            if_(V["F2"], lambda: p.copy(V["T2"], V["T"]))                   # a rocket stops at what blocks walkers
            lk("EQ", V["T"], V["Z0"], V["F3"])                              # F3: the next place is free
            p.copy(V["F3"], V["F4"])
            lk("EQ", V["F3"], V["Z0"], V["WALL"])

            def explode():
                self.table("PXP", V["ST"], V["NS"])
                p.copy(V["RK"], V["F2"])

                def blast():                                                # a rocket: monsters near the cell (block L), the player
                    snd.emit_const(p, W["EVW"], ID["EXPLODE"])
                    p.clr(A["SPX"]); p.move(V["XH"], [A["SPX"]]); p.clr(A["SPY"]); p.move(V["YH"], [A["SPY"]])
                    self.get_pos(V["I"])                                    # (the moves above emptied XH and YH)
                    self.load_player()
                    lk("SUB", V["XH"], V["PXH"], V["DD"]); lk("SUB", V["PXH"], V["XH"], V["T"]); lk("ADD", V["DD"], V["T"], V["DSUM"])
                    lk("SUB", V["YH"], V["PYH"], V["DD"]); lk("SUB", V["PYH"], V["YH"], V["T"]); lk("ADD", V["DD"], V["T"], V["DD"])
                    lk("ADD", V["DSUM"], V["DD"], V["DSUM"])
                    self.table("SPLK", V["DSUM"], V["EKV"])
                    p.copy(V["EKV"], V["T"]); if_(V["T"], self.hurt)
                if_(V["F2"], blast)
                lk("EQ", V["RK"], V["Z0"], V["F2"])
                if_(V["F2"], lambda: snd.emit_const(p, W["EVW"], ID["FIREXPLODE"]))

            def move():
                for src, dst in (("NXL", "XL"), ("NXH", "XH"), ("NYL", "YL"), ("NYH", "YH")):
                    p.copy(V[src], V[dst])
                self.put_pos(V["I"])
                lk("EQ", V["RK"], V["Z0"], V["F2"])                         # fireballs hit the player
                p.clr(V["HIT"])

                def check():
                    self.load_player()
                    self.diff(V["PXL"], V["PXH"], V["XL"], V["XH"], V["DXL"], V["DXH"], V["SXN"])
                    self.diff(V["PYL"], V["PYH"], V["YL"], V["YH"], V["DYL"], V["DYH"], V["SYN"])
                    lk("EQ", V["DXH"], V["Z0"], V["F3"]); lk("LT", V["DXL"], V["C110"], V["T"]); lk("ADD", V["F3"], V["T"], V["HIT"])
                    lk("EQ", V["DYH"], V["Z0"], V["F3"]); lk("LT", V["DYL"], V["C110"], V["T"]); lk("ADD", V["F3"], V["T"], V["F3"])
                    lk("ADD", V["HIT"], V["F3"], V["HIT"]); lk("EQ", V["HIT"], V["C4"], V["HIT"])
                if_(V["F2"], check)

                def hit():
                    self.hurt()
                    explode()
                if_(V["HIT"], hit)
            if_(V["WALL"], explode)
            if_(V["F4"], move)
        if_(V["F1"], fly)
        p.copy(V["NS"], V["ST"])
        self.ram_store("ST", V["I"], V["ST"])
        self.table("PSP", V["ST"], V["T"])
        p.copy(V["I"], W["THSP"] + 2); p.copy(V["T"], W["THSP"] + 3); p.store(W["THSP"])

    # ------------------------------------------------------------------ per tick
    def update(self):
        p, V, W, A, lk, if_ = self.p, self.V, self.W, self.A, self.lk, self.if_
        p.note("Projectiles: launch, fly, explode")
        p.clr(V["LQ"]); p.copy(A["PLQ"], V["LQ"]); p.clr(A["PLQ"])
        p.clr(V["LR"]); p.copy(A["PLR"], V["LR"]); p.clr(A["PLR"])
        p.clr(V["DIFF"]); p.copy(self.diff_cell, V["DIFF"])
        self.hdr.read(H_N1, V["SL"])
        for req, launch in (("LQ", self.launch_monster), ("LR", self.launch_rocket)):
            self.free_slot()
            p.copy(V["FS"], V["F1"]); p.copy(V[req], V["F2"])
            if_(V["F1"], lambda: if_(V["F2"], launch))
        p.copy(V["NSL"], V["CNT"]); p.copy(V["SL"], V["I"])
        with p.loop(V["CNT"]):
            p.sub(V["CNT"])
            self.step()
            p.add(V["I"])
