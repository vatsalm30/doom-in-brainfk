#!/usr/bin/env python3
"""Generates game.bf: the textured wall ray caster. Per frame, for each of the 80 screen columns:

  ray angle = view angle + column offset                      (16 bit add through tables)
  per angle tables: step lengths, slide, signs                (lookups)
  per angle and position tables: distance to the first grid line, and where along the wall that is
  DDA: compare tX < tY (16 bit), step in x or y, look into the map, until a cell holds a wall
  wall height = HT[t], fish eye corrected, light, texture column, then the same column drawing as wall_demo
Everything is a lookup: copy the index bytes into an address window [hi][mid][lo][V], @, copy V out.
Floors and ceilings are textured: per pixel the world position comes from tables (ray distance of the row times the
ray direction, as two bytes each), and its low bytes index the flat.
Keys: W / S walk, A / D strafe, the mouse turns and looks up and down.
Space or R fires the pistol. The status bar sits in rows 100..119 of the picture.
Needs hud.dat / hud.json made by mkgame.py + mkray.py + mkspr.py + mkflr.py + mkhud.py.
    bf2macho -S -d act.dat game.bf game.s"""
import json, sys
from gen_terrain import P, finish
from spr_blocks import Sprites, DEPTH
from hud_blocks import Hud
from door_blocks import Doors
from proj_blocks import Projectiles
from screens import Screens
from automap import Automap
from intermission import Intermission
from level_blocks import Header, H_PXH, H_PXL, H_PYH, H_PYL, H_VAH, H_VAL

G = json.load(open("act.json"))
R = G["ray"]
F = G["flr"]
B = 0x36000
CTRL, PAL, PICBUF, CMAP = 0x20000, G["palette_addr"], G["picbuf_addr"], G["colormap_addr"]


_dat = None


def bar_pixel(addr):
    """the byte at tape address addr in the data file (the status bar is baked into the picture memory there)"""
    global _dat
    import struct
    if _dat is None:
        raw = open("act.dat", "rb").read()
        _dat, pos = {}, 4
        while pos < len(raw):
            a, n = struct.unpack_from(">II", raw, pos); pos += 8
            _dat[a] = raw[pos:pos + n]; pos += n
    for a, b in _dat.items():
        if a <= addr < a + len(b):
            return b[addr - a]
    return 0


def near(rgb):
    return min(range(256), key=lambda i: sum((G["palette"][i][k] - rgb[k]) ** 2 for k in range(3)))


CEIL_IDX, FLOOR_IDX = near((50, 50, 60)), near((80, 70, 60))
TURN = 12


