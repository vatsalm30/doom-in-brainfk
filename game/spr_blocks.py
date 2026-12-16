"""Brainfuck for the sprite phase of the engine: project the things of the map (block B), then draw them from far to
near in 8 distance buckets with a depth test against the walls (block C). Used by gen_game.py."""
import snd_blocks as snd

DEPTH, LISTH, LISTC, LISTS, LISTI = 0x3F000, 0x3F100, 0x3F200, 0x3F300, 0x3F400


class Sprites:
    def __init__(self, p, cells, G, A):
        """p: writer, cells: allocator, G: spr.json, A: dict of the wall block's variables (PXH PXL PYH PYL VAH VAL)"""
        self.p, self.G, self.A = p, G, A
        self.hdr = None                             # the level header (level_blocks.py), set by gen_game
        self.R, self.S, self.F, self.Z = G["ray"], G["spr"], G["flr"], G["act"]
        self.CMAP, self.PICBUF = G["colormap_addr"], G["picbuf_addr"]
        wb = ["ADD", "CAR", "MULH", "MULL", "LT", "EQ", "NOT", "HTF", "CEN", "TG0", "TG1", "TG2", "TG3", "TG4",
              "THXH", "THXL", "THYH", "THYL", "THSP", "LH", "LC", "LS", "LI", "EFX", "NH", "NA", "NR", "NS", "NWS", "NWC", "NKB", "NKY", "NKR", "NRK", "NWR", "NWZ", "EVW", "EFXS", "ICN"]
        self.B = {n: cells(4) for n in wb}
        vb = ("I", "CNTI", "NPXL", "NPXH", "NPYL", "NPYH", "TCM", "TCS", "TSM", "TSS", "TNS", "TXL", "TXH", "TYL", "TYH",
              "S", "DXL", "DXH", "DYL", "DYH", "SDX", "SDY", "FL", "FH", "RL", "RH", "T2L", "T2H", "HPS", "CB", "SR",
              "VL", "VH", "T", "TB", "TC", "TD", "TE", "LN", "ONE", "ZERO", "C127", "C0", "C255", "TA", "TMPL", "ALV",
              "XL", "XH", "AL", "C128", "C4", "PE", "N1", "N2", "N3", "N4", "SIDV")
        self.BV = {n: cells() for n in vb}
        wc = ["ADD", "SUB", "LT", "EQ", "MULH", "ADDS", "INS", "SCC", "SHR1", "SHR5", "TR", "STW", "STH", "VFH", "VFV",
              "TOP2", "K02", "NP2", "LTAB", "LH", "LC", "LS", "DEP", "SCH", "SCM", "TEXL", "CM", "ST", "COLLO", "COLMIDT"]
        self.C = {n: cells(4) for n in wc}
        vc = ("BK", "CNTB", "CNTE", "E", "LN", "HPS", "CB", "S", "FLAG", "TW", "TH", "WC", "T", "T2", "T3", "T4", "T5",
              "HALF", "CL", "M", "HPX", "TOP", "K0", "NPX", "LVV", "EIGHT", "J", "CNTJ", "SCB", "COL", "D", "FR", "U",
              "PH", "PM", "DL", "K", "CNTP", "FR2", "RR", "TX", "T1", "EL", "HB", "BOT")
        self.CV = {n: cells() for n in vc}

    # ------------------------------------------------------------------ helpers
    def tab(self, win, base, mid=True):
        self.p.setc(win, base >> 16)
        if mid: self.p.setc(win + 1, (base >> 8) & 255)

    def setup(self):
        p, R, S, B, C, F = self.p, self.R, self.S, self.B, self.C, self.F
        for nm, key in (("ADD", "ADD"), ("CAR", "CAR"), ("MULH", "MULHI"), ("MULL", "MULLO"), ("LT", "LT"), ("EQ", "EQ"),
                        ("HTF", "HTF"), ("CEN", "CENTER")):
            src = S if key in ("MULLO", "HTF", "CENTER") else R
            p.setc(B[nm], src[key] >> 16)
        self.tab(B["NOT"], S["NOT8"])
        for k in range(5):
            p.setc(B["TG%d" % k], S["TG"] >> 16); p.setc(B["TG%d" % k] + 1, k * 4)
        for nm in ("THXH", "THXL", "THYH", "THYL", "THSP"):
            self.tab(B[nm], S[nm])
        for nm, base in (("LH", LISTH), ("LC", LISTC), ("LS", LISTS), ("LI", LISTI)):
            self.tab(B[nm], base)
        self.tab(B["EFX"], self.Z["EFX"])
        for nm in ("NH", "NA", "NR", "NS", "NWS", "NWC", "NKB", "NKY", "NKR", "NRK", "NWR", "NWZ"):
            p.setc(B[nm], self.Z[nm] >> 16)
        snd.setup(p, B["EVW"]); self.tab(B["EFXS"], self.Z["EFXSND"]); self.tab(B["ICN"], self.Z["ICNT"])
        p.setc(self.BV["C128"], 128); p.setc(self.BV["C4"], 4)
        p.setc(self.BV["ONE"], 1); p.setc(self.BV["C127"], 127); p.setc(self.BV["C255"], 255)
        for nm, key, src in (("ADD", "ADD", R), ("SUB", "SUB", S), ("LT", "LT", R), ("EQ", "EQ", R), ("MULH", "MULHI", R),
                             ("ADDS", "ADDS", R), ("VFH", "VF", S), ("VFV", "VF", S), ("TOP2", "TOP3", F), ("K02", "K03S", F),
                             ("NP2", "NP33", F), ("LTAB", "LTAB", R), ("SCH", "SCOLHI", S), ("SCM", "SCOLMID", S)):
            p.setc(C[nm], src[key] >> 16)
        for nm, key in (("INS", "INS"), ("SCC", "SCC"), ("SHR1", "SHR1"), ("SHR5", "SHR5"), ("TR", "TR"),
                        ("STW", "STW"), ("STH", "STH")):
            self.tab(C[nm], S[key])
        self.tab(C["DEP"], DEPTH)
        for nm, base in (("LH", LISTH), ("LC", LISTC), ("LS", LISTS)):
            self.tab(C[nm], base)
        self.tab(C["COLLO"], self.G["collo"]); self.tab(C["COLMIDT"], self.G["colmidt"])
        p.setc(C["CM"], self.CMAP >> 16); p.setc(C["ST"], self.PICBUF >> 16)
        p.setc(self.CV["EIGHT"], 8)

    # ------------------------------------------------------------------ block B: projection
    def project(self):
        p, B, V, A, S = self.p, self.B, self.BV, self.A, self.S

        def lk(win, mid=None, lo=None, dst=None):
            if mid is not None: p.copy(mid, B[win] + 1)
            if lo is not None: p.copy(lo, B[win] + 2)
            p.load(B[win])
            if dst is not None: p.copy(B[win] + 3, dst)

        def if_(flag, body):
            with p.loop(flag):
                body(); p.clr(flag)

        def add16(dl, dh, sl, sh):
            lk("ADD", dl, sl); lk("CAR", dl, sl)
            p.copy(B["ADD"] + 3, dl)
            lk("ADD", dh, sh); p.copy(B["ADD"] + 3, dh)
            p.move(B["CAR"] + 3, [dh])

        def negate(l, h):
            lk("NOT", None, l, l); lk("NOT", None, h, h)
            add16(l, h, V["ONE"], V["ZERO"])

        def prod(ml, mh, c, ol, oh):
            lk("MULH", ml, c, ol); lk("MULH", mh, c, oh); lk("MULL", mh, c, V["TMPL"])
            add16(ol, oh, V["TMPL"], V["ZERO"])

        def term(vl, vh, sd, c, sc, ol, oh):
            prod(vl, vh, c, ol, oh)
            lk("ADD", sd, sc, V["T"]); lk("EQ", V["T"], V["ONE"], V["T"])
            if_(V["T"], lambda: negate(ol, oh))

        def magsign(l, h, sg):
            lk("LT", V["C127"], h, sg)
            p.copy(sg, V["T"])
            if_(V["T"], lambda: negate(l, h))

        p.note("Sprites: projection")
        # player position, negated
        p.copy(A["PXL"], V["NPXL"]); p.copy(A["PXH"], V["NPXH"]); negate(V["NPXL"], V["NPXH"])
        p.copy(A["PYL"], V["NPYL"]); p.copy(A["PYH"], V["NPYH"]); negate(V["NPYL"], V["NPYH"])
        # trig of the view angle
        tg = [("TG%d" % k, nm) for k, nm in enumerate(("TCM", "TCS", "TSM", "TSS", "TNS"))]
        for w, _ in tg: p.copy(A["VAL"], B[w] + 2)
        p.copy(A["VAH"], V["TA"])
        with p.loop(V["TA"]):
            p.sub(V["TA"])
            for w, _ in tg: p.add(B[w] + 1)
        for w, nm in tg:
            p.load(B[w]); p.copy(B[w] + 3, V[nm])
        p.copy(A["VAH"], V["TA"])
        with p.loop(V["TA"]):
            p.sub(V["TA"])
            for w, _ in tg: p.sub(B[w] + 1)
        p.clr(V["LN"]); p.clr(V["I"]); p.add(V["I"])
        self.hdr.read(0, V["CNTI"])
        with p.loop(V["CNTI"]):
            p.sub(V["CNTI"])
            for w, d in (("THXH", "TXH"), ("THXL", "TXL"), ("THYH", "TYH"), ("THYL", "TYL"), ("THSP", "S")):
                lk(w, None, V["I"], V[d])
            p.copy(V["TXL"], V["DXL"]); p.copy(V["TXH"], V["DXH"]); add16(V["DXL"], V["DXH"], V["NPXL"], V["NPXH"])
            p.copy(V["TYL"], V["DYL"]); p.copy(V["TYH"], V["DYH"]); add16(V["DYL"], V["DYH"], V["NPYL"], V["NPYH"])
            magsign(V["DXL"], V["DXH"], V["SDX"]); magsign(V["DYL"], V["DYH"], V["SDY"])

            def pick():                          # an item within half a cell: apply its effect, hide it
                for win, var in (("NH", "HEALTH"), ("NA", "AMMO"), ("NR", "ARMOR"), ("NS", "SHELLS"), ("NWS", "HAVES"), ("NWC", "HAVEC"),
                                 ("NKB", "KEYB"), ("NKY", "KEYY"), ("NKR", "KEYR"),
                                 ("NRK", "ROCKS"), ("NWR", "HAVER"), ("NWZ", "HAVEZ")):
                    p.copy(V["PE"], B[win] + 1); p.setc(B[win] + 1, (self.Z[win] >> 8) & 255)
                    p.copy(A[var], B[win] + 2); p.load(B[win])
                    p.clr(A[var]); p.move(B[win] + 3, [A[var]])
                lk("EFXS", None, V["PE"], V["SIDV"]); snd.emit_var(p, B["EVW"], V["SIDV"])
                p.add(12359)                                                       # screen flash: gold
                lk("ICN", None, V["PE"], V["T"])
                with p.loop(V["T"]):                                               # counts for the items percentage
                    p.sub(V["T"]); p.add(A["ITEMS"])
                p.clr(V["S"]); p.setc(V["S"], self.Z["BLANK"])
                p.copy(V["I"], B["THSP"] + 2); p.copy(V["S"], B["THSP"] + 3); p.store(B["THSP"])
            lk("LT", V["DXL"], V["C128"], V["N1"]); lk("LT", V["DYL"], V["C128"], V["N2"])
            lk("EQ", V["DXH"], V["ZERO"], V["N3"]); lk("EQ", V["DYH"], V["ZERO"], V["N4"])
            lk("ADD", V["N1"], V["N2"], V["N1"]); lk("ADD", V["N3"], V["N4"], V["N3"]); lk("ADD", V["N1"], V["N3"], V["N1"])
            lk("EQ", V["N1"], V["C4"], V["N1"]); lk("EFX", None, V["S"], V["PE"])
            if_(V["N1"], lambda: if_(V["PE"], pick))
            term(V["DXL"], V["DXH"], V["SDX"], V["TCM"], V["TCS"], V["FL"], V["FH"])
            term(V["DYL"], V["DYH"], V["SDY"], V["TSM"], V["TNS"], V["T2L"], V["T2H"])
            add16(V["FL"], V["FH"], V["T2L"], V["T2H"])
            lk("HTF", V["FH"], V["FL"], V["HPS"])
            p.copy(V["HPS"], V["ALV"])

            def seen():
                term(V["DXL"], V["DXH"], V["SDX"], V["TSM"], V["TSS"], V["RL"], V["RH"])
                term(V["DYL"], V["DYH"], V["SDY"], V["TCM"], V["TCS"], V["T2L"], V["T2H"])
                add16(V["RL"], V["RH"], V["T2L"], V["T2H"])
                magsign(V["RL"], V["RH"], V["SR"])
                prod(V["RL"], V["RH"], V["HPS"], V["VL"], V["VH"])
                p.copy(V["SR"], V["TB"])
                if_(V["TB"], lambda: negate(V["VL"], V["VH"]))
                lk("CEN", V["VH"], V["VL"], V["CB"])
                lk("LT", V["C0"], V["CB"], V["TC"]); lk("LT", V["CB"], V["C255"], V["TD"])

                def inside():
                    def add_entry():
                        p.add(V["LN"])
                        for w, src in (("LH", "HPS"), ("LC", "CB"), ("LS", "S"), ("LI", "I")):
                            p.copy(V["LN"], B[w] + 2); p.copy(V[src], B[w] + 3); p.store(B[w])
                    if_(V["TD"], add_entry)
                if_(V["TC"], inside)
            if_(V["ALV"], seen)
            p.add(V["I"])

    # ------------------------------------------------------------------ block C: drawing
    def draw(self):
        p, C, V, S = self.p, self.C, self.CV, self.S

        def lk(win, mid=None, lo=None, dst=None):
            if mid is not None: p.copy(mid, C[win] + 1)
            if lo is not None: p.copy(lo, C[win] + 2)
            p.load(C[win])
            if dst is not None: p.copy(C[win] + 3, dst)

        def if_(flag, body):
            with p.loop(flag):
                body(); p.clr(flag)

        def ifelse(flag, a, b):
            p.copy(flag, V["T1"]); p.setc(V["EL"], 1)
            with p.loop(V["T1"]):
                a(); p.clr(V["EL"]); p.clr(V["T1"])
            with p.loop(V["EL"]):
                b(); p.clr(V["EL"])

        def pixels():
            lk("VFV", V["HPX"], V["K"], V["FR2"])
            lk("MULH", V["FR2"], V["TH"], V["RR"])
            p.copy(V["RR"], C["TEXL"] + 2); p.load(C["TEXL"]); p.copy(C["TEXL"] + 3, V["TX"])
            lk("TR", None, V["TX"], V["T5"])

            def put():
                p.copy(V["TX"], C["CM"] + 2); p.load(C["CM"]); p.copy(C["CM"] + 3, C["ST"] + 3); p.store(C["ST"])
            if_(V["T5"], put)
            p.add(C["ST"] + 2); p.add(V["K"])

        def column():
            lk("SCC", None, V["SCB"], V["COL"])
            lk("DEP", None, V["COL"], V["D"])
            lk("LT", V["D"], V["HPS"], V["T4"])

            def go():
                lk("VFH", V["WC"], V["J"], V["FR"])
                lk("MULH", V["FR"], V["TW"], V["U"])
                lk("SCH", V["S"], V["U"], V["PH"]); lk("SCM", V["S"], V["U"], V["PM"])
                lk("COLLO", None, V["COL"], V["DL"]); lk("COLMIDT", None, V["COL"], C["ST"] + 1)
                lk("ADD", V["DL"], V["TOP"], C["ST"] + 2)
                p.copy(V["PH"], C["TEXL"]); p.copy(V["PM"], C["TEXL"] + 1)
                p.copy(V["K0"], V["K"]); p.copy(V["NPX"], V["CNTP"])
                with p.loop(V["CNTP"]):
                    p.sub(V["CNTP"])
                    pixels()
            if_(V["T4"], go)

        def sprite():
            lk("STW", None, V["S"], V["TW"]); lk("STH", None, V["S"], V["TH"])
            lk("MULH", V["HPS"], V["TW"], V["WC"])
            p.copy(V["WC"], V["T"])

            def have_width():
                lk("SHR1", None, V["WC"], V["HALF"])
                lk("LT", V["CB"], V["HALF"], V["T2"])

                def visible():
                    lk("SUB", V["CB"], V["HALF"], V["CL"])
                    lk("MULH", V["HPS"], V["TH"], V["M"]); lk("ADDS", V["M"], V["M"], V["HPX"])
                    lk("SHR1", None, V["HPS"], V["HB"]); lk("ADD", V["HB"], self.A["HZ"], V["BOT"])   # bottom row
                    lk("TOP2", V["BOT"], V["HPX"], V["TOP"]); lk("K02", V["BOT"], V["HPX"], V["K0"])
                    lk("NP2", V["BOT"], V["HPX"], V["NPX"])
                    lk("LTAB", V["HPS"], V["EIGHT"], V["LVV"])
                    p.copy(V["LVV"], C["CM"] + 1)
                    p.clr(V["J"]); p.copy(V["WC"], V["CNTJ"])
                    with p.loop(V["CNTJ"]):
                        p.sub(V["CNTJ"])
                        lk("ADD", V["CL"], V["J"], V["SCB"])
                        lk("INS", None, V["SCB"], V["T3"])
                        if_(V["T3"], column)
                        p.add(V["J"])
                ifelse(V["T2"], lambda: None, visible)
            if_(V["T"], have_width)

        p.note("Sprites: draw, far to near in 8 buckets")
        p.clr(V["BK"]); p.setc(V["CNTB"], 8)
        with p.loop(V["CNTB"]):
            p.sub(V["CNTB"])
            p.copy(self.BV["LN"], V["CNTE"])
            p.clr(V["E"]); p.add(V["E"])
            with p.loop(V["CNTE"]):
                p.sub(V["CNTE"])
                lk("LH", None, V["E"], V["HPS"]); lk("LC", None, V["E"], V["CB"]); lk("LS", None, V["E"], V["S"])
                lk("SHR5", None, V["HPS"], V["T"]); lk("EQ", V["T"], V["BK"], V["FLAG"])
                if_(V["FLAG"], sprite)
                p.add(V["E"])
            p.add(V["BK"])
