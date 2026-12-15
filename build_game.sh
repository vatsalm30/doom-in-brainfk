#!/bin/sh
# Rebuild the whole game from a WAD:   ./build_game.sh doom1.wad E1M1 [difficulty]
# The difficulty is asked when the game starts (./game 0..3), so it is not needed here.
set -e
WAD=${1:-doom1.wad}
MAP=${2:-E1M1}
cc -O2 -o bf2macho bf2macho.c
python3 mkassets.py "$WAD" assets
python3 mkgame.py "$WAD" "$MAP" game
python3 mkray.py game ray
python3 mkspr.py ray spr
python3 mkflr.py "$WAD" spr flr
python3 mkhud.py "$WAD" flr hud
python3 mkact.py "$WAD" hud act
python3 gen_game.py
./bf2macho -S -d act.dat game.bf game.s
clang -O2 -o game game.s bf_runtime.c $(sdl2-config --cflags --libs)
echo "built ./game  (run: ./game 2)"
