#!/usr/bin/env python3
"""mklevels.py WAD OUTDIR [MAP ...]: build every level of the game and the files that go with them.

For each map the whole data chain runs (mkgame, mkray, mkspr, mkflr, mkhud, mkact) in OUTDIR/levels/MAP. All maps
share one layout (same tables at the same addresses, same sprite pool), so they differ only in the contents of
the tables that belong to the map. This tool checks that, then writes in OUTDIR:

    act.dat, act.json, game.bf, game.vars.json   the first map as the program loads it, and the program for it
    act.mus                                      the music of the levels (mkmusic.py)
    act.snd                                      the sound effects (mksounds.py)
    act.levels                                   how many levels, and which one follows which (text)
    act.L<k>.lvl                                 level k as an overlay: the 256 byte blocks of the tape that differ
                                                 between any two maps, with the contents for level k

The runtime (bf_runtime.c) applies act.L<k>.lvl when the program asks for the next level (cell 12312) and then sets
cell 12313 so that the program starts the level. The Brainfuck program is the same for every level."""
import json, os, struct, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
BLOCK = 256
# Doom 1 episode 1: the normal exit goes to the next map, the exit of E1M8 ends the episode (back to E1M1), the secret
# exit of E1M3 leads to E1M9 and E1M9 returns to E1M4
E1_NEXT = {"E1M1": "E1M2", "E1M2": "E1M3", "E1M3": "E1M4", "E1M4": "E1M5", "E1M5": "E1M6", "E1M6": "E1M7",
           "E1M7": "E1M8", "E1M8": "E1M1", "E1M9": "E1M4"}
E1_SECRET = dict(E1_NEXT, E1M3="E1M9")


def run(args, cwd, env):
    r = subprocess.run(args, cwd=cwd, env=env, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"{' '.join(args)} failed in {cwd}:\n{r.stdout}{r.stderr}")
    return r.stdout


def tape_of(path):
    dat = open(path, "rb").read()
    t = bytearray(1 << 24)
    pos = 4
    while pos < len(dat):
        a, n = struct.unpack_from(">II", dat, pos); pos += 8
        t[a:a + n] = dat[pos:pos + n]; pos += n
    return t


def flat(d, pre=""):
    out = {}
    for k, v in d.items():
        if isinstance(v, dict): out.update(flat(v, pre + k + "."))
        elif isinstance(v, int) and not isinstance(v, bool): out[pre + k] = v
    return out


def main():
    wad, outdir = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
    maps = sys.argv[3:]
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([os.path.join(HERE, "..", "lib"), HERE]))
    if not maps:
        sys.path.insert(0, HERE)
        import mkgame, mkassets as A
        names = [l[0] for l in A.lumps(open(wad, "rb").read())]
        maps = mkgame.episode_maps(names)
    py = sys.executable
    for m in maps:
        d = os.path.join(outdir, "levels", m)
        os.makedirs(d, exist_ok=True)
        for script, args in (("mkgame", [wad, m, "game"]), ("mkray", ["game", "ray"]), ("mkspr", ["ray", "spr"]),
                             ("mkflr", [wad, "spr", "flr"]), ("mkhud", [wad, "flr", "hud"]), ("mkact", [wad, "hud", "act"])):
            out = run([py, os.path.join(HERE, script + ".py")] + args, d, env)
            if script == "mkgame" or out.strip().count("left out"):
                for line in out.strip().splitlines():
                    if "left out" in line or script == "mkgame": print(" ", line)
    first = maps[0]
    base_dir = os.path.join(outdir, "levels", first)
    base_json = json.load(open(os.path.join(base_dir, "act.json")))
    base_flat = flat(base_json)
    expected_differences = {"act.N", "act.NE", "cell_units", "door.ND", "door.NEX", "spr.NTHINGS", "ray_end", "hud_end"}
    base_tape = tape_of(os.path.join(base_dir, "act.dat"))
    tapes = {first: base_tape}
    changed = set()
    for m in maps[1:]:
        j = flat(json.load(open(os.path.join(outdir, "levels", m, "act.json"))))
        bad = {k for k in set(j) | set(base_flat) if j.get(k) != base_flat.get(k)} - expected_differences
        if bad:
            sys.exit(f"{m} has a different layout from {first}: {sorted(bad)[:10]}")
        tapes[m] = tape_of(os.path.join(outdir, "levels", m, "act.dat"))
        for i in range(0, 1 << 24, BLOCK):
            if tapes[m][i:i + BLOCK] != base_tape[i:i + BLOCK]:
                changed.add(i)
    blocks = sorted(changed)

    # the first map is the base: its data file and its program
    for f in ("act.dat", "act.json"):
        open(os.path.join(outdir, f), "wb").write(open(os.path.join(base_dir, f), "rb").read())
    run([py, os.path.join(HERE, "gen_game.py")], outdir, env)
    prog = open(os.path.join(outdir, "game.bf")).read()
    for m in maps[1:]:                       # the program must not depend on the map
        d = os.path.join(outdir, "levels", m)
        run([py, os.path.join(HERE, "gen_game.py")], d, env)
        if open(os.path.join(d, "game.bf")).read() != prog:
            sys.exit(f"the program generated for {m} differs from the one for {first}")

    # the overlays: runs of consecutive changed blocks, with this level's contents
    total = 0
    for k, m in enumerate(maps):
        recs, i = [], 0
        while i < len(blocks):
            j = i
            while j + 1 < len(blocks) and blocks[j + 1] == blocks[j] + BLOCK: j += 1
            a, b = blocks[i], blocks[j] + BLOCK
            recs.append((a, bytes(tapes[m][a:b])))
            i = j + 1
        with open(os.path.join(outdir, f"act.L{k}.lvl"), "wb") as f:
            f.write(b"BFD1")
            for a, data in recs:
                f.write(struct.pack(">II", a, len(data))); f.write(data)
        total += sum(len(d) for _, d in recs)
    nxt, sec = (E1_NEXT, E1_SECRET) if all(m in E1_NEXT for m in maps) else ({}, {})
    idx = {m: i for i, m in enumerate(maps)}
    normal = [idx.get(nxt.get(m), (i + 1) % len(maps)) for i, m in enumerate(maps)]
    secret = [idx.get(sec.get(m), normal[i]) for i, m in enumerate(maps)]
    open(os.path.join(outdir, "act.levels"), "w").write(
        f"{len(maps)}\n{' '.join(map(str, normal))}\n{' '.join(map(str, secret))}\n# {' '.join(maps)}\n")
    print(" ", run([py, os.path.join(HERE, "mksounds.py"), wad, os.path.join(outdir, "act.snd")], outdir, env).strip())
    print(" ", run([py, os.path.join(HERE, "mkmusic.py"), wad, os.path.join(outdir, "act.mus")] + maps, outdir, env).strip())
    print(f"{len(maps)} levels ({' '.join(maps)}); {len(blocks)} blocks differ between levels, "
          f"{total // len(maps) // 1024} KB per level overlay")


if __name__ == "__main__":
    main()
