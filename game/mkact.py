#!/usr/bin/env python3
"""mkact.py: adds shooting, pickups and animated enemies to hud.dat / hud.json and writes act.dat / act.json.

    python3 mkact.py doom1.wad hud act

State lives in the tape (work area): per thing i = 1..N
    XS[i]  animation state of an enemy:  0..31 standing (frame A, then B), 32..47 pain, 48..79 attack (E, F),
           80..129 dying, 130.. corpse
    HP[i]  hit points (zombieman 20, imp 60, shotgunner 30, demon 150)
    THSP[i] the sprite shown (rewritten every frame from XS); the blank sprite hides a picked up item
Tables:
  KD[sprite]            enemy kind (1 zombieman, 2 imp, 3 shotgunner, 4 demon) of every sprite frame, 0 for the rest
  FR[kind][x]           sprite shown in state x            NX[x]  next state
  EFX[sprite]           item effect 1..12                  NH, NA, NR, NS, NWS, NWC [effect][value]
  SSUB[a][b]            max(0, a - b)                      DA, DHL [damage][armor]  armor left, health lost
  DMGK, STEPK, NSTEPK, STOPK, ATKR, RDYK, ASTK [kind]  damage, step, stop distance, attack range, ready state, attack start
  MAPB                  what stops walkers (map, decorations, living enemies)
  LERP[k][n]            n * k // 5, for the line of sight
  weapon tables         see below"""
import json, math, struct, sys
import mkassets as A
import mkscreens
from level_blocks import HDR, header_bytes
from sounds import KIND_SOUNDS, EFFECT_SOUND, ID

PICH = 120
NCOL = 80
LISTI, XSB, HPB, AWB = 0x3F400, 0x3F500, 0x3F600, 0x3F700
# per kind: prefix, number, frames (A1 only for kinds that have no sprite on the map), hp, damage, step per frame in 1/256 cell,
# stop distance in cells, attack range in cells, "ready" state (idle states from this one on may start an attack),
# state an attack starts in (the hit comes at state 63: the later the start, the quicker the attack), extra ones placed
KINDS = [dict(pf="POSS", ek=1, fl=["B1", "E1", "F1", "G1", "H0", "I0", "J0", "K0", "L0"], hp=20, dmg=5, step=8, stop=5, rng=6, rdy=31, ast=54, extra=10),
         dict(pf="TROO", ek=2, fl=["B1", "E1", "F1", "H1", "I0", "J0", "K0", "L0", "M0"], hp=60, dmg=6, step=10, stop=3, rng=16, rdy=20, ast=58, extra=8),
         dict(pf="SPOS", ek=3, fl=["A1", "B1", "E1", "F1", "G1", "H0", "I0", "J0", "K0", "L0"], hp=30, dmg=12, step=8, stop=5, rng=6, rdy=31, ast=48, extra=8),
         dict(pf="SARG", ek=4, fl=["A1", "B1", "E1", "F1", "H1", "I0", "J0", "K0", "M0", "N0"], hp=150, dmg=12, step=18, stop=1, rng=1, rdy=31, ast=60, extra=6),
         # the Baron of Hell (E1M8): Doom's 1000 hit points do not fit in a byte, so it has 250 and the same fireball
         dict(pf="BOSS", ek=6, fl=["B1", "E1", "F1", "H1", "I0", "J0", "K0", "L0", "O0"], hp=250, dmg=20, step=10, stop=3, rng=16, rdy=20, ast=58, extra=0)]
# projectiles: the imp's fireball is one object (a "thing" at the end of the list, see proj_blocks.py). States of the object:
# 0 idle, 2..13 exploding (BAL1C0, D0, E0 four ticks each), 20..31 flying (BAL1A0 for 6 ticks, BAL1B0 for 6 ticks);
# the Baron's green one is the same at 36..47 and 50..61
PROJ_FRAMES = ["BAL1A0", "BAL1B0", "BAL1C0", "BAL1D0", "BAL1E0", "BAL7A1A5", "BAL7B1B5", "BAL7C0", "BAL7D0", "BAL7E0",
               "MISLA1", "MISLB0", "MISLC0", "MISLD0"]
