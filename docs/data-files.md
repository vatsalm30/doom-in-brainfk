# Data files

`bf2macho -d FILE` loads a data file onto the tape before the program starts.

Format `BFD1`: the four bytes `BFD1`, then records of
`(address: 4 bytes big endian, length: 4 bytes big endian, bytes)`.
The tape is 16 MB by default (`-t MB` for more). Do not open the `.dat` files in an editor: an extra
trailing byte makes the loader refuse the file.

Build chain, each step reads the previous prefix and writes the next one:

    mkassets.py  doom1.wad assets
    mkgame.py    doom1.wad E1M1 game
    mkray.py     game ray
    mkspr.py     ray spr
    mkflr.py     doom1.wad spr flr
    mkhud.py     doom1.wad flr hud
    mkact.py     doom1.wad hud act
