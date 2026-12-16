"""Brainfuck for the automap (block U). Used by gen_game.py.

Tab (cell 12362) switches it on and off. While on, after everything else is drawn, the 80 x 100 view is overwritten with a map
of the 80 x 100 cells around the player, one picture cell per map cell: walls red, closed doors yellow, exit switches green,
what is empty black (walls that a door opened onto disappear, like in Doom); the player is a white square with a gold dot on
the side he faces (north is up). The game goes on while it is shown. The map is the one the ray caster uses (MAPT2) and the
door table DID (hence doors that opened are drawn as open)."""


class Automap:
    def __init__(self, p, cells, G, A):
        self.p, self.G, self.A = p, G, A
        self.R, self.D, self.Z = G["ray"], G["door"], G["act"]
        self.W = {n: cells(4) for n in ("MT", "DD", "AT", "AC", "ST", "EQ")}
        self.V = {n: cells() for n in ("ON", "KEY", "T", "X", "Y", "X0", "Y0", "CC", "RC", "COL", "ID", "TG", "MIDV", "LO0", "Z0",
                                       "K1", "F", "Q", "AH", "TV")}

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
        p, W, V, R, D, Z = self.p, self.W, self.V, self.R, self.D, self.Z
        p.setc(W["MT"], R["MAPT2"] >> 16); p.setc(W["DD"], D["DID"] >> 16)
        for nm, key in (("AT", "AMT"), ("AC", "AMC")):
            p.setc(W[nm], Z[key] >> 16); p.setc(W[nm] + 1, (Z[key] >> 8) & 255)
        p.setc(W["ST"], self.G["picbuf_addr"] >> 16); p.setc(W["EQ"], R["EQ"] >> 16)
        p.setc(V["K1"], 1)

    def put(self, col, row, color):
        """a picture cell at a fixed place"""
        p, W = self.p, self.W
        a = self.G["picbuf_addr"] + 128 * (col % 2) + 256 * (col // 2) + row
        for k, v in enumerate((a >> 16, (a >> 8) & 255, a & 255)):
            p.clr(W["ST"] + k); p.setc(W["ST"] + k, v)
        p.clr(W["ST"] + 3); p.setc(W["ST"] + 3, color)
        p.store(W["ST"])

    def update(self):
        p, W, V, A, Z = self.p, self.W, self.V, self.A, self.Z
        lk, if_ = self.lk, self.if_
        p.note("Automap")
        p.clr(V["KEY"]); p.move(12362, [V["KEY"]])
        if_(V["KEY"], lambda: (p.clr(V["T"]), p.add(V["T"]), lk("EQ", V["ON"], V["Z0"], V["ON"])))      # ON := not ON
        p.copy(V["ON"], V["F"])
        mid0 = (self.G["picbuf_addr"] >> 8) & 255

        def draw():
            p.clr(V["X0"]); p.copy(A["PXH"], V["X0"]); p.add(V["X0"], 216)          # 40 cells to the left of the player
            p.clr(V["Y0"]); p.copy(A["PYH"], V["Y0"]); p.add(V["Y0"], 206)          # 50 cells above
            p.clr(V["X"]); p.copy(V["X0"], V["X"])
            p.clr(V["MIDV"]); p.setc(V["MIDV"], mid0); p.clr(V["TG"])
            p.clr(V["CC"]); p.setc(V["CC"], 80)
            with p.loop(V["CC"]):
                p.sub(V["CC"])
                p.copy(V["MIDV"], W["ST"] + 1)
                p.clr(W["ST"] + 2)
                p.copy(V["TG"], V["T"])
                with p.loop(V["T"]):
                    p.sub(V["T"]); p.setc(W["ST"] + 2, 128)                          # odd columns: the second half of the page
                p.clr(V["Y"]); p.copy(V["Y0"], V["Y"])
                p.clr(V["RC"]); p.setc(V["RC"], 100)
                with p.loop(V["RC"]):
                    p.sub(V["RC"])
                    lk("MT", V["Y"], V["X"], V["TV"])
                    lk("AT", None, V["TV"], V["COL"])
                    lk("DD", V["Y"], V["X"], V["ID"])
                    lk("AC", None, V["ID"], V["T"])
                    p.copy(V["T"], V["F"])
                    if_(V["F"], lambda: (p.clr(V["COL"]), p.copy(V["T"], V["COL"])))
                    p.copy(V["COL"], W["ST"] + 3); p.store(W["ST"])
                    p.add(W["ST"] + 2); p.add(V["Y"])
                p.add(V["X"])
                # next column: the page changes every second column
                p.copy(V["TG"], V["T"])
                with p.loop(V["T"]):
                    p.clr(V["T"]); p.add(V["MIDV"]); p.clr(V["TG"]); p.setc(V["Q"], 1)
                lk("EQ", V["Q"], V["Z0"], V["F"])
                if_(V["F"], lambda: (p.clr(V["TG"]), p.add(V["TG"])))
                p.clr(V["Q"])
            # the player
            for dc in (-1, 0, 1):
                for dr in (-1, 0, 1):
                    self.put(40 + dc, 50 + dr, Z["AMWHITE"])
            p.clr(V["AH"]); p.copy(A["VAH"], V["AH"])
            for q, (dc, dr) in enumerate(((2, 0), (0, -2), (-2, 0), (0, 2))):
                p.clr(V["T"]); p.setc(V["T"], q)
                lk("EQ", V["AH"], V["T"], V["F"])
                if_(V["F"], lambda dc=dc, dr=dr: self.put(40 + dc, 50 + dr, Z["AMGOLD"]))
        if_(V["F"], draw)
