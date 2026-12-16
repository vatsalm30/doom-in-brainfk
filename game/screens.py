"""Brainfuck for the title screen and the skill menu (block S). Used by gen_game.py.

At the start (when the runtime sets cell 12361: no difficulty was given on the command line) the program saves the picture
buffer (it holds the baked status bar), copies the title picture into it, presents it until fire / use is pressed, does the
same with the skill menu until a key 1 to 5 is pressed (cell 12298), sets the difficulty from it, puts the picture buffer back
and starts the game over (hud.restart), so that the extra monsters of that difficulty are in place.
Copying a picture is a loop over its 40 pages of 256 cells (the pictures use the layout of the picture buffer)."""

PAGES = 40


class Screens:
    def __init__(self, p, cells, G, diff_cell):
        """diff_cell: the cell where block M keeps the difficulty"""
        self.p, self.G, self.Z, self.diff_cell = p, G, G["act"], diff_cell
        self.W = {n: cells(4) for n in ("SW", "DW", "KT")}
        self.V = {n: cells() for n in ("PG", "CNT", "GO", "K", "D1", "MENU", "T", "ST")}

    def setup(self):
        p, W, Z = self.p, self.W, self.Z
        p.setc(W["KT"], Z["SKT"] >> 16); p.setc(W["KT"] + 1, (Z["SKT"] >> 8) & 255)

    def copy(self, src, dst):
        """copy the 10240 cells at src to dst (both 256 aligned)"""
        p, V, W = self.p, self.V, self.W
        for win, a in (("SW", src), ("DW", dst)):
            for k, v in enumerate((a >> 16, (a >> 8) & 255, 0)):
                p.clr(W[win] + k)
                if v: p.setc(W[win] + k, v)
        p.clr(V["PG"]); p.setc(V["PG"], PAGES)
        with p.loop(V["PG"]):
            p.sub(V["PG"])
            for _ in range(2):
                p.clr(V["CNT"]); p.setc(V["CNT"], 128)
                with p.loop(V["CNT"]):
                    p.sub(V["CNT"])
                    p.load(W["SW"]); p.copy(W["SW"] + 3, W["DW"] + 3); p.store(W["DW"])
                    p.add(W["SW"] + 2); p.add(W["DW"] + 2)
            p.add(W["SW"] + 1); p.add(W["DW"] + 1)

    def present_until(self, cells, on_key=None):
        """present the picture every tick until one of the one shot input cells holds something; its value is left in K"""
        p, V = self.p, self.V
        p.clr(V["GO"]); p.add(V["GO"])
        with p.loop(V["GO"]):
            p.out.append("#")
            p.clr(V["K"])
            for c in cells:
                p.move(c, [V["K"]])
            if on_key:
                on_key()
            else:
                p.copy(V["K"], V["T"])
                with p.loop(V["T"]):
                    p.clr(V["GO"]); p.clr(V["T"])

    def run(self, hud):
        p, V, W, Z, G = self.p, self.V, self.W, self.Z, self.G
        pic = G["picbuf_addr"]
        p.note("Title screen and skill menu")
        p.clr(V["MENU"]); p.move(12361, [V["MENU"]])
        with p.loop(V["MENU"]):
            p.clr(V["MENU"])
            self.copy(pic, Z["PICSAVE"])
            self.copy(Z["TITLE"], pic)
            self.present_until((12295, 12296))
            self.copy(Z["MENU"], pic)

            def key():
                p.clr(V["D1"])
                p.copy(V["K"], W["KT"] + 2); p.load(W["KT"]); p.copy(W["KT"] + 3, V["D1"])
                p.copy(V["D1"], V["T"])
                with p.loop(V["T"]):
                    p.clr(V["GO"]); p.clr(V["T"])
            self.present_until((12298,), on_key=key)
            p.clr(self.diff_cell); p.move(V["D1"], [self.diff_cell]); p.sub(self.diff_cell)
            self.copy(Z["PICSAVE"], pic)
            hud.restart(keep_stats=False)