PROJ_Z = 32                                           # projectiles are spawned 32 units above the floor, like Doom
MELEE_REACH = 4                                       # the fist and the chainsaw hit things within 2 cells (half cells)
FIRE_SPEED = 14                                       # 1/256 cell per tick along the longer axis
BLOCKING = ("BAR1", "COLU", "ELEC", "CBRA")          # decorations that stop walkers
MAXHPS = 255                                          # sprite height scale limit (255: none; a lower cap made sprites vanish in front of near walls)
EFFECTS = {"BON1": 1, "BON2": 2, "STIM": 3, "MEDI": 4, "CLIP": 5, "SHOT": 11, "MGUN": 12, "AMMO": 6,
           "LAUN": 16, "CSAW": 17, "ROCK": 18, "BROK": 19,
           "SHEL": 7, "SBOX": 8, "ARM1": 9, "ARM2": 10,
           "BKEY": 13, "BSKU": 13, "YKEY": 14, "YSKU": 14, "RKEY": 15, "RSKU": 15}   # keys: blue, yellow, red
HEALTH0, ARMOR0, AMMO0 = 100, 0, 50
# difficulty 0..3 is chosen when the game starts: extra enemies that stay, and the share of the damage you take
EXTRA_COUNT = {0: 0, 1: 8, 2: 16, 3: 32}
DAMAGE_SCALE = {0: 0.0, 1: 0.5, 2: 1.0, 3: 1.0}


