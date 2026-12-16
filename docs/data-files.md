# Data files

`bf2macho -d FILE` loads a data file onto the tape before the program starts.

Format `BFD1`: the four bytes `BFD1`, then records of
`(address: 4 bytes big endian, length: 4 bytes big endian, bytes)`.
The tape is 16 MB by default (`-t MB` for more). Do not open the `.dat` files in an editor: an extra
trailing byte makes the loader refuse the file.

Build chain, each step reads the previous prefix and writes the next one:

    game/mkassets.py  doom1.wad assets
    game/mkgame.py    doom1.wad E1M1 game
    game/mkray.py     game ray
    game/mkspr.py     ray spr
    game/mkflr.py     doom1.wad spr flr
    game/mkhud.py     doom1.wad flr hud
    game/mkact.py     doom1.wad hud act

`build_game.sh` runs all of these inside `build/`.

## Level overlays

`game/mklevels.py WAD build [MAP ...]` writes `act.dat` (the first level), `act.levels` (the number of levels, then the level that follows each one's normal exit and its secret exit) and `act.L<k>.lvl` for each level k: the same record format, holding only the 256 byte blocks that differ between levels. The runtime applies one when the program writes 1 (normal exit) or 2 (secret exit) to tape cell 12312, then sets cell 12313.

## Sounds

`game/mksounds.py WAD OUT.snd` packs the sound effects listed in `game/sounds.py`: `BFS1`, then for each id a 2 byte rate, a 4 byte length and unsigned 8 bit samples. The runtime loads `NAME.snd` next to `NAME.dat`, mixes up to 8 voices at 22050 Hz, and plays sound `id` whenever tape cell `12320 + id` is 1. `BF_NOSOUND=1` turns sound off and `BF_SOUNDLOG=1` prints every event.

## Music

`game/mkmusic.py WAD OUT.mus MAP ...` packs the `D_<map>` lumps of the given maps (then the intermission and title tunes) as `BFM1`, a count, and length + MUS lump for each. The runtime plays the one for the current level with a small software synthesizer (waveform and envelope follow the General MIDI family of each instrument, channel 15 is drums). `BF_NOMUSIC=1` turns it off; `BF_MUSICDUMP=file.wav BF_MUSIC_TUNE=n` renders 30 seconds of tune n to a WAV file.
