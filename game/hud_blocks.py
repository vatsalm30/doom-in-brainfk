"""Brainfuck for the player's weapons and the status bar numbers (block W), the shot and the waking of enemies (block L),
the enemies: walking, attacking, animation, and the restart after death (block M). Used by gen_game.py.

A copy ('=') reaches only 256 cells back, so each block has its windows first and its variables after them, and the blocks
only talk through the tape tables or through 'move' (which has no such limit)."""
from spr_blocks import DEPTH, LISTH, LISTC, LISTS, LISTI
import snd_blocks as snd
from sounds import ID
from level_blocks import H_N, H_N1, H_PXH, H_PXL, H_PYH, H_PYL, H_VAH, H_VAL


class Hud:
    def __init__(self, p, cells, G, A, SP):
        """A: main variables (MOVE, MOVE2, LVP, HEALTH, ARMOR, AMMO, SHELLS, HAVES, HAVEC, WPN), SP: Sprites (its list length)"""
        self.p, self.G, self.A, self.SP = p, G, A, SP
        self.hdr = None                             # the level header (level_blocks.py), set by gen_game
        self.on_restart = None                      # called while restarting (the doors close, the keys go)
        self.R, self.S, self.H, self.Z = G["ray"], G["spr"], G["hud"], G["act"]

        def block(wn, vn):
            W = {n: cells(4) for n in wn}
            V = {n: cells() for n in vn}
            return W, V
        # ---- block W: weapons, status bar numbers
        self.WW, self.WV = block(
            ["NXTW", "FRMW", "R0W", "NRW", "NB", "BLW", "BTW", "WCNW", "BSW", "RTW", "DMW", "AUW", "WGHW", "NPCW",
             "LTW", "CMW", "ADD", "COLLO", "COLMIDT", "TRW", "WGW", "STW", "DH", "DT", "DO", "GLW", "STD",
             "GLHW", "GLRW", "GLFW", "FB", "LT", "EQ", "EVW", "AKW", "WSW"],
            ["FIRE", "HELD", "WREQ", "FC", "BPH", "MVG", "FM", "R0", "NR", "BLOV", "BTOV", "BASE", "LEFT", "RTBV", "ST", "SR",
             "NPXW", "CNTW", "CNTP", "CI", "SC", "DL", "T", "T2", "T3", "G0", "G1", "G2", "FIREGO", "DMGV", "DEADF", "DEADG", "FBV",
             "IDLE", "OKF", "CUR", "RST", "Z0", "K1", "K2", "K3", "F", "FI", "K4", "K5", "NW", "AK", "DISP", "SIDX"])
        # ---- block L: the shot, waking enemies
        self.LW, self.LV = block(
            ["LT", "EQ", "MULH", "SUB", "SHR1", "STWT", "INS", "SCC", "DEP", "LHW", "LCW", "LSW", "LIW", "KD", "FR", "XSW",
             "HPW", "THS", "AWW", "SSU", "TXHW", "TYHW", "MAP", "EVW", "SPW", "PNW", "DTW", "ADD", "MNW", "SPD", "TXLW", "TYLW"],
            ["EE", "E", "HPS", "CB", "S", "I", "EK", "X", "TW", "WC", "HALF", "CL", "DD", "D40", "BESTH", "BESTI", "SEES", "COLV",
             "DV", "NHP", "F", "F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8", "F9", "K104", "K24", "K40", "K80", "K32", "Z0",
             "FIREGO", "DMGV", "AWF", "NS_", "TXH", "TYH", "SID", "SID2", "AWO", "MINHV", "SPXV", "SPYV", "DX_", "DY_", "DSUM", "SPLV",
             "SF1", "SF2", "PX2", "PY2", "TX2", "TY2", "K127"])
        # ---- block M: enemy walking and attacks, restart
        self.MW, self.MV = block(
            ["ADD", "CAR", "NOTW", "LT", "EQ", "SUB", "MAP", "MAP2", "KD", "STO", "STP", "NST", "THS", "ENL", "XSW", "AWW", "NX", "FR",
             "TXHW", "TXLW", "TYHW", "TYLW", "ATW", "RDW", "ASW", "LPW", "DAW", "DHW", "SSU", "DMG", "RLW", "RSW", "DSW", "NEVW", "HFW", "EVW", "ATSW", "PRW"],
            ["I", "J", "JC", "X", "AWF", "S", "EK", "NXV", "ALIVE", "IDLE", "STOPV", "STV", "NSTV", "TXH", "TXL", "TYH", "TYL",
             "DXH", "DXL", "DYH", "DYL", "NH_", "NL_", "QH_", "QL_", "SXN", "SYN", "XBIG", "MOVED", "FFA", "ELA", "FFB", "ELB",
             "AA", "BB", "CC", "TV", "ONE_", "FAR", "Z0", "K2", "K32", "K63", "K80", "K127", "K255", "K208", "K48",
             "INR", "RDYV", "TRIG", "X63", "LOSOK", "XQ", "YQ", "LX", "LY", "T", "T2", "RI", "RC", "DAMG", "ATKV", "AS", "LN",
             "DIFF", "NEV", "HF", "KN1", "HCNT", "BLANKV", "K130", "SID", "OLDH", "PA", "PB", "PC", "SHOOTS", "NEARV", "LAUNCHV"])

    def tab(self, win, base, mid=True):
        self.p.setc(win, base >> 16)
        if mid: self.p.setc(win + 1, (base >> 8) & 255)

    def lkw(self, Wd):
        p = self.p

        def lk(win, mid=None, lo=None, dst=None):
            if mid is not None: p.copy(mid, Wd[win] + 1)
            if lo is not None: p.copy(lo, Wd[win] + 2)
            p.load(Wd[win])
            if dst is not None: p.copy(Wd[win] + 3, dst)
        return lk

    def if_(self, flag, body):
        with self.p.loop(flag):
            body(); self.p.clr(flag)

    def setup(self):
        p, A, Z, S, R, H, G = self.p, self.A, self.Z, self.S, self.R, self.H, self.G
        W, V = self.WW, self.WV
        # weapon tables: page w of each per-weapon table is at base + 256 * w, the mid byte is set per use
        for nm, key in (("NXTW", "NXTT"), ("FRMW", "FRMT"), ("R0W", "R0T"), ("NRW", "NRT")):
            p.setc(W[nm], Z[key] >> 16)
        for nm, key in (("BLW", "BLO"), ("BTW", "BTO"), ("BSW", "BASEL"), ("RTW", "RTBT"), ("DMW", "DMGW"), ("AUW", "AUTOT"),
                        ("WGHW", "WGHT"), ("WCNW", "WCNT")):
            self.tab(W[nm], Z[key])
        self.tab(W["NPCW"], Z["NPC"], mid=False)
        p.setc(W["NB"], H["NB"] >> 16)
        p.setc(W["LTW"], R["LTAB"] >> 16); p.setc(W["LTW"] + 1, 255)
        p.setc(W["CMW"], G["colormap_addr"] >> 16)
        p.setc(W["ADD"], R["ADD"] >> 16)
        self.tab(W["COLLO"], G["collo"]); self.tab(W["COLMIDT"], G["colmidt"])
        self.tab(W["TRW"], S["TR"])
        p.setc(W["STW"], G["picbuf_addr"] >> 16)
        for nm in ("DH", "DT", "DO"): self.tab(W[nm], H[nm])
        p.setc(W["GLW"], H["GL"] >> 16); p.setc(W["GLHW"], Z["GLH"] >> 16); p.setc(W["GLRW"], Z["GLR"] >> 16)
        p.setc(W["GLFW"], Z["GLF"] >> 16)
        p.setc(W["STD"], G["picbuf_addr"] >> 16)
        self.tab(W["FB"], Z["FACEB"])
        p.setc(W["LT"], R["LT"] >> 16); p.setc(W["EQ"], R["EQ"] >> 16)
        snd.setup(p, W["EVW"])
        for nm, v in (("K1", 1), ("K2", 2), ("K3", 3), ("K4", 4), ("K5", 5)): p.setc(V[nm], v)
        self.tab(W["AKW"], Z["AMK"]); self.tab(W["WSW"], Z["WSN"])
        p.setc(A["AMMO"], Z["ammo0"]); p.setc(A["HEALTH"], Z["health0"]); p.setc(A["ARMOR"], Z["armor0"])
        # ---- block L
        W, V = self.LW, self.LV
        p.setc(W["LT"], R["LT"] >> 16); p.setc(W["EQ"], R["EQ"] >> 16); p.setc(W["MULH"], R["MULHI"] >> 16)
        p.setc(W["SUB"], S["SUB"] >> 16)
        for nm, base in (("SHR1", S["SHR1"]), ("STWT", S["STW"]), ("INS", S["INS"]), ("SCC", S["SCC"]), ("DEP", DEPTH),
                         ("LHW", LISTH), ("LCW", LISTC), ("LSW", LISTS), ("LIW", LISTI), ("KD", Z["KD"]),
                         ("XSW", Z["XSB"]), ("HPW", Z["HPB"]), ("THS", S["THSP"]), ("AWW", Z["AWB"]),
                         ("TXHW", S["THXH"]), ("TYHW", S["THYH"])):
            self.tab(W[nm], base)
        p.setc(W["FR"], Z["FR"] >> 16); p.setc(W["SSU"], Z["SSUB"] >> 16); p.setc(W["MAP"], Z["MAPB"] >> 16)
        snd.setup(p, W["EVW"])
        for nm, key in (("SPW", "SNDSIGHT"), ("PNW", "SNDPAIN"), ("DTW", "SNDDEATH"), ("MNW", "MINH"), ("SPD", "SPLD")): self.tab(W[nm], Z[key])
        p.setc(W["ADD"], R["ADD"] >> 16); p.setc(V["K127"], 127)
        self.tab(W["TXLW"], S["THXL"]); self.tab(W["TYLW"], S["THYL"])
        for nm, v in (("K104", 104), ("K24", 24), ("K40", 40), ("K80", 80), ("K32", 32)): p.setc(V[nm], v)
        # ---- block M
        W, V = self.MW, self.MV
        p.setc(W["ADD"], R["ADD"] >> 16); p.setc(W["CAR"], R["CAR"] >> 16); p.setc(W["LT"], R["LT"] >> 16)
        p.setc(W["EQ"], R["EQ"] >> 16); p.setc(W["SUB"], S["SUB"] >> 16)
        p.setc(W["MAP"], Z["MAPB"] >> 16); p.setc(W["MAP2"], R["MAPT2"] >> 16)
        for nm, base in (("NOTW", S["NOT8"]), ("KD", Z["KD"]), ("STO", Z["STOPK"]), ("STP", Z["STEPK"]), ("NST", Z["NSTEPK"]),
                         ("THS", S["THSP"]), ("ENL", Z["ENL"]), ("XSW", Z["XSB"]), ("AWW", Z["AWB"]), ("NX", Z["NX"]),
                         ("TXHW", S["THXH"]), ("TXLW", S["THXL"]), ("TYHW", S["THYH"]), ("TYLW", S["THYL"]),
                         ("ATW", Z["ATKR"]), ("RDW", Z["RDYK"]), ("ASW", Z["ASTK"]), ("DMG", Z["DMGK"])):
            self.tab(W[nm], base)
        p.setc(W["FR"], Z["FR"] >> 16); p.setc(W["LPW"], Z["LERP"] >> 16)
        p.setc(W["SSU"], Z["SSUB"] >> 16); p.setc(W["DAW"], Z["DA"] >> 16); p.setc(W["DHW"], Z["DHL"] >> 16)
        for nm, v in (("K2", 2), ("K32", 32), ("K63", 63), ("K80", 80), ("K127", 127), ("K255", 255), ("K208", 208), ("K48", 48),
                      ("BLANKV", Z["BLANK"]), ("K130", 130)):
            p.setc(V[nm], v)
        self.tab(W["NEVW"], Z["NEVT"]); self.tab(W["HFW"], Z["HFT"])
        snd.setup(p, W["EVW"]); self.tab(W["ATSW"], Z["SNDATTACK"]); self.tab(W["PRW"], Z["PRJK"])
        p.setc(W["DSW"], Z["DMGS"] >> 16); p.setc(W["DSW"] + 1, (Z["DMGS"] >> 8) & 255)
        self.hdr.read(H_N1, V["KN1"])
        p.note("Difficulty: written by the runtime into cell 12299")
        p.clr(V["DIFF"]); p.move(12299, [V["DIFF"]])
        self.difficulty()

    def difficulty(self):
        """show only as many extra enemies as the difficulty allows (NEV enemies in the list, the later things hidden)"""
        p, V, W, Z = self.p, self.MV, self.MW, self.Z
        lk, if_ = self.lkw(W), self.if_
        p.note("Difficulty: how many enemies")
        lk("NEVW", None, V["DIFF"], V["NEV"]); lk("HFW", None, V["DIFF"], V["HF"])
        lk("SUB", V["KN1"], V["HF"], V["HCNT"])
        p.copy(V["HF"], V["I"])
        with p.loop(V["HCNT"]):
            p.sub(V["HCNT"])
            p.copy(V["I"], W["THS"] + 2); p.copy(V["BLANKV"], W["THS"] + 3); p.store(W["THS"])
            lk("TXHW", None, V["I"], V["TXH"]); lk("TYHW", None, V["I"], V["TYH"])
            p.copy(V["TYH"], W["MAP"] + 1); p.copy(V["TXH"], W["MAP"] + 2); p.clr(W["MAP"] + 3); p.store(W["MAP"])
            p.copy(V["I"], W["XSW"] + 2); p.copy(V["K130"], W["XSW"] + 3); p.store(W["XSW"])
            p.add(V["I"])

    # ------------------------------------------------------------------ input: keys, weapon, fire
    def input(self):
        p, V, W, A, Z = self.p, self.WV, self.WW, self.A, self.Z
        lk, if_ = self.lkw(W), self.if_
        p.note("Weapon: dead?, moving, keys, weapon choice, fire animation, bobbing")
        lk("EQ", A["HEALTH"], V["Z0"], V["DEADF"]); p.copy(V["DEADF"], V["DEADG"])
        if_(V["DEADF"], lambda: (p.clr(A["MOVE"]), p.clr(A["MOVE2"])))
        p.clr(V["MVG"])
        for flag in ("MOVE", "MOVE2"):
            p.copy(A[flag], V["T"]); if_(V["T"], lambda: (p.clr(V["MVG"]), p.add(V["MVG"])))
        for cell, nm in ((12296, "FIRE"), (12297, "HELD"), (12298, "WREQ")):
            p.clr(V[nm]); p.move(cell, [V[nm]])
        p.copy(V["FIRE"], V["RST"]); lk("EQ", V["DEADG"], V["Z0"], V["T"]); if_(V["T"], lambda: p.clr(V["RST"]))

        def dead_keys():
            for nm in ("FIRE", "HELD", "WREQ"): p.clr(V[nm])
        if_(V["DEADG"], dead_keys)
        if_(V["RST"], self.restart)

        lk("EQ", V["FC"], V["Z0"], V["IDLE"])
        p.copy(V["IDLE"], V["T3"])

        def choose():                                   # keys: 1 fist / chainsaw, 2 pistol, 3 shotgun, 4 chaingun, 5 rocket launcher
            p.clr(V["NW"]); p.copy(A["WPN"], V["NW"])
            lk("EQ", V["WREQ"], V["K1"], V["F"])
            p.copy(A["HAVEZ"], V["T2"]); lk("EQ", A["WPN"], V["K5"], V["T"])           # the fist is out and there is a chainsaw
            def key1():
                p.clr(V["NW"]); p.setc(V["NW"], 5)
                if_(V["T"], lambda: if_(V["T2"], lambda: (p.clr(V["NW"]), p.setc(V["NW"], 4))))
            if_(V["F"], key1)
            lk("EQ", V["WREQ"], V["K2"], V["F"])
            if_(V["F"], lambda: p.clr(V["NW"]))
            for k, have, wpn in ((3, "HAVES", 1), (4, "HAVEC", 2), (5, "HAVER", 3)):
                lk("EQ", V["WREQ"], V["K%d" % k], V["F"]); p.copy(A[have], V["T2"])
                if_(V["F"], lambda w=wpn: if_(V["T2"], lambda: (p.clr(V["NW"]), p.setc(V["NW"], w))))
            p.clr(A["WPN"]); p.move(V["NW"], [A["WPN"]])
        if_(V["T3"], choose)
        self.cur_ammo()
        # auto fire while held
        lk("AUW", None, A["WPN"], V["T"]); p.copy(V["HELD"], V["T2"])
        if_(V["T"], lambda: if_(V["T2"], lambda: (p.clr(V["FIRE"]), p.add(V["FIRE"]))))
        p.clr(V["FIREGO"]); p.clr(V["DMGV"])
        p.copy(A["WPN"], W["NXTW"] + 1); p.setc(W["NXTW"] + 1, (Z["NXTT"] >> 8) & 255)
        lk("NXTW", None, V["FC"], V["FC"])
        lk("EQ", V["FC"], V["Z0"], V["IDLE"]); lk("LT", V["Z0"], V["CUR"], V["OKF"])
        p.copy(V["IDLE"], V["T2"]); p.copy(V["FIRE"], V["T"])

        def start():
            def go():
                p.clr(V["FC"]); p.add(V["FC"]); p.add(V["FIREGO"])
                lk("EQ", V["AK"], V["Z0"], V["F"]); if_(V["F"], lambda: p.sub(A["AMMO"]))
                lk("EQ", V["AK"], V["K1"], V["F"]); if_(V["F"], lambda: p.sub(A["SHELLS"]))
                lk("EQ", V["AK"], V["K2"], V["F"]); if_(V["F"], lambda: p.sub(A["ROCKS"]))
                lk("WSW", None, A["WPN"], V["SIDX"]); snd.emit_var(p, W["EVW"], V["SIDX"])
                lk("EQ", A["WPN"], V["K3"], V["F"]); if_(V["F"], lambda: (p.clr(A["PLR"]), p.add(A["PLR"])))   # a rocket is launched
                p.copy(A["WPN"], W["DMW"] + 2); p.load(W["DMW"]); p.copy(W["DMW"] + 3, V["DMGV"])
            if_(V["OKF"], go)
        if_(V["T2"], lambda: if_(V["T"], start))
        p.copy(V["MVG"], W["NB"] + 1); p.setc(W["NB"] + 1, (self.H["NB"] >> 8) & 255)   # idle table +0, moving table +256
        lk("NB", None, V["BPH"], V["BPH"])
        # the shot is for block L
        p.clr(self.LV["FIREGO"]); p.clr(self.LV["DMGV"])
        p.move(V["FIREGO"], [self.LV["FIREGO"]]); p.move(V["DMGV"], [self.LV["DMGV"]])

    def cur_ammo(self):
        """CUR: the ammo of the weapon in hand (1 for the weapons that need none); DISP: what the status bar shows"""
        p, V, A = self.p, self.WV, self.A
        lk, if_ = self.lkw(self.WW), self.if_
        lk("AKW", None, A["WPN"], V["AK"])
        p.clr(V["CUR"]); p.copy(A["AMMO"], V["CUR"])
        for k, var in ((1, "SHELLS"), (2, "ROCKS")):
            lk("EQ", V["AK"], V["K%d" % k], V["F"])
            if_(V["F"], lambda var=var: (p.clr(V["CUR"]), p.copy(A[var], V["CUR"])))
        p.clr(V["DISP"]); p.copy(V["CUR"], V["DISP"])
        lk("EQ", V["AK"], V["K3"], V["F"])
        if_(V["F"], lambda: (p.clr(V["CUR"]), p.add(V["CUR"]), p.clr(V["DISP"])))

    # ------------------------------------------------------------------ things on screen: the shot, waking
    def logic(self):
        p, V, W, A, Z = self.p, self.LV, self.LW, self.A, self.Z
        lk, if_ = self.lkw(W), self.if_
        p.note("Things on screen: the shot, waking up")
        lk("DEP", None, V["K40"], V["D40"])
        p.clr(V["BESTH"]); p.clr(V["BESTI"]); p.clr(V["E"]); p.add(V["E"])
        p.copy(self.SP.BV["LN"], V["EE"])

        def candidate():                                    # does the shot hit this thing?
            lk("STWT", None, V["S"], V["TW"]); lk("MULH", V["HPS"], V["TW"], V["WC"]); lk("SHR1", None, V["WC"], V["HALF"])
            lk("LT", V["CB"], V["HALF"], V["F4"]); lk("EQ", V["F4"], V["Z0"], V["F4"])

            def s2():
                lk("SUB", V["CB"], V["HALF"], V["CL"]); lk("LT", V["K104"], V["CL"], V["F5"]); lk("EQ", V["F5"], V["Z0"], V["F5"])

                def s3():
                    lk("SUB", V["K104"], V["CL"], V["DD"]); lk("LT", V["DD"], V["WC"], V["F6"])

                    def s4():
                        lk("LT", V["D40"], V["HPS"], V["F7"])

                        def s5():
                            lk("LT", V["BESTH"], V["HPS"], V["F8"])
                            if_(V["F8"], lambda: (p.copy(V["HPS"], V["BESTH"]), p.copy(V["I"], V["BESTI"])))
                        if_(V["F7"], lambda: (in_reach(V["F8"]), if_(V["F8"], s5)))   # melee: close enough
                    if_(V["F6"], s4)
                if_(V["F5"], s3)
            if_(V["F4"], s2)

        def sees():                                         # on screen with no wall in front of it, not too far
            p.clr(V["SEES"])
            lk("INS", None, V["CB"], V["F9"])

            def a():
                lk("SCC", None, V["CB"], V["COLV"]); lk("DEP", None, V["COLV"], V["DV"]); lk("LT", V["DV"], V["HPS"], V["F9"])

                def b():
                    lk("LT", V["K24"], V["HPS"], V["F9"])
                    if_(V["F9"], lambda: p.add(V["SEES"]))
                if_(V["F9"], b)
            if_(V["F9"], a)

        def enemy():
            lk("XSW", None, V["I"], V["X"]); lk("LT", V["X"], V["K80"], V["F1"])     # F1: still alive
            p.copy(V["F1"], V["F2"]); p.copy(V["FIREGO"], V["F3"])
            if_(V["F3"], lambda: if_(V["F2"], candidate))
            sees()
            lk("AWW", None, V["I"], V["AWF"]); p.copy(V["AWF"], V["AWO"])
            p.copy(V["SEES"], V["F3"]); if_(V["F3"], lambda: (p.clr(V["AWF"]), p.add(V["AWF"])))    # seeing you wakes it
            p.copy(V["FIREGO"], V["F3"]); if_(V["F3"], lambda: (p.clr(V["AWF"]), p.add(V["AWF"])))  # so does a shot
            p.copy(V["I"], W["AWW"] + 2); p.copy(V["AWF"], W["AWW"] + 3); p.store(W["AWW"])
            lk("EQ", V["AWO"], V["Z0"], V["F5"]); p.copy(V["AWF"], V["F6"])      # it was asleep and is awake now: it shouts

            def shout():
                lk("SPW", None, V["EK"], V["SID"]); snd.emit_var(p, W["EVW"], V["SID"])
            if_(V["F5"], lambda: if_(V["F6"], shout))

        def hit_thing(idv, dmgv):                           # hurt thing idv by dmgv: pain, death, sounds
            p.copy(idv, W["HPW"] + 2); p.load(W["HPW"])
            p.copy(W["HPW"] + 3, W["SSU"] + 1); p.copy(dmgv, W["SSU"] + 2); p.load(W["SSU"])
            p.copy(W["SSU"] + 3, V["NHP"]); p.copy(V["NHP"], W["HPW"] + 3); p.store(W["HPW"])
            p.copy(idv, W["AWW"] + 2); p.clr(W["AWW"] + 3); p.setc(W["AWW"] + 3, 1); p.store(W["AWW"])
            p.clr(V["NS_"]); p.setc(V["NS_"], 32)                                       # pain
            lk("EQ", V["NHP"], V["Z0"], V["F1"])
            p.copy(V["F1"], V["F2"])
            if_(V["F1"], lambda: (p.clr(V["NS_"]), p.setc(V["NS_"], 80)))               # dead
            p.copy(idv, W["XSW"] + 2); p.copy(V["NS_"], W["XSW"] + 3); p.store(W["XSW"])
            p.copy(idv, W["THS"] + 2); p.load(W["THS"]); p.copy(W["THS"] + 3, V["S"]); lk("KD", None, V["S"], V["EK"])
            p.copy(V["EK"], W["FR"] + 1); p.copy(V["NS_"], W["FR"] + 2); p.load(W["FR"])
            p.copy(idv, W["THS"] + 2); p.copy(W["FR"] + 3, W["THS"] + 3); p.store(W["THS"])

            def free_cell():                                # a dead enemy no longer blocks
                p.copy(idv, W["TXHW"] + 2); p.load(W["TXHW"]); p.copy(W["TXHW"] + 3, V["TXH"])
                p.copy(idv, W["TYHW"] + 2); p.load(W["TYHW"]); p.copy(W["TYHW"] + 3, V["TYH"])
                p.copy(V["TYH"], W["MAP"] + 1); p.copy(V["TXH"], W["MAP"] + 2); p.clr(W["MAP"] + 3); p.store(W["MAP"])
            lk("PNW", None, V["EK"], V["SID"]); lk("DTW", None, V["EK"], V["SID2"])
            p.copy(V["F2"], V["F3"]); if_(V["F3"], lambda: (snd.emit_var(p, W["EVW"], V["SID2"]), p.add(A["KILLS"])))
            lk("EQ", V["F2"], V["Z0"], V["F4"]); if_(V["F4"], lambda: snd.emit_var(p, W["EVW"], V["SID"]))
            if_(V["F2"], free_cell)

        p.clr(V["SPXV"]); p.copy(A["SPX"], V["SPXV"]); p.clr(V["SPYV"]); p.copy(A["SPY"], V["SPYV"])   # a rocket exploded here
        p.clr(V["MINHV"]); lk("MNW", None, A["WPN"], V["MINHV"])
        for pv, src_h, src_l in (("PX2", "PXH", "PXL"), ("PY2", "PYH", "PYL")):                    # the player in half cells
            lk("ADD", A[src_h], A[src_h], V[pv]); lk("LT", V["K127"], A[src_l], V["F1"]); lk("ADD", V[pv], V["F1"], V[pv])

        def in_reach(flag):                                 # flag := the thing is within the reach of the weapon in hand
            for hw, lw, t2, pv, dd in (("TXHW", "TXLW", "TX2", "PX2", "DX_"), ("TYHW", "TYLW", "TY2", "PY2", "DY_")):
                lk(hw, None, V["I"], V["TXH"]); lk(lw, None, V["I"], V["F1"])
                lk("ADD", V["TXH"], V["TXH"], V[t2]); lk("LT", V["K127"], V["F1"], V["F1"]); lk("ADD", V[t2], V["F1"], V[t2])
                lk("SSU", V[t2], V[pv], V[dd]); lk("SSU", V[pv], V[t2], V["F1"]); lk("ADD", V[dd], V["F1"], V[dd])
            lk("ADD", V["DX_"], V["DY_"], V["DSUM"])
            lk("LT", V["MINHV"], V["DSUM"], flag); lk("EQ", flag, V["Z0"], flag)

        def splash():                                       # a rocket's blast hurts what is near the explosion
            lk("XSW", None, V["I"], V["X"]); lk("LT", V["X"], V["K80"], V["SF1"])
            lk("TXHW", None, V["I"], V["TXH"]); lk("TYHW", None, V["I"], V["TYH"])
            lk("SSU", V["TXH"], V["SPXV"], V["DX_"]); lk("SSU", V["SPXV"], V["TXH"], V["SF2"]); lk("ADD", V["DX_"], V["SF2"], V["DX_"])
            lk("SSU", V["TYH"], V["SPYV"], V["DY_"]); lk("SSU", V["SPYV"], V["TYH"], V["SF2"]); lk("ADD", V["DY_"], V["SF2"], V["DY_"])
            lk("ADD", V["DX_"], V["DY_"], V["DSUM"]); lk("SPD", None, V["DSUM"], V["SPLV"])
            lk("EQ", V["SPLV"], V["Z0"], V["SF2"]); lk("EQ", V["SF2"], V["Z0"], V["SF2"])
            if_(V["SF1"], lambda: if_(V["SF2"], lambda: hit_thing(V["I"], V["SPLV"])))

        with p.loop(V["EE"]):
            p.sub(V["EE"])
            lk("LHW", None, V["E"], V["HPS"]); lk("LCW", None, V["E"], V["CB"])
            lk("LSW", None, V["E"], V["S"]); lk("LIW", None, V["E"], V["I"])
            lk("KD", None, V["S"], V["EK"])
            p.copy(V["EK"], V["F"]); if_(V["F"], enemy)
            p.copy(V["EK"], V["F"]); if_(V["F"], splash)
            p.add(V["E"])

        p.clr(A["SPX"]); p.clr(A["SPY"])
        p.copy(V["BESTI"], V["F"])
        lk("EQ", V["DMGV"], V["Z0"], V["F2"])
        if_(V["F2"], lambda: p.clr(V["F"]))                 # no damage (the rocket launcher): nothing was hit
        if_(V["F"], lambda: hit_thing(V["BESTI"], V["DMGV"]))

    # ------------------------------------------------------------------ restart after death
    def restart(self, keep_stats=False):
        """start the level over: player at the start, things as they were, doors closed. After a death everything
        is reset; on the way to the next level (keep_stats) health, armor, ammo and weapons stay."""
        p, V, W, A, Z, S = self.p, self.MV, self.MW, self.A, self.Z, self.S
        lk, if_ = self.lkw(W), self.if_
        p.note("Restart: player, things")
        self.hdr.read(H_N1, V["KN1"])

        def marks(value):
            p.clr(V["J"]); p.add(V["J"]); p.copy(V["NEV"], V["JC"])
            with p.loop(V["JC"]):
                p.sub(V["JC"])
                lk("ENL", None, V["J"], V["I"])
                lk("TXHW", None, V["I"], V["TXH"]); lk("TYHW", None, V["I"], V["TYH"])
                p.copy(V["TYH"], W["MAP"] + 1); p.copy(V["TXH"], W["MAP"] + 2); p.clr(W["MAP"] + 3)
                if value: p.setc(W["MAP"] + 3, value)
                p.store(W["MAP"])
                p.add(V["J"])
        marks(0)
        for nm in ("KILLS", "ITEMS", "TICKS", "SECS", "MINS"): p.clr(A[nm])
        if self.on_restart: self.on_restart()
        if not keep_stats:
            for nm, v in (("HEALTH", Z["health0"]), ("ARMOR", Z["armor0"]), ("AMMO", Z["ammo0"]), ("SHELLS", 0), ("HAVES", 0),
                          ("HAVEC", 0), ("ROCKS", 0), ("HAVER", 0), ("HAVEZ", 0), ("WPN", 0)):
                p.clr(A[nm]); p.setc(A[nm], v)
        for nm, idx in (("PXH", H_PXH), ("PXL", H_PXL), ("PYH", H_PYH), ("PYL", H_PYL), ("VAH", H_VAH), ("VAL", H_VAL)):
            self.hdr.read(idx, A[nm])
        p.clr(A["SI"]); p.setc(A["SI"], 36)
        p.clr(self.WV["FC"])
        pairs = [(S["THXH"], Z["BKTHXH"]), (S["THXL"], Z["BKTHXL"]), (S["THYH"], Z["BKTHYH"]), (S["THYL"], Z["BKTHYL"]),
                 (S["THSP"], Z["BKTHSP"]), (Z["XSB"], Z["BKXS"]), (Z["HPB"], Z["BKHP"])]
        p.clr(V["RI"]); p.add(V["RI"]); self.hdr.read(H_N, V["RC"])
        with p.loop(V["RC"]):
            p.sub(V["RC"])
            for live, bk in pairs:
                for win, a in ((W["RLW"], bk), (W["RSW"], live)):
                    p.clr(win); p.clr(win + 1); p.setc(win, a >> 16); p.setc(win + 1, (a >> 8) & 255)
                p.copy(V["RI"], W["RLW"] + 2); p.load(W["RLW"])
                p.copy(W["RLW"] + 3, W["RSW"] + 3); p.copy(V["RI"], W["RSW"] + 2); p.store(W["RSW"])
            p.clr(W["RSW"]); p.clr(W["RSW"] + 1); p.setc(W["RSW"], Z["AWB"] >> 16); p.setc(W["RSW"] + 1, (Z["AWB"] >> 8) & 255)
            p.clr(W["RSW"] + 3); p.copy(V["RI"], W["RSW"] + 2); p.store(W["RSW"])
            p.add(V["RI"])
        self.difficulty()
        marks(255)

    # ------------------------------------------------------------------ the enemies
    def move(self):
        p, V, W, A, Z = self.p, self.MV, self.MW, self.A, self.Z
        lk, if_ = self.lkw(W), self.if_

        def ifelse(flag, a, b, lvl):
            ff, el = (V["FFA"], V["ELA"]) if lvl == 0 else (V["FFB"], V["ELB"])
            p.copy(flag, ff); p.clr(el); p.add(el)
            with p.loop(ff):
                p.sub(ff); p.clr(el); a()
            if_(el, b)

        def add16(dl, dh, sl, sh):
            lk("ADD", dl, sl); lk("CAR", dl, sl)
            p.copy(W["ADD"] + 3, dl)
            lk("ADD", dh, sh); p.copy(W["ADD"] + 3, dh)
            p.move(W["CAR"] + 3, [dh])

        def negate(l, h_):
            lk("NOTW", None, l, l); lk("NOTW", None, h_, h_)
            p.clr(V["ONE_"]); p.add(V["ONE_"])
            add16(l, h_, V["ONE_"], V["Z0"])

        def diff(pl, ph, tl, th, rl, rh, sg):           # r = |p - t|, sg = 1 if p < t
            p.copy(pl, rl); p.copy(ph, rh); p.copy(tl, V["NL_"]); p.copy(th, V["NH_"]); negate(V["NL_"], V["NH_"])
            add16(rl, rh, V["NL_"], V["NH_"])
            lk("LT", V["K127"], rh, sg)
            p.copy(sg, V["TV"]); if_(V["TV"], lambda: negate(rl, rh))

        def setmark(mid, lo, value):
            p.copy(mid, W["MAP"] + 1); p.copy(lo, W["MAP"] + 2); p.clr(W["MAP"] + 3)
            if value: p.setc(W["MAP"] + 3, value)
            p.store(W["MAP"])

        def try_axis(tl, th, sg, win_l, win_h, check, own, marks):
            p.copy(tl, V["NL_"]); p.copy(th, V["NH_"])
            ifelse(sg, lambda: add16(V["NL_"], V["NH_"], V["NSTV"], V["K255"]), lambda: add16(V["NL_"], V["NH_"], V["STV"], V["Z0"]), 1)
            p.copy(V["NL_"], V["QL_"]); p.copy(V["NH_"], V["QH_"])
            ifelse(sg, lambda: add16(V["QL_"], V["QH_"], V["K208"], V["K255"]), lambda: add16(V["QL_"], V["QH_"], V["K48"], V["Z0"]), 1)
            check()                                      # TV = what is in the map where the front of it would be
            own()                                        # its own cell does not count

            def commit():
                p.copy(V["I"], W[win_l] + 2); p.copy(V["NL_"], W[win_l] + 3); p.store(W[win_l])
                p.copy(V["I"], W[win_h] + 2); p.copy(V["NH_"], W[win_h] + 3); p.store(W[win_h])
                marks()
                p.clr(V["MOVED"]); p.add(V["MOVED"])
            lk("EQ", V["TV"], V["Z0"], V["TV"])
            if_(V["TV"], commit)

        def try_x():
            def own():
                lk("EQ", V["QH_"], V["TXH"], V["T"]); if_(V["T"], lambda: p.clr(V["TV"]))

            def marks():
                setmark(V["TYH"], V["TXH"], 0); setmark(V["TYH"], V["NH_"], 255)
            try_axis(V["TXL"], V["TXH"], V["SXN"], "TXLW", "TXHW", lambda: lk("MAP", V["TYH"], V["QH_"], V["TV"]), own, marks)

        def try_y():
            def own():
                lk("EQ", V["QH_"], V["TYH"], V["T"]); if_(V["T"], lambda: p.clr(V["TV"]))

            def marks():
                setmark(V["TYH"], V["TXH"], 0); setmark(V["NH_"], V["TXH"], 255)
            try_axis(V["TYL"], V["TYH"], V["SYN"], "TYLW", "TYHW", lambda: lk("MAP", V["QH_"], V["TXH"], V["TV"]), own, marks)

        def go():
            p.clr(V["MOVED"])
            ifelse(V["XBIG"], lambda: (try_x(), p.copy(V["MOVED"], V["AA"]), lk("EQ", V["AA"], V["Z0"], V["AA"]), if_(V["AA"], try_y)),
                   lambda: (try_y(), p.copy(V["MOVED"], V["AA"]), lk("EQ", V["AA"], V["Z0"], V["AA"]), if_(V["AA"], try_x)), 0)

        def chase():
            lk("LT", V["STOPV"], V["DXH"], V["AA"]); lk("LT", V["STOPV"], V["DYH"], V["BB"]); lk("ADD", V["AA"], V["BB"], V["FAR"])
            # bigger distance first: |dx| >= |dy|
            lk("LT", V["DYH"], V["DXH"], V["AA"]); lk("EQ", V["DYH"], V["DXH"], V["BB"]); lk("LT", V["DXL"], V["DYL"], V["CC"])
            lk("EQ", V["CC"], V["Z0"], V["CC"]); lk("ADD", V["BB"], V["CC"], V["BB"]); lk("EQ", V["BB"], V["K2"], V["BB"])
            lk("ADD", V["AA"], V["BB"], V["XBIG"])
            if_(V["FAR"], go)

        def hurt():
            p.clr(V["OLDH"]); p.copy(A["HEALTH"], V["OLDH"])
            lk("ATSW", None, V["EK"], V["SID"]); snd.emit_var(p, W["EVW"], V["SID"])
            lk("DMG", None, V["EK"], V["DAMG"])
            p.copy(V["DIFF"], W["DSW"] + 1); p.add(W["DSW"] + 1, (Z["DMGS"] >> 8) & 255)
            lk("DSW", None, V["DAMG"], V["DAMG"])
            p.copy(V["DAMG"], W["DAW"] + 1); p.copy(A["ARMOR"], W["DAW"] + 2); p.load(W["DAW"])
            p.copy(V["DAMG"], W["DHW"] + 1); p.copy(A["ARMOR"], W["DHW"] + 2); p.load(W["DHW"])
            p.copy(A["HEALTH"], W["SSU"] + 1); p.copy(W["DHW"] + 3, W["SSU"] + 2); p.load(W["SSU"])
            p.clr(A["ARMOR"]); p.move(W["DAW"] + 3, [A["ARMOR"]])
            p.clr(A["HEALTH"]); p.move(W["SSU"] + 3, [A["HEALTH"]])
            p.copy(V["DAMG"], V["T"]); p.move(V["T"], [12358])                               # screen flash: red by damage
            lk("EQ", V["DAMG"], V["Z0"], V["PA"]); lk("EQ", V["PA"], V["Z0"], V["PA"])         # hurt at all
            lk("EQ", A["HEALTH"], V["Z0"], V["PB"])                                          # dead now
            lk("EQ", V["OLDH"], V["Z0"], V["PC"]); lk("EQ", V["PC"], V["Z0"], V["PC"])       # was alive
            p.copy(V["PB"], V["T"]); p.copy(V["PC"], V["T2"])
            if_(V["T"], lambda: if_(V["T2"], lambda: snd.emit_const(p, W["EVW"], ID["PLAYERDEATH"])))
            lk("EQ", V["PB"], V["Z0"], V["T"]); p.copy(V["PA"], V["T2"])
            if_(V["T"], lambda: if_(V["T2"], lambda: snd.emit_const(p, W["EVW"], ID["PLAYERPAIN"])))

        def los():                                       # no wall on 4 points of the way from the enemy to the player
            p.clr(V["LOSOK"]); p.add(V["LOSOK"]); p.clr(V["ONE_"]); p.add(V["ONE_"])
            for k in range(1, 5):
                for dst, base, mag, sg, sc in ((V["XQ"], V["TXH"], V["DXH"], V["SXN"], "x"), (V["YQ"], V["TYH"], V["DYH"], V["SYN"], "y")):
                    p.clr(W["LPW"] + 1); p.setc(W["LPW"] + 1, ((Z["LERP"] >> 8) & 255) + k)
                    lk("ADD", mag, V["ONE_"], V["LN"])
                    lk("LPW", None, V["LN"], V["LX"])
                    lk("ADD", base, V["LX"], dst); lk("SUB", base, V["LX"], V["LY"])
                    p.copy(sg, V["T"]); if_(V["T"], lambda: p.copy(V["LY"], dst))
                lk("MAP2", V["YQ"], V["XQ"], V["TV"])
                if_(V["TV"], lambda: p.clr(V["LOSOK"]))

        def launch():                                    # the fireball block (proj_blocks.py) starts one at this enemy
            p.copy(V["I"], V["T"]); p.clr(A["PLQ"]); p.move(V["T"], [A["PLQ"]])

        def strike():                                    # the moment of an attack: shooters fire from afar, else it hits
            lk("PRW", None, V["EK"], V["SHOOTS"])
            lk("LT", V["DXH"], V["K2"], V["AA"]); lk("LT", V["DYH"], V["K2"], V["BB"]); lk("ADD", V["AA"], V["BB"], V["AA"])
            lk("EQ", V["AA"], V["K2"], V["NEARV"])
            lk("EQ", V["NEARV"], V["Z0"], V["AA"]); p.copy(V["SHOOTS"], V["BB"])
            p.clr(V["LAUNCHV"])
            if_(V["AA"], lambda: if_(V["BB"], lambda: p.add(V["LAUNCHV"])))
            ifelse(V["LAUNCHV"], launch, hurt, 0)

        def awake():
            for w, d in (("TXHW", "TXH"), ("TXLW", "TXL"), ("TYHW", "TYH"), ("TYLW", "TYL")):
                lk(w, None, V["I"], V[d])
            diff(A["PXL"], A["PXH"], V["TXL"], V["TXH"], V["DXL"], V["DXH"], V["SXN"])
            diff(A["PYL"], A["PYH"], V["TYL"], V["TYH"], V["DYL"], V["DYH"], V["SYN"])
            lk("STO", None, V["EK"], V["STOPV"]); lk("STP", None, V["EK"], V["STV"]); lk("NST", None, V["EK"], V["NSTV"])
            p.copy(V["IDLE"], V["T2"]); if_(V["T2"], chase)
            # in range of its attack, and ready or at the moment of the hit
            lk("ATW", None, V["EK"], V["ATKV"])
            lk("LT", V["ATKV"], V["DXH"], V["AA"]); lk("LT", V["ATKV"], V["DYH"], V["BB"]); lk("ADD", V["AA"], V["BB"], V["AA"])
            lk("EQ", V["AA"], V["Z0"], V["INR"])
            lk("RDW", None, V["EK"], V["RDYV"]); lk("LT", V["X"], V["RDYV"], V["AA"]); lk("EQ", V["AA"], V["Z0"], V["AA"])
            p.copy(V["IDLE"], V["BB"]); p.copy(V["INR"], V["CC"])
            p.clr(V["TRIG"])
            if_(V["AA"], lambda: if_(V["BB"], lambda: if_(V["CC"], lambda: p.add(V["TRIG"]))))
            lk("EQ", V["X"], V["K63"], V["X63"])
            p.copy(V["INR"], V["CC"]); p.copy(V["X63"], V["BB"])
            p.clr(V["X63"])
            if_(V["BB"], lambda: if_(V["CC"], lambda: p.add(V["X63"])))
            p.copy(V["TRIG"], V["AA"]); p.copy(V["X63"], V["BB"]); lk("ADD", V["AA"], V["BB"], V["AA"])

            def attack():
                los()

                def trig():
                    lk("ASW", None, V["EK"], V["AS"])
                    p.clr(V["NXV"]); p.copy(V["AS"], V["NXV"])
                p.copy(V["LOSOK"], V["BB"]); p.copy(V["TRIG"], V["CC"])
                if_(V["BB"], lambda: if_(V["CC"], trig))
                p.copy(V["LOSOK"], V["BB"]); p.copy(V["X63"], V["CC"])
                if_(V["BB"], lambda: if_(V["CC"], strike))
            if_(V["AA"], attack)

        p.note("Enemies: walk, attack, animate")
        p.clr(V["J"]); p.add(V["J"]); p.copy(V["NEV"], V["JC"])
        with p.loop(V["JC"]):
            p.sub(V["JC"])
            lk("ENL", None, V["J"], V["I"])
            lk("XSW", None, V["I"], V["X"]); lk("AWW", None, V["I"], V["AWF"])
            lk("THS", None, V["I"], V["S"]); lk("KD", None, V["S"], V["EK"]); lk("NX", None, V["X"], V["NXV"])
            lk("LT", V["X"], V["K80"], V["ALIVE"]); lk("LT", V["X"], V["K32"], V["IDLE"])
            # alive and asleep and idle: stands as it is
            p.copy(V["ALIVE"], V["AA"]); p.copy(V["IDLE"], V["BB"]); lk("EQ", V["AWF"], V["Z0"], V["CC"])
            if_(V["AA"], lambda: if_(V["BB"], lambda: if_(V["CC"], lambda: p.copy(V["X"], V["NXV"]))))
            # alive and awake
            p.copy(V["ALIVE"], V["AA"]); p.copy(V["AWF"], V["BB"])
            if_(V["AA"], lambda: if_(V["BB"], awake))
            p.copy(V["I"], W["XSW"] + 2); p.copy(V["NXV"], W["XSW"] + 3); p.store(W["XSW"])
            p.copy(V["EK"], W["FR"] + 1); p.copy(V["NXV"], W["FR"] + 2); p.load(W["FR"])
            p.copy(V["I"], W["THS"] + 2); p.copy(W["FR"] + 3, W["THS"] + 3); p.store(W["THS"])
            p.add(V["J"])

    # ------------------------------------------------------------------ picture
    def digits(self, gl, c0, value, width):
        p, V, W = self.p, self.WV, self.WW
        lk = self.lkw(W)
        lk("DH", None, value, V["G0"]); lk("DT", None, value, V["G1"]); lk("DO", None, value, V["G2"])
        pic_mid = (self.G["picbuf_addr"] >> 8) & 255
        for pos in range(3):
            for c in range(width):
                col = c0 + width * pos + c
                p.clr(W["STD"] + 1); p.setc(W["STD"] + 1, pic_mid + (col >> 1))
                p.clr(W["STD"] + 2); p.setc(W["STD"] + 2, (col & 1) * 128 + 102)
                p.copy(V["G%d" % pos], W[gl] + 1); p.add(W[gl] + 1, c)
                p.clr(W[gl] + 2)
                for row in range(10):
                    p.load(W[gl]); p.copy(W[gl] + 3, W["STD"] + 3); p.store(W["STD"])
                    p.add(W[gl] + 2); p.add(W["STD"] + 2)

    def draw(self):
        p, V, W, A, H, Z = self.p, self.WV, self.WW, self.A, self.H, self.Z
        lk, if_ = self.lkw(W), self.if_
        p.note("Weapon")
        for nm, key in (("FRMW", "FRMT"), ("R0W", "R0T"), ("NRW", "NRT")):
            p.copy(A["WPN"], W[nm] + 1); p.setc(W[nm] + 1, (Z[key] >> 8) & 255)
        lk("FRMW", None, V["FC"], V["FM"]); lk("R0W", None, V["FC"], V["R0"]); lk("NRW", None, V["FC"], V["NR"])
        lk("BLW", None, V["BPH"], V["BLOV"]); lk("BTW", None, V["BPH"], V["BTOV"])
        lk("BSW", None, A["WPN"], V["BASE"]); lk("RTW", None, A["WPN"], V["RTBV"])
        lk("ADD", V["BASE"], V["BLOV"], V["LEFT"]); lk("ADD", V["RTBV"], V["BTOV"], V["ST"]); lk("ADD", V["ST"], V["R0"], V["SR"])
        lk("NPCW", V["SR"], V["NR"], V["NPXW"])
        lk("WCNW", None, A["WPN"], V["CNTW"]); lk("WGHW", None, A["WPN"], W["WGW"])
        lk("LTW", None, A["LVP"], V["T"]); p.copy(V["T"], W["CMW"] + 1)
        p.clr(V["CI"])
        with p.loop(V["CNTW"]):
            p.sub(V["CNTW"])
            lk("ADD", V["LEFT"], V["CI"], V["SC"])
            lk("COLLO", None, V["SC"], V["DL"]); lk("COLMIDT", None, V["SC"], W["STW"] + 1)
            lk("ADD", V["DL"], V["SR"], W["STW"] + 2)
            lk("ADD", V["FM"], V["CI"], W["WGW"] + 1)
            p.copy(V["R0"], W["WGW"] + 2)
            p.copy(V["NPXW"], V["CNTP"])
            with p.loop(V["CNTP"]):
                p.sub(V["CNTP"])
                p.load(W["WGW"]); p.copy(W["WGW"] + 3, V["T"])
                lk("TRW", None, V["T"], V["T2"])

                def put():
                    p.copy(V["T"], W["CMW"] + 2); p.load(W["CMW"]); p.copy(W["CMW"] + 3, W["STW"] + 3); p.store(W["STW"])
                if_(V["T2"], put)
                p.add(W["STW"] + 2); p.add(W["WGW"] + 2)
            p.add(V["CI"])

        p.note("Ammo, health and armor numbers, the face")
        self.cur_ammo()
        self.digits("GLW", 0, V["DISP"], 4)
        self.digits("GLHW", 12, A["HEALTH"], 3)
        self.digits("GLRW", 45, A["ARMOR"], 3)
        lk("FB", None, A["HEALTH"], V["FBV"])
        pic_mid = (self.G["picbuf_addr"] >> 8) & 255
        for c in range(6):
            col = 36 + c
            p.clr(W["STD"] + 1); p.setc(W["STD"] + 1, pic_mid + (col >> 1))
            p.clr(W["STD"] + 2); p.setc(W["STD"] + 2, (col & 1) * 128 + 100)
            p.copy(V["FBV"], W["GLFW"] + 1); p.add(W["GLFW"] + 1, c)
            p.clr(W["GLFW"] + 2)
            for row in range(18):
                p.load(W["GLFW"]); p.copy(W["GLFW"] + 3, W["STD"] + 3); p.store(W["STD"])
                p.add(W["GLFW"] + 2); p.add(W["STD"] + 2)