def build(wad, prefix_in, prefix_out):
    import random
    G = json.load(open(prefix_in + ".json"))
    dat = open(prefix_in + ".dat", "rb").read()
    tape = bytearray(1 << 24)
    pos, recs = 4, []
    while pos < len(dat):
        a, l = struct.unpack_from(">II", dat, pos); pos += 8
        assert not (a < 0x40000 and a + l > 0x3F400), "the low work area is in use"
        tape[a:a + l] = dat[pos:pos + l]; recs.append((a, bytes(dat[pos:pos + l]))); pos += l
    S = dict(G["spr"]); ids = G["spr_ids"]
    top = (G["hud_end"] + 65535) & ~65535
    Z = {}

    def place(name, blob, al=256):
        nonlocal top
        top = (top + al - 1) & ~(al - 1)
        Z[name] = top
        recs.append((top, bytes(blob)))
        top += len(blob)

    # ---- new sprites
    chi = bytearray(tape[S["SCOLHI"]: S["SCOLHI"] + 65536]); cmid = bytearray(tape[S["SCOLMID"]: S["SCOLMID"] + 65536])
    stw = bytearray(tape[S["STW"]: S["STW"] + 256]); sth = bytearray(tape[S["STH"]: S["STH"] + 256])
    BLANK = max(ids.values()) + 1
    stw[BLANK] = 0; sth[BLANK] = 1
    nxt_id = BLANK + 1
    frame_id = {}
    cbase = (top + 255) & ~255
    cdata = bytearray()
    pack_names = [K["pf"] + f for K in KINDS for f in K["fl"]] + list(PROJ_FRAMES)
    for name in pack_names:
        e = G["sprites"][name]
        w, h = e["w"], e["h"]
        # sprites stand on the floor: transparent rows below lift a projectile to where Doom draws it
        lift = max(0, PROJ_Z - (h - e["top"])) if name in PROJ_FRAMES else 0
        assert w < 256 and h + lift < 256
        sid = nxt_id; nxt_id += 1; frame_id[name] = sid
        stw[sid], sth[sid] = w, h + lift
        pix = tape[e["addr"]: e["addr"] + w * h]
        pages = []
        for u in range(w):
            pages.append((cbase + len(cdata)) >> 8)
            cdata += bytes(pix[y * w + u] for y in range(h)) + b"\xff" * (256 - h)
            assert len(cdata) % 256 == 0
        for u in range(256):
            pg = pages[min(u, len(pages) - 1)]
            chi[sid * 256 + u], cmid[sid * 256 + u] = pg >> 8, pg & 255
    assert nxt_id < 255
    place("SPRMORE", cdata); assert Z["SPRMORE"] == cbase
    for nm, blob in (("SCOLHI", chi), ("SCOLMID", cmid), ("STW", stw), ("STH", sth)):
        recs.append((S[nm], bytes(blob)))                 # overlays the old tables
    Z["BLANK"] = BLANK

    # ---- per kind tables, enemy animation
    kd = bytearray(256); fr = bytearray(65536)
    dmgk, stepk, nstepk, stopk, atkr, rdyk, astk = (bytearray(256) for _ in range(7))
    base_id = {}
    for K in KINDS:
        pf, ek, fl = K["pf"], K["ek"], K["fl"]
        if pf in ids:                               # the map has this monster: its standing sprite is already in the pool
            a1 = ids[pf]; rest = [f for f in fl if f != "A1"]
        else:
            a1 = frame_id[pf + fl[0]]; rest = fl[1:]
        base_id[pf] = a1
        kd[a1] = ek
        for f in fl: kd[frame_id[pf + f]] = ek
        b1, e1, f1, pain, d0, d1, d2, d3, d4 = (frame_id[pf + f] for f in rest)
        for x in range(256):
            if x < 16: s = a1
            elif x < 32: s = b1
            elif x < 48: s = pain
            elif x < 64: s = e1
            elif x < 80: s = f1
            elif x < 90: s = d0
            elif x < 100: s = d1
            elif x < 110: s = d2
            elif x < 120: s = d3
            else: s = d4
            fr[ek * 256 + x] = s
        dmgk[ek], stepk[ek], nstepk[ek], stopk[ek] = K["dmg"], K["step"], 256 - K["step"], K["stop"]
        atkr[ek], rdyk[ek], astk[ek] = K["rng"], K["rdy"], K["ast"]
    dmgk[5], dmgk[7], dmgk[8], dmgk[9], dmgk[10] = 12, 30, 30, 20, 10   # fireballs, rocket splash (full, near, far)
    _unused = (12, 30)                       # what the imp's and the baron's fireballs do
    place("KD", kd); place("FR", fr, 65536)
    nx = bytearray(256)
    for x in range(256):
        nx[x] = {31: 0, 47: 0, 79: 0, 129: 130, 255: 255}.get(x, x + 1 if x < 130 else x)
    place("NX", nx)
    place("DMGK", dmgk); place("STEPK", stepk); place("NSTEPK", nstepk); place("STOPK", stopk)
    place("ATKR", atkr); place("RDYK", rdyk); place("ASTK", astk)

    # ---- items: effects 1 health+1, 2 armor+1, 3 stimpack, 4 medikit, 5 clip, 6 box of bullets, 7 shells, 8 box of shells,
    #      9 green armor, 10 blue armor, 11 shotgun, 12 chaingun
    efx = bytearray(256)
    for pf, e in EFFECTS.items():
        if pf in ids: efx[ids[pf]] = e              # only the sprites this map has
    place("EFX", efx)
    names = ("NH", "NA", "NR", "NS", "NWS", "NWC", "NKB", "NKY", "NKR", "NRK", "NWR", "NWZ")
    tb = {n: bytearray(8192) for n in names}
    for e in range(32):
        for v in range(256):
            tb["NH"][e * 256 + v] = {1: min(200, v + 1), 3: max(v, min(100, v + 10)), 4: max(v, min(100, v + 25))}.get(e, v)
            tb["NA"][e * 256 + v] = min(200, v + {5: 10, 6: 50, 12: 20}.get(e, 0))
            tb["NR"][e * 256 + v] = {2: min(200, v + 1), 9: max(v, 100), 10: 200}.get(e, v)
            tb["NS"][e * 256 + v] = min(50, v + {7: 4, 8: 20, 11: 8}.get(e, 0))
            tb["NRK"][e * 256 + v] = min(50, v + {16: 2, 18: 1, 19: 5}.get(e, 0))
            for nm, ef in (("NWS", 11), ("NWC", 12), ("NKB", 13), ("NKY", 14), ("NKR", 15), ("NWR", 16), ("NWZ", 17)):
                tb[nm][e * 256 + v] = 1 if e == ef else v
    for nm in names: place(nm, tb[nm], 8192)

    # ---- sounds: per monster kind (sight, attack, pain, death) and per item effect
    for nm, key in (("SNDSIGHT", "sight"), ("SNDATTACK", "attack"), ("SNDPAIN", "pain"), ("SNDDEATH", "death")):
        place(nm, bytes(KIND_SOUNDS[key]).ljust(256, b"\0"))
    place("EFXSND", bytes(EFFECT_SOUND).ljust(256, b"\0"))

    # ---- damage
    ss, da, dhl = bytearray(65536), bytearray(65536), bytearray(65536)
    for a in range(256):
        for b in range(256):
            ss[a * 256 + b] = max(0, a - b)
    for d in range(32):
        for ar in range(256):
            ab = min(ar, d // 2)
            da[d * 256 + ar], dhl[d * 256 + ar] = ar - ab, d - ab
    place("SSUB", ss, 65536); place("DA", da, 65536); place("DHL", dhl, 65536)

    # ---- more enemies: free cells of the level that can be reached from the start
    mapt = bytearray(tape[G["ray"]["MAPT2"]: G["ray"]["MAPT2"] + 65536])
    for d in G["doors"]:                            # closed doors do not cut the level in two for the placement
        for cx, cy in d["cells"]: mapt[cy * 256 + cx] = 0
    sx, sy = int(G["start"][0]), int(G["start"][1])
    seen = {(sx, sy)}; todo = [(sx, sy)]
    while todo:
        x, y = todo.pop()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            q = (x + dx, y + dy)
            if q not in seen and 0 < q[0] < 255 and 0 < q[1] < 255 and mapt[q[1] * 256 + q[0]] == 0:
                seen.add(q); todo.append(q)
    free = sorted(c for c in seen if all(mapt[(c[1] + j) * 256 + c[0] + i] == 0 for i in (-1, 0, 1) for j in (-1, 0, 1)))
    rnd = random.Random(1234)
    rnd.shuffle(free)
    picked = []
    wanted = [K["pf"] for K in KINDS for _ in range(K["extra"])]
    rnd.shuffle(wanted)
    old = [(S["THXH"], S["THXL"], S["THYH"], S["THYL"])]
    n_old = S["NTHINGS"]
    thx = {k: bytearray(tape[S[k]: S[k] + 256]) for k in ("THXH", "THXL", "THYH", "THYL", "THSP")}
    cur = n_old
    for pf in wanted:
        for c in free:
            if (c[0] - sx) ** 2 + (c[1] - sy) ** 2 >= 64 and all((c[0] - d[0]) ** 2 + (c[1] - d[1]) ** 2 >= 36 for d in picked):
                picked.append(c); break
        else:
            raise SystemExit("not enough room for the enemies")
        cur += 1
        px = c[0] * 256 + 64 + rnd.randrange(128); py = c[1] * 256 + 64 + rnd.randrange(128)
        thx["THXH"][cur], thx["THXL"][cur] = px >> 8, px & 255
        thx["THYH"][cur], thx["THYL"][cur] = py >> 8, py & 255
        thx["THSP"][cur] = base_id[pf]
    N = cur
    NSLOT = 4                                       # (proj_blocks.NSLOT)
    assert N + NSLOT < 255
    SLOT = N + 1                                    # the projectiles: the last NSLOT things, hidden (blank sprite) while idle
    for sl in range(SLOT, SLOT + NSLOT):
        for k in ("THXH", "THXL", "THYH", "THYL"): thx[k][sl] = 1
        thx["THSP"][sl] = BLANK
    LAST = SLOT + NSLOT - 1
    for k, blob in thx.items(): recs.append((S[k], bytes(blob)))
    S["NTHINGS"] = LAST
    xs, hp, enl = bytearray(256), bytearray(256), bytearray(256)
    hpk = {K["ek"]: K["hp"] for K in KINDS}
    ne = 0
    for i in range(1, N + 1):
        k = kd[thx["THSP"][i]]
        if k:
            xs[i] = (i * 7) & 31; hp[i] = hpk[k]; ne += 1; enl[ne] = i
    Z["NE"] = ne; Z["N"] = LAST
    recs.append((XSB, bytes(xs))); recs.append((HPB, bytes(hp))); recs.append((AWB, bytes(256)))
    place("ENL", enl)
    base = sum(1 for i in range(1, n_old + 1) if kd[thx["THSP"][i]])
    nevt, hft = bytearray(256), bytearray(256)
    for d_, ex in EXTRA_COUNT.items():
        ex = min(ex, N - n_old)
        nevt[d_], hft[d_] = base + ex, n_old + 1 + ex
    place("NEVT", nevt); place("HFT", hft)
    dmgs = bytearray(1024)
    for d_ in range(4):
        for v in range(256): dmgs[d_ * 256 + v] = int(v * DAMAGE_SCALE[d_])
    place("DMGS", dmgs, 1024)
    recs.append((12300, b"DIFQ"))                      # tells the runtime to ask for the difficulty
    for k in ("THXH", "THXL", "THYH", "THYL", "THSP"): place("BK" + k, thx[k])
    place("BKXS", xs); place("BKHP", hp)
    sxx, syy, saa = G["start"]
    Z["start"] = [int(sxx * 256), int(syy * 256), saa]

    # ---- what stops walkers: the map, blocking decorations (1) and living enemies (255, kept up to date by the program)
    mapb = bytearray(mapt)
    for d in G["doors"]:                            # a closed door stops walkers like a wall
        for cx, cy in d["cells"]: mapb[cy * 256 + cx] = d["tex"]
    block_ids = {ids[n] for n in BLOCKING if n in ids}
    for i in range(1, n_old + 1):
        if thx["THSP"][i] in block_ids:
            mapb[thx["THYH"][i] * 256 + thx["THXH"][i]] = 1
    for i in range(1, N + 1):
        if kd[thx["THSP"][i]]:
            mapb[thx["THYH"][i] * 256 + thx["THXH"][i]] = 255
    place("MAPB", mapb, 65536)

    # ---- the fireball: sprite per state, next state, flying?, and the velocity of each axis from the two distances
    # (in half cells): v_a = speed * a / max(a, b)
    # states of a projectile: 0 idle; flying 20..31 imp, 50..61 baron, 100..111 rocket; exploding 2..13 imp, 36..47 baron, 66..83 rocket
    psp, pnx, pfl, pxp, prk = (bytearray(256) for _ in range(5))
    for st in range(256): psp[st] = BLANK
    for fly, ex, ex0, fl0, n_ex, per, is_rocket in ((("BAL1A0", "BAL1B0"), ("BAL1C0", "BAL1D0", "BAL1E0"), 2, 20, 12, 4, 0),
                                                   (("BAL7A1A5", "BAL7B1B5"), ("BAL7C0", "BAL7D0", "BAL7E0"), 36, 50, 12, 4, 0),
                                                   (("MISLA1", "MISLA1"), ("MISLB0", "MISLC0", "MISLD0"), 66, 100, 18, 6, 1)):
        for st in range(ex0, ex0 + n_ex):
            psp[st] = frame_id[ex[(st - ex0) // per]]; pnx[st] = st + 1 if st < ex0 + n_ex - 1 else 0
        for st in range(fl0, fl0 + 12):
            psp[st] = frame_id[fly[0 if st < fl0 + 6 else 1]]; pnx[st] = st + 1 if st < fl0 + 11 else fl0
            pfl[st] = 1; pxp[st] = ex0; prk[st] = is_rocket
    pst, pek = bytearray(256), bytearray(256)           # per shooter kind: first state of its fireball, the kind it hurts with
    pst[2], pek[2], pst[6], pek[6] = 20, 5, 50, 7
    splk = bytearray(256); splk[0], splk[1], splk[2] = 8, 9, 10   # a rocket's splash on the player by distance in cells: kinds 8, 9, 10
    PT = dict(PSP=0, PNX=1, PFL=2, PXP=3, PST=4, PEK=5, PRK=6, SPLK=7, KD=8)
    ptab = bytearray(16 * 256)
    for nm, t in (("PSP", psp), ("PNX", pnx), ("PFL", pfl), ("PXP", pxp), ("PST", pst), ("PEK", pek), ("PRK", prk), ("SPLK", splk), ("KD", kd)):
        ptab[PT[nm] * 256: PT[nm] * 256 + 256] = t
    place("PTAB", ptab, 65536); Z["PT"] = PT
    place("PRAM", bytes(8 * 256), 65536)                # per projectile slot: state, velocity (4 bytes), kind
    prjk = bytearray(256); prjk[2] = prjk[6] = 1     # monster kinds that shoot: the imp and the baron
    place("PRJK", prjk)
    spld = bytearray(256)                               # a rocket's splash on monsters, by distance in cells
    for d_, v_ in enumerate((100, 90, 50, 20)): spld[d_] = v_
    place("SPLD", spld)
    vst = bytearray(65536)
    for a in range(256):
        for b in range(256):
            m = max(a, b)
            vst[a * 256 + b] = 0 if m == 0 else round(FIRE_SPEED * a / m)
    place("VST", vst, 65536)
    htf = bytearray(tape[S["HTF"]: S["HTF"] + 65536])
    for i in range(65536): htf[i] = min(htf[i], MAXHPS)
    recs.append((S["HTF"], bytes(htf)))                   # overlays the old table

    # ---- weapons: pistol, shotgun, chaingun
    def spr(n):
        e = G["sprites"][n]
        return e["w"], e["h"], e["left"], e["top"], list(tape[e["addr"]: e["addr"] + e["w"] * e["h"]])

    def compose(parts):
        cv = [255] * (320 * 200)
        for name in parts:
            w, h, left, tp, pix = spr(name)
            x0, y0 = 1 - left, 16 - tp
            for y in range(h):
                for x in range(w):
                    v = pix[y * w + x]
                    if v != 255 and 0 <= x0 + x < 320 and 0 <= y0 + y < 200:
                        cv[(y0 + y) * 320 + x0 + x] = v
        return cv

    def sample(cv, sc, r):
        for yy in (0.42, 1.26):
            for xx in (1, 3):
                y = int(r * 1.68 + yy)
                if y < 200:
                    v = cv[y * 320 + 4 * sc + xx]
                    if v != 255: return v
        return 255
    WEAPONS = [dict(frames=[["PISGA0"], ["PISGB0", "PISFA0"], ["PISGC0"]], seq=[(1, 7), (2, 9), (0, 9)], dmg=10, auto=0),
               dict(frames=[["SHTGA0"], ["SHTGB0", "SHTFA0"], ["SHTGB0", "SHTFB0"], ["SHTGC0"], ["SHTGD0"]],
                    seq=[(1, 4), (2, 4), (3, 8), (4, 10), (3, 8), (0, 6)], dmg=30, auto=0),
               dict(frames=[["CHGGA0"], ["CHGGA0", "CHGFA0"], ["CHGGB0", "CHGFB0"]], seq=[(1, 3), (2, 3)], dmg=10, auto=1),
               # 3 rocket launcher (no hit scan: the rocket is a projectile), 4 chainsaw, 5 fist: the last two hit what is in reach
               dict(frames=[["MISGA0"], ["MISGB0", "MISFA0"], ["MISGB0", "MISFB0"], ["MISGB0", "MISFC0"], ["MISGB0", "MISFD0"]],
                    seq=[(1, 5), (2, 5), (3, 4), (4, 4), (0, 10)], dmg=0, auto=0),
               dict(frames=[["SAWGC0"], ["SAWGA0"], ["SAWGB0"]], seq=[(1, 4), (2, 4)], dmg=10, auto=1),
               dict(frames=[["PUNGA0"], ["PUNGB0"], ["PUNGC0"], ["PUNGD0"]], seq=[(1, 3), (2, 3), (3, 5), (2, 3), (1, 4)], dmg=10, auto=0)]
    tabs = {k: bytearray() for k in ("FRMT", "R0T", "NRT", "NXTT")}
    wcn, basel, rtb, dmgw, autot, wgh = (bytearray(256) for _ in range(6))
    for w, W_ in enumerate(WEAPONS):
        xs_, ys_ = [], []
        for parts in W_["frames"]:
            for nm in parts:
                ww, hh, left, tp, _ = spr(nm)
                xs_ += [1 - left, 1 - left + ww - 1]; ys_ += [16 - tp]
        cmin, cmax = min(xs_) // 4, max(xs_) // 4
        rmin, rmax = int(min(ys_) / 1.68), 105
        WC, WR = cmax - cmin + 1, rmax - rmin + 1
        assert len(W_["frames"]) * WC <= 256 and WR < 256 and cmin >= 3 and rmin >= 3 and cmin + 3 + WC <= NCOL
        wg = bytearray(b"\xff" * 65536)
        r0, nr = [], []
        for f, parts in enumerate(W_["frames"]):
            cv = compose(parts); rows = set()
            for c in range(WC):
                for r in range(WR):
                    v = sample(cv, cmin + c, rmin + r)
                    wg[(f * WC + c) * 256 + r] = v
                    if v != 255: rows.add(r)
            r0.append(min(rows)); nr.append(max(rows) - min(rows) + 1)
        place("WG%d" % w, wg, 65536)
        wgh[w] = Z["WG%d" % w] >> 16
        wcn[w], basel[w], rtb[w], dmgw[w], autot[w] = WC, cmin - 3, rmin - 3, W_["dmg"], W_["auto"]
        seq = [f for f, n in W_["seq"] for _ in range(n)]
        frm, r0t, nrt, nxt = (bytearray(256) for _ in range(4))
        for fc in range(len(seq) + 1):
            f = seq[fc - 1] if fc else 0
            frm[fc], r0t[fc], nrt[fc] = f * WC, r0[f], nr[f]
            nxt[fc] = fc + 1 if 0 < fc < len(seq) else 0
        for k, t in zip(("FRMT", "R0T", "NRT", "NXTT"), (frm, r0t, nrt, nxt)): tabs[k] += t
    for k in tabs: place(k, tabs[k])
    ammo_kind = bytearray(256); ammo_kind[1], ammo_kind[3], ammo_kind[4], ammo_kind[5] = 1, 2, 3, 3   # 0 bullets 1 shells 2 rockets 3 none
    reach = bytearray(b"\xff" * 256); reach[4] = reach[5] = MELEE_REACH     # how far a hit scan reaches, in half cells (melee weapons: 3)
    fire_snd = bytearray(256)
    for w_, nm_ in enumerate(("PISTOL", "SHOTGUN", "PISTOL", "ROCKET", "SAW", "PUNCH")): fire_snd[w_] = ID[nm_]
    place("AMK", ammo_kind); place("MINH", reach); place("WSN", fire_snd)
    place("WCNT", wcn); place("BASEL", basel); place("RTBT", rtb); place("DMGW", dmgw); place("AUTOT", autot); place("WGHT", wgh)
    blo, bto = bytearray(256), bytearray(256)
    for ph in range(64):
        blo[ph] = 3 + round(3 * math.sin(2 * math.pi * ph / 64))
        bto[ph] = 3 - round(1.5 - 1.5 * math.cos(2 * math.pi * ph / 32))
    place("BLO", blo); place("BTO", bto)
    place("LERP", b"".join(bytes(n_ * k // 5 for n_ in range(256)) for k in range(5)), 65536)
    npc = bytearray(65536)
    for st in range(256):
        for n_ in range(256): npc[st * 256 + n_] = max(0, min(n_, 100 - st))
    place("NPC", npc, 65536)

    # ---- status bar again, without the face and the numbers, and the glyphs for health, armor and face
    data = open(wad, "rb").read()
    ls = {n: (p, s) for n, p, s in A.lumps(data)}
    patch = lambda n: A.decode_patch(data[ls[n][0]: ls[n][0] + ls[n][1]])
    bar = [0] * (320 * 32)

    def put(b, n, x, y):
        w, h, left, tp, pix = patch(n)
        x, y = x - left, y - tp
        for yy in range(h):
            for xx in range(w):
                v = pix[yy * w + xx]
                if v != 255 and 0 <= x + xx < 320 and 0 <= y + yy < 32:
                    b[(y + yy) * 320 + x + xx] = v
    put(bar, "STBAR", 0, 0); put(bar, "STTPRCNT", 90, 3); put(bar, "STARMS", 104, 0); put(bar, "STTPRCNT", 221, 3)

    def bar_sample(b, c, r):
        return b[min(31, int(1.6 * r + 0.8)) * 320 + 4 * c + 2]
    for c in range(NCOL):
        col = bytes(bar_sample(bar, c, r) for r in range(PICH - 100))
        recs.append((G["picbuf_addr"] + (c >> 1) * 256 + (c & 1) * 128 + 100, col))

    def glyphs(x0):                       # 3 slots of 14 doom pixels, 3 picture columns each
        gl = bytearray(65536)
        for p_ in range(3):
            for g in range(11):
                b = list(bar)
                if g < 10: put(b, "STTNUM%d" % g, x0 + 14 * p_, 3)
                for c in range(3):
                    x = int(x0 + 14 * p_ + (c + 0.5) * 14 / 3)
                    for r in range(10):
                        gl[(p_ * 64 + g * 4 + c) * 256 + r] = b[min(31, int(1.6 * (2 + r) + 0.8)) * 320 + x]
        return gl
    place("GLH", glyphs(48), 65536); place("GLR", glyphs(179), 65536)
    face = bytearray(65536)
    for v, name in enumerate(("STFST01", "STFST11", "STFST21", "STFST31", "STFST41", "STFDEAD0")):
        b = list(bar); put(b, name, 144, 0)
        for c in range(6):
            for r in range(18):
                face[(v * 6 + c) * 256 + r] = bar_sample(b, 36 + c, r)
    place("GLF", face, 65536)
    faceb = bytearray(256)
    for h in range(256):
        v = 5 if h == 0 else 4 if h <= 20 else 3 if h <= 40 else 2 if h <= 60 else 1 if h <= 80 else 0
        faceb[h] = v * 6
    place("FACEB", faceb)

    # ---- automap colours: wall cells by texture, doors and exit switches by the door table (DID)
    pal = G["palette"]
    nearest = lambda rgb: min(range(255), key=lambda i: sum((pal[i][k] - rgb[k]) ** 2 for k in range(3)))
    amt, amc = bytearray(256), bytearray(256)
    for t in range(1, 256): amt[t] = nearest((176, 40, 32))               # walls: Doom's automap red-brown
    for i in range(1, 254): amc[i] = nearest((252, 252, 0))               # doors: yellow
    amc[254] = amc[255] = nearest((0, 200, 0))                            # exit switches: green
    place("AMT", amt); place("AMC", amc)
    Z["AMWHITE"], Z["AMGOLD"] = nearest((255, 255, 255)), nearest((200, 160, 40))

    # ---- title screen and skill menu (80 x 120 pictures), where the picture buffer is saved while they show
    scr = mkscreens.build(wad)
    place("TITLE", scr["TITLE"]); place("MENU", scr["MENU"]); place("PICSAVE", bytes(10240))
    place("SKT", bytes([0, 1, 2, 3, 4, 4]).ljust(256, b"\0"))        # menu key 1..5 -> difficulty + 1

    # ---- the intermission after a level: the picture, the digit glyphs of its 10 slots, number -> glyph tables
    ipic, itabs = mkscreens.intermission(mkscreens.Wad(wad))
    place("INTER", ipic); place("INSAVE", bytes(10240))
    for k, t in enumerate(itabs): place("IG%d" % k, t, 65536)
    blank = 40                                                      # glyph 10 (blank) * 4
    igh, igt, igo, igs = (bytearray(256) for _ in range(4))
    for v in range(256):
        igh[v] = blank if v < 100 else (v // 100 % 10) * 4
        igt[v] = blank if v < 10 else (v // 10 % 10) * 4
        igo[v] = (v % 10) * 4
        igs[v] = (v // 10 % 10) * 4                                 # seconds: the tens digit is always shown
    for nm, t in (("IGH", igh), ("IGT", igt), ("IGO", igo), ("IGS", igs)): place(nm, t)
    pct = bytearray(65536)
    for k in range(256):
        for tot in range(256): pct[k * 256 + tot] = 100 if tot == 0 else min(100, k * 100 // tot)
    place("PCT", pct, 65536)
    counted = bytearray(256)                                        # item effects that count for "items": health, armor
    for e in (1, 2, 3, 4, 9, 10): counted[e] = 1
    place("ICNT", counted)
    nitems = sum(1 for i in range(1, n_old + 1) if counted[efx[thx["THSP"][i]]])
    recs.append((HDR, header_bytes(LAST, G["door"]["ND"], G["door"]["NEX"], Z["start"], n1=SLOT, items=nitems)))

    out = dict(G)
    Z.update(LISTI=LISTI, XSB=XSB, HPB=HPB, AWB=AWB, health0=HEALTH0, armor0=ARMOR0, ammo0=AMMO0, frame_id=frame_id)
    out.update(act=Z, act_end=top, spr=S)
    assert top < (1 << 24), "does not fit in 16 MB"
    with open(prefix_out + ".dat", "wb") as f:
        f.write(b"BFD1")
        for a, b in recs:
            f.write(struct.pack(">II", a, len(b))); f.write(b)
    json.dump(out, open(prefix_out + ".json", "w"))
    print(f"act: {len(frame_id)} new sprite frames, blank sprite {BLANK}; data ends at tape cell {top} ({top >> 10} KB of 16384 KB)")


if __name__ == "__main__":
    build(*sys.argv[1:4])
