#!/usr/bin/env python3
"""mksounds.py WAD OUT.snd: pack the sound effects of sounds.py from the WAD for the runtime.

File: "BFS1", then for id 0 .. len(SOUNDS)-1: rate (2 bytes), length (4 bytes), that many unsigned 8 bit samples (all big
endian). A sound the WAD does not have has rate 0 and length 0. A Doom sound lump is: format 3, rate, count, 16 padding
bytes, the samples, 16 padding bytes."""
import struct, sys
import mkassets as A
from sounds import SOUNDS


def build(wad, out):
    data = open(wad, "rb").read()
    lumps = {n: (p, s) for n, p, s in A.lumps(data)}
    blob, missing = bytearray(b"BFS1"), []
    for s in SOUNDS:
        if s is None or s[1] not in lumps:
            if s: missing.append(s[1])
            blob += struct.pack(">HI", 0, 0)
            continue
        p, size = lumps[s[1]]
        fmt, rate, count = struct.unpack_from("<HHI", data, p)
        assert fmt == 3, s
        pcm = data[p + 8 + 16: p + 8 + count - 16]
        blob += struct.pack(">HI", rate, len(pcm)) + pcm
    open(out, "wb").write(blob)
    return len(blob), missing


if __name__ == "__main__":
    n, missing = build(sys.argv[1], sys.argv[2])
    print(f"sounds: {len(SOUNDS) - 1} effects, {n // 1024} KB" + (f"; missing from the WAD: {', '.join(missing)}" if missing else ""))