def build():
    p = P()
    n = [0]

    def cells(k=1):
        a = B + n[0]; n[0] += k; return a

    pa_names = ["DXL", "DXH", "DYL", "DYH", "WYSL", "WYSH", "WXSL", "WXSH", "SGX", "SGY", "FLY"]
    t0_names = ["T0XL", "T0XH", "D0YL", "D0YH", "T0YL", "T0YH", "D0XL", "D0XH"]
    PAW = {nm: cells(4) for nm in pa_names}          # the copies are limited to 256 back / 4095 forward, so the
    T0W = {nm: cells(4) for nm in t0_names}          # variables sit between the windows
    DCW = {nm: cells(4) for nm in ("DCX", "DCY")}
    V = {nm: cells() for nm in (
        "COL", "CNT", "FOREVER", "PXH", "PXL", "PYH", "PYL", "VAH", "VAL", "AH", "AL", "DXL", "DXH", "DYL", "DYH",
        "WYSL", "WYSH", "WXSL", "WXSH", "SGX", "SGY", "FLY", "TXL", "TXH", "TYL", "TYH", "WYL", "WYH", "WXL", "WXH",
        "MX", "MY", "STX", "STY", "SIDE", "GO", "THL", "THH", "UWL", "UWH", "FLIP", "TEX", "T1", "T2", "EL", "RLT",
        "HP0", "HP", "U1", "U2", "U", "LV0", "LVS", "LV", "TI", "CHI", "CMID", "CLASS", "ROW0", "N", "DLO", "TMP",
        "CEILC", "FLOORC", "KEYL", "KEYR", "TURNL", "TURNH", "TURNRL", "TURNRH", "TA", "D0YL", "D0YH", "D0XL", "D0XH",
        "KEYU", "KEYD", "MOVE", "AH2", "AL2", "NXL", "NXH", "QL", "QH", "NEG", "TV", "C127", "MDX", "MGPL", "MGPH", "MGNL", "MGNH", "MOVE2",
        "SI", "MDY", "HZ", "HM1", "N1", "N2", "FLG", "LVP", "KK", "HPK", "CA", "HEALTH", "ARMOR", "AMMO", "SHELLS", "HAVES", "HAVEC", "WPN")}
    wn = ["NSW", "WHZ", "WHM", "WN1", "WN2", "WFL",
          "ZHW", "ZLW", "QAX", "QBX", "QAY", "QBY", "SUX", "SUY", "LKW", "FFW", "FCW", "CMF", "CMC",
          "ADDW", "CARW", "LTW", "EQW", "ADDSW", "MULW", "MKW", "MAPW", "MAPLW", "HTW", "GFW", "UTFW", "UTCW",
          "LTABW", "NEGOLW", "NEGOHW", "PT_HP",
          "MVXLW", "MVXHW", "MVYLW", "MVYHW", "MNLW", "MNHW",
          "DPW", "CHI_W", "CMID_W", "CLASS_W", "VT", "ROWTOP", "K0", "NPIX", "COLLO", "COLMIDT", "TEXEL", "CM", "ST", "STC", "MAPBW"]
    W = {nm: cells(4) for nm in wn}
    for nm in ("PLQ", "PLR", "SPX", "SPY", "ROCKS", "HAVER", "HAVEZ", "KILLS", "ITEMS", "TICKS", "SECS", "MINS", "KEYB", "KEYY", "KEYR", "HITX", "HITY", "HITH", "HITL", "C40", "NEWL"):     # after the windows: a copy reaches
        V[nm] = cells()                                                          # only 256 cells back
    HDR = Header(p, cells)
    SP = Sprites(p, cells, G, V)
    SP.hdr = HDR
    build.V = V
    HUD = Hud(p, cells, G, V, SP)
    HUD.hdr = HDR
    build.HUD = HUD
    DOORS = Doors(p, cells, G, V, key_colors=[near(c) for c in ((30, 30, 255), (235, 215, 20), (230, 20, 20))],
                  bar_pixel=bar_pixel)
    DOORS.hdr = HDR
    PROJ = Projectiles(p, cells, G, V, HUD.MV["DIFF"])
    PROJ.hdr = HDR
    SCR = Screens(p, cells, G, HUD.MV["DIFF"])
    AUTO = Automap(p, cells, G, V)
    INTER = Intermission(p, cells, G, V, SCR, HUD.MV["NEV"])
    INTER.hdr = HDR
    DOORS.on_exit = INTER.show
    HUD.on_restart = lambda: (DOORS.reset(), PROJ.reset())
    build.DOORS = DOORS
    build.PROJ = PROJ

    def const(cell, v): p.setc(cell, v)
    def tab(win, base, mid=True):                   # preset hi (and mid when the table is 256 aligned)
        const(win, base >> 16)
        if mid: const(win + 1, (base >> 8) & 255)

    def lk(win, mid=None, lo=None, dst=None):
        if mid is not None: p.copy(mid, win + 1)
        if lo is not None: p.copy(lo, win + 2)
        p.load(win)
        if dst is not None: p.copy(win + 3, dst)

    def if_(flag, body):
        with p.loop(flag):
            body()
            p.clr(flag)

    def ifelse(flag, a, b):
        p.copy(flag, V["T1"]); p.setc(V["EL"], 1)
        with p.loop(V["T1"]):
            a(); p.clr(V["EL"]); p.clr(V["T1"])
        with p.loop(V["EL"]):
            b(); p.clr(V["EL"])

    def add16(dl, dh, sl, sh):
        lk(W["ADDW"], dl, sl)
        lk(W["CARW"], dl, sl)
        p.copy(W["ADDW"] + 3, dl)
        lk(W["ADDW"], dh, sh)
        p.copy(W["ADDW"] + 3, dh)
        p.move(W["CARW"] + 3, [dh])

    def add8(d, s):
        lk(W["ADDW"], d, s, d)

    # ------------------------------------------------------------------ setup
    p.note("Ray caster: setup")
    for off, val in [(0, 1), (2, 80), (4, 120), (5, PICBUF >> 16), (6, (PICBUF >> 8) & 255), (7, PICBUF & 255),
                     (9, 128), (10, PAL >> 16), (11, (PAL >> 8) & 255), (12, PAL & 255), (13, 1), (14, 2)]:
        const(CTRL + off, val)
    for nm in ("ADD", "CAR", "ADDS", "MULHI", "LT", "EQ"):
        win = {"ADD": "ADDW", "CAR": "CARW", "ADDS": "ADDSW", "MULHI": "MULW", "LT": "LTW", "EQ": "EQW"}[nm]
        const(W[win], R[nm] >> 16)
    const(W["MAPW"], R["MAPT2"] >> 16); const(W["MAPBW"], G["act"]["MAPB"] >> 16); const(W["MAPLW"], R["MAPL2"] >> 16)
    const(W["HTW"], R["HT"] >> 16)
    tab(W["MKW"], R["MASK3"]); tab(W["GFW"], R["GFIX"])
    tab(W["UTFW"], R["UT"]); tab(W["UTCW"], R["UT"])
    const(W["LTABW"], R["LTAB"] >> 16)
    tab(W["NEGOLW"], R["NEGOL"]); tab(W["NEGOHW"], R["NEGOH"])
    for k, nm in enumerate(pa_names):
        const(PAW[nm], R["PA"] >> 16); const(PAW[nm] + 1, k * 4)
    for nm in t0_names:
        const(T0W[nm], R[nm] >> 16)
    const(W["CHI_W"], R["COLHI2"] >> 16); const(W["CMID_W"], R["COLMID2"] >> 16)
    tab(W["CLASS_W"], R["CLASS2"])
    const(W["VT"], G["vt"] >> 16)
    for nm, key in (("ROWTOP", "ROWTOP3"), ("K0", "K03"), ("NPIX", "NPIX3")):
        const(W[nm], F[key] >> 16)                  # mid byte = the pitch, set every frame
    for nm, key in (("COLLO", "collo"), ("COLMIDT", "colmidt")):
        tab(W[nm], G[key])
    const(W["CM"], CMAP >> 16)
    const(W["ST"], PICBUF >> 16)
    const(V["CEILC"], CEIL_IDX); const(V["FLOORC"], FLOOR_IDX)
    for nm, v in (("TURNL", TURN), ("TURNH", 0), ("TURNRL", (-TURN) & 255), ("TURNRH", 255)):
        const(V[nm], v)
    const(V["FOREVER"], 1)
    const(V["C127"], 127)
    const(V["MGPL"], 51); const(V["MGPH"], 0); const(V["MGNL"], (-51) & 255); const(V["MGNH"], 255)
    for k, nm in enumerate(("MVXLW", "MVXHW", "MVYLW", "MVYHW")):
        const(W[nm], R["MV"] >> 16); const(W[nm] + 1, k * 4)
    tab(W["MNLW"], R["MNL"]); tab(W["MNHW"], R["MNH"])
    tab(W["DPW"], DEPTH)
    const(W["NSW"], F["NEWSI"] >> 16)
    for nm, key in (("WHZ", "HZ"), ("WHM", "HM1"), ("WN1", "NMIN"), ("WN2", "NREST"), ("WFL", "FLONG")):
        tab(W[nm], F[key])
    const(V["SI"], F["SMAX"])
    const(W["ZHW"], F["ZRH"] >> 16); const(W["ZLW"], F["ZRL"] >> 16)
    for nm, key in (("QAX", "QA"), ("QBX", "QB"), ("QAY", "QA"), ("QBY", "QB")):
        const(W[nm], F[key] >> 16)
    for nm in ("SUX", "SUY"):
        const(W[nm], R["ADD"] >> 16)
    const(W["LKW"], R["LTAB"] >> 16)
    const(W["FFW"], F["FLTF"] >> 16); const(W["FCW"], F["FLTC"] >> 16)
    const(W["CMF"], CMAP >> 16); const(W["CMC"], CMAP >> 16)
    const(W["STC"], PICBUF >> 16)
    for k, nm in enumerate(("DCX", "DCY")):
        const(DCW[nm], F["DC"] >> 16); const(DCW[nm] + 1, ((F["DC"] >> 8) & 255) + 4 * k)
    HDR.setup()
    for nm, idx in (("PXH", H_PXH), ("PXL", H_PXL), ("PYH", H_PYH), ("PYL", H_PYL), ("VAH", H_VAH), ("VAL", H_VAL)):
        HDR.read(idx, V[nm])                        # the start of the level comes from the level header
    SP.setup()
    HUD.setup()
    DOORS.setup()
    PROJ.setup()
    SCR.setup()
    AUTO.setup()
    INTER.setup()
    SCR.run(HUD)
    const(V["C40"], 40)

    # ------------------------------------------------------------------ frame loop
    with p.loop(V["FOREVER"]):
        p.note("A new level was loaded by the runtime (cell 12313): start it")
        p.clr(V["NEWL"]); p.move(12313, [V["NEWL"]])
        if_(V["NEWL"], lambda: HUD.restart(keep_stats=True))
        p.note("Mouse turns")
        p.clr(V["MDX"]); p.move(12308, [V["MDX"]])
        lk(W["MNLW"], None, V["MDX"]); lk(W["MNHW"], None, V["MDX"])
        add16(V["VAL"], V["VAH"], W["MNLW"] + 3, W["MNHW"] + 3)
        p.copy(V["VAH"], W["MKW"] + 2); p.load(W["MKW"]); p.copy(W["MKW"] + 3, V["VAH"])

        p.note("Mouse looks up and down")
        p.clr(V["MDY"]); p.move(12309, [V["MDY"]])
        lk(W["NSW"], V["MDY"], V["SI"], V["SI"])

        p.note("Walk: W forward, S backward, with a margin to the walls, sliding along them")
        p.move(12289, [V["MOVE"]]); p.move(12290, [V["KEYD"], V["MOVE"]])
        p.move(12291, [V["KEYL"], V["MOVE2"]]); p.move(12292, [V["MOVE2"]])
        HUD.input()

        def walk(adjust):
            p.copy(V["VAL"], V["AL2"]); p.copy(V["VAH"], V["AH2"])
            adjust()
            p.copy(V["AH2"], W["MKW"] + 2); p.load(W["MKW"]); p.copy(W["MKW"] + 3, V["AH2"])
            mvw = ("MVXLW", "MVXHW", "MVYLW", "MVYHW")
            for nm in mvw:
                p.copy(V["AL2"], W[nm] + 2)
            p.copy(V["AH2"], V["TA"])
            with p.loop(V["TA"]):
                p.sub(V["TA"])
                for nm in mvw: p.add(W[nm] + 1)
            for nm in mvw: p.load(W[nm])
            p.copy(V["AH2"], V["TA"])
            with p.loop(V["TA"]):
                p.sub(V["TA"])
                for nm in mvw: p.sub(W[nm] + 1)

            def axis(ph, pl, mvl, mvh, check):
                p.copy(pl, V["NXL"]); p.copy(ph, V["NXH"])
                add16(V["NXL"], V["NXH"], W[mvl] + 3, W[mvh] + 3)
                lk(W["LTW"], V["C127"], W[mvh] + 3, V["NEG"])
                p.copy(V["NXL"], V["QL"]); p.copy(V["NXH"], V["QH"])
                ifelse(V["NEG"], lambda: add16(V["QL"], V["QH"], V["MGNL"], V["MGNH"]),
                       lambda: add16(V["QL"], V["QH"], V["MGPL"], V["MGPH"]))
                check()
                def commit():
                    p.copy(V["NXL"], pl); p.copy(V["NXH"], ph)
                ifelse(V["TV"], lambda: None, commit)

            axis(V["PXH"], V["PXL"], "MVXLW", "MVXHW", lambda: lk(W["MAPBW"], V["PYH"], V["QH"], V["TV"]))
            axis(V["PYH"], V["PYL"], "MVYLW", "MVYHW", lambda: lk(W["MAPBW"], V["QH"], V["PXH"], V["TV"]))

        def forward_angle():                 # W: facing, S: facing + 180 degrees
            if_(V["KEYD"], lambda: p.setc(V["AH2"], 2))

        def strafe_angle():                  # A (left): facing + 90 degrees, D (right): facing - 90 degrees
            p.setc(V["AH2"], 3)
            p.copy(V["KEYL"], V["T2"])
            if_(V["T2"], lambda: p.setc(V["AH2"], 2))
            p.clr(V["KEYL"])
        if_(V["MOVE"], lambda: walk(forward_angle))
        if_(V["MOVE2"], lambda: walk(strafe_angle))

        p.note("Per frame: horizon, rows above and below it, light of the player's cell")
        for nm, win in (("HZ", "WHZ"), ("HM1", "WHM"), ("N1", "WN1"), ("N2", "WN2"), ("FLG", "WFL")):
            lk(W[win], None, V["SI"], V[nm])
        for nm in ("ROWTOP", "K0", "NPIX"):
            p.copy(V["SI"], W[nm] + 1)
        lk(W["MAPLW"], V["PYH"], V["PXH"], V["LVP"]); p.copy(V["LVP"], W["LKW"] + 2)
        p.copy(V["PXL"], W["SUX"] + 2); p.copy(V["PYL"], W["SUY"] + 2)

        p.clr(V["COL"])
        p.setc(V["CNT"], 80)
        with p.loop(V["CNT"]):
            p.sub(V["CNT"])
            p.note("Ray angle")
            p.copy(V["COL"], W["NEGOLW"] + 2); p.copy(V["COL"], W["NEGOHW"] + 2)
            p.load(W["NEGOLW"]); p.load(W["NEGOHW"])
            p.copy(V["VAL"], V["AL"]); p.copy(V["VAH"], V["AH"])
            add16(V["AL"], V["AH"], W["NEGOLW"] + 3, W["NEGOHW"] + 3)
            p.copy(V["AH"], W["MKW"] + 2); p.load(W["MKW"]); p.copy(W["MKW"] + 3, V["AH"])

            p.note("Per angle tables and first grid lines")
            for nm in pa_names:
                p.copy(V["AL"], PAW[nm] + 2)
            for nm in ("DCX", "DCY"):
                p.copy(V["AL"], DCW[nm] + 2)
            for nm in t0_names:
                p.copy(V["AL"], T0W[nm] + 1)
            for nm in ("T0XL", "T0XH", "D0YL", "D0YH"):
                p.copy(V["PXL"], T0W[nm] + 2)
            for nm in ("T0YL", "T0YH", "D0XL", "D0XH"):
                p.copy(V["PYL"], T0W[nm] + 2)
            p.copy(V["AH"], V["TA"])
            with p.loop(V["TA"]):
                p.sub(V["TA"])
                for nm in pa_names: p.add(PAW[nm] + 1)
                for nm in t0_names: p.add(T0W[nm])
                for nm in DCW: p.add(DCW[nm] + 1)
            for nm in pa_names:
                p.load(PAW[nm]); p.copy(PAW[nm] + 3, V[nm])
            for nm in t0_names:
                p.load(T0W[nm])
            for nm in DCW:
                p.load(DCW[nm])
            p.copy(DCW["DCX"] + 3, W["QAX"] + 2); p.copy(DCW["DCX"] + 3, W["QBX"] + 2)
            p.copy(DCW["DCY"] + 3, W["QAY"] + 2); p.copy(DCW["DCY"] + 3, W["QBY"] + 2)
            p.copy(V["AH"], V["TA"])
            with p.loop(V["TA"]):
                p.sub(V["TA"])
                for nm in pa_names: p.sub(PAW[nm] + 1)
                for nm in t0_names: p.sub(T0W[nm])
                for nm in DCW: p.sub(DCW[nm] + 1)
            # texture position at the first crossings
            p.copy(T0W["T0XL"] + 3, V["TXL"]); p.copy(T0W["T0XH"] + 3, V["TXH"])
            p.copy(T0W["T0YL"] + 3, V["TYL"]); p.copy(T0W["T0YH"] + 3, V["TYH"])
            p.copy(V["PYL"], V["WYL"]); p.copy(V["PYH"], V["WYH"])
            add16(V["WYL"], V["WYH"], T0W["D0YL"] + 3, T0W["D0YH"] + 3)
            p.copy(V["PXL"], V["WXL"]); p.copy(V["PXH"], V["WXH"])
            add16(V["WXL"], V["WXH"], T0W["D0XL"] + 3, T0W["D0XH"] + 3)
            p.copy(V["PXH"], V["MX"]); p.copy(V["PYH"], V["MY"])
            p.clr(V["STX"]); p.setc(V["STX"], 1); p.copy(V["SGX"], V["T2"])
            if_(V["T2"], lambda: p.setc(V["STX"], 254))
            p.clr(V["STY"]); p.setc(V["STY"], 1); p.copy(V["SGY"], V["T2"])
            if_(V["T2"], lambda: p.setc(V["STY"], 254))

            p.note("Grid walk")
            p.setc(V["GO"], 1)

            def xstep():
                p.copy(V["TXL"], V["THL"]); p.copy(V["TXH"], V["THH"])
                p.copy(V["WYL"], V["UWL"]); p.copy(V["WYH"], V["UWH"])
                p.copy(V["SGX"], V["FLIP"]); p.clr(V["SIDE"])
                add16(V["TXL"], V["TXH"], V["DXL"], V["DXH"])
                add16(V["WYL"], V["WYH"], V["WYSL"], V["WYSH"])
                add8(V["MX"], V["STX"])

            def ystep():
                p.copy(V["TYL"], V["THL"]); p.copy(V["TYH"], V["THH"])
                p.copy(V["WXL"], V["UWL"]); p.copy(V["WXH"], V["UWH"])
                p.copy(V["FLY"], V["FLIP"]); p.clr(V["SIDE"]); p.add(V["SIDE"])
                add16(V["TYL"], V["TYH"], V["DYL"], V["DYH"])
                add16(V["WXL"], V["WXH"], V["WXSL"], V["WXSH"])
                add8(V["MY"], V["STY"])

            with p.loop(V["GO"]):
                lk(W["LTW"], V["TXH"], V["TYH"], V["RLT"])
                lk(W["EQW"], V["TXH"], V["TYH"], V["T2"])
                def low():
                    lk(W["LTW"], V["TXL"], V["TYL"], V["RLT"])
                if_(V["T2"], low)
                ifelse(V["RLT"], xstep, ystep)
                lk(W["MAPW"], V["MY"], V["MX"], V["TEX"])
                p.copy(V["TEX"], V["T2"])
                if_(V["T2"], lambda: p.clr(V["GO"]))

            p.note("Remember what the middle column looks at: Use works on it")
            lk(W["EQW"], V["COL"], V["C40"], V["T2"])
            if_(V["T2"], lambda: (p.copy(V["MX"], V["HITX"]), p.copy(V["MY"], V["HITY"]),
                                  p.copy(V["THH"], V["HITH"]), p.copy(V["THL"], V["HITL"])))

            p.note("Wall height, texture column, light")
            lk(W["HTW"], V["THH"], V["THL"], V["HP0"])
            lk(W["GFW"], None, V["COL"], V["T1"])
            lk(W["MULW"], V["HP0"], V["T1"])
            lk(W["ADDSW"], V["HP0"], W["MULW"] + 3, V["HP"])
            p.copy(V["COL"], W["DPW"] + 2); p.copy(V["HP"], W["DPW"] + 3); p.store(W["DPW"])
            p.copy(V["FLIP"], W["UTFW"] + 1); p.setc(W["UTFW"] + 1, (R["UT"] >> 8) & 255)
            lk(W["UTFW"], None, V["UWL"], V["U1"])
            p.copy(V["FLIP"], W["UTCW"] + 1); p.setc(W["UTCW"] + 1, ((R["UT"] >> 8) & 255) + 2)
            lk(W["UTCW"], None, V["UWH"], V["U2"])
            lk(W["ADDW"], V["U1"], V["U2"], V["U"])
            lk(W["MAPLW"], V["MY"], V["MX"], V["LV0"])
            p.copy(V["LV0"], V["LVS"]); p.copy(V["SIDE"], V["T2"])
            with p.loop(V["T2"]):
                p.sub(V["T2"]); p.add(V["LVS"], 2)
            lk(W["LTABW"], V["HP"], V["LVS"], V["LV"])
            p.copy(V["TEX"], V["TI"])

            p.note("Column parameters")
            lk(W["CHI_W"], V["TI"], V["U"], V["CHI"]); lk(W["CMID_W"], V["TI"], V["U"], V["CMID"])
            lk(W["CLASS_W"], None, V["TI"], V["CLASS"])
            lk(W["ROWTOP"], None, V["HP"], V["ROW0"]); lk(W["K0"], None, V["HP"], V["TMP"])
            lk(W["NPIX"], None, V["HP"], V["N"])
            lk(W["COLLO"], None, V["COL"], V["DLO"]); lk(W["COLMIDT"], None, V["COL"], W["ST"] + 1)

            p.note("Floor and ceiling: row by row away from the horizon, the world position of the pixel picks the texel")
            lk(W["ADDW"], V["DLO"], V["HZ"]); p.copy(W["ADDW"] + 3, W["ST"] + 2)
            lk(W["ADDW"], V["DLO"], V["HM1"]); p.copy(W["ADDW"] + 3, W["STC"] + 2)
            p.copy(W["ST"] + 1, W["STC"] + 1)
            p.copy(V["COL"], W["ZHW"] + 1); p.copy(V["COL"], W["ZLW"] + 1)
            p.clr(V["KK"]); p.clr(V["HPK"]); p.add(V["HPK"])

            def rows(fl, ce):
                p.copy(V["KK"], W["ZHW"] + 2); p.load(W["ZHW"])
                p.copy(V["KK"], W["ZLW"] + 2); p.load(W["ZLW"])
                for ax, su in (("X", "SUX"), ("Y", "SUY")):
                    p.copy(W["ZHW"] + 3, W["QA" + ax] + 1); p.load(W["QA" + ax])
                    p.copy(W["ZLW"] + 3, W["QB" + ax] + 1); p.load(W["QB" + ax])
                    p.copy(W["QA" + ax] + 3, W["ADDW"] + 1); p.copy(W["QB" + ax] + 3, W["ADDW"] + 2); p.load(W["ADDW"])
                    p.copy(W["ADDW"] + 3, W[su] + 1); p.load(W[su])
                p.copy(V["HPK"], W["LKW"] + 1); p.load(W["LKW"])
                for on, ff, cm, st, step in ((fl, "FFW", "CMF", "ST", p.add), (ce, "FCW", "CMC", "STC", p.sub)):
                    if not on: continue
                    p.copy(W["SUX"] + 3, W[ff] + 2); p.copy(W["SUY"] + 3, W[ff] + 1); p.load(W[ff])
                    p.copy(W["LKW"] + 3, W[cm] + 1); p.copy(W[ff] + 3, W[cm] + 2); p.load(W[cm])
                    p.copy(W[cm] + 3, W[st] + 3); p.store(W[st]); step(W[st] + 2)
                p.add(V["KK"]); p.add(V["HPK"], 2)

            p.copy(V["N1"], V["CA"])
            with p.loop(V["CA"]):
                p.sub(V["CA"]); rows(True, True)

            def rest(fl, ce):
                def f():
                    p.copy(V["N2"], V["CA"])
                    with p.loop(V["CA"]):
                        p.sub(V["CA"]); rows(fl, ce)
                return f
            ifelse(V["FLG"], rest(True, False), rest(False, True))

            p.note("Set up the wall pixels")
            p.copy(V["DLO"], W["ST"] + 2)
            p.move(V["ROW0"], [W["ST"] + 2])
            p.clr(W["VT"]); p.setc(W["VT"], G["vt"] >> 16); p.move(V["CLASS"], [W["VT"]])
            p.copy(V["HP"], W["VT"] + 1)
            p.copy(V["TMP"], W["VT"] + 2)
            p.copy(V["CHI"], W["TEXEL"]); p.copy(V["CMID"], W["TEXEL"] + 1)
            p.clr(W["CM"] + 1); p.move(V["LV"], [W["CM"] + 1])

            p.note("Pixel loop")
            with p.loop(V["N"]):
                p.sub(V["N"])
                p.load(W["VT"])
                p.copy(W["VT"] + 3, W["TEXEL"] + 2)
                p.load(W["TEXEL"])
                p.copy(W["TEXEL"] + 3, W["CM"] + 2)
                p.load(W["CM"])
                p.copy(W["CM"] + 3, W["ST"] + 3)
                p.store(W["ST"])
                p.add(W["ST"] + 2); p.add(W["VT"] + 2)
            p.note("Next column")
            p.add(V["COL"])
        INTER.tick()
        HUD.move()
        PROJ.update()
        DOORS.update()
        SP.project()
        HUD.logic()
        SP.draw()
        HUD.draw()
        AUTO.update()
        p.out.append("#")
    return finish(p)


if __name__ == "__main__":
    text = build()
    open("game.bf", "w").write(text)
    json.dump({**build.V, **{"door_" + k: v for k, v in build.DOORS.V.items()}, **{"L_" + k: v for k, v in build.HUD.LV.items()},
               **{"M_" + k: v for k, v in build.HUD.MV.items()}, **{"P_" + k: v for k, v in build.PROJ.V.items()}},
              open("game.vars.json", "w"))
    print("wrote game.bf,", len(text) // 1024, "KB")
