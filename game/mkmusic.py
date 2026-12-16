#!/usr/bin/env python3
"""mkmusic.py WAD OUT.mus MAP ...: pack the music of the levels for the runtime.

File: "BFM1", the number of tunes (1 byte), then for each tune its length (4 bytes, big endian) and the MUS lump. The tunes are
the music of the given maps in order (D_E1M1 for E1M1; a map without one gets an empty tune), then D_INTER (the screen
after a level) and D_INTRO (the title screen)."""
import struct, sys
import mkassets as A


def build(wad, out, maps):
    data = open(wad, "rb").read()
    lumps = {n: data[p:p + s] for n, p, s in A.lumps(data)}
    tunes = [lumps.get("D_" + m, b"") for m in maps] + [lumps.get("D_INTER", b""), lumps.get("D_INTRO", b"")]
    blob = b"BFM1" + bytes([len(tunes)]) + b"".join(struct.pack(">I", len(t)) + t for t in tunes)
    open(out, "wb").write(blob)
    return len(blob)


if __name__ == "__main__":
    n = build(sys.argv[1], sys.argv[2], sys.argv[3:])
    print(f"music: {len(sys.argv) - 3} level tunes + intermission and title, {n // 1024} KB")
