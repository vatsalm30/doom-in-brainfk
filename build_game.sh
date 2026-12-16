#!/bin/sh
# Rebuild the whole game from a WAD.
#
#   ./build_game.sh [WAD] [MAP]        default: wads/doom1.wad E1M1
#
# Everything generated goes into build/. Run the result with ./build/game (the difficulty 0..3 can follow).
set -e
ROOT=$(cd "$(dirname "$0")" && pwd)
WAD=${1:-$ROOT/wads/doom1.wad}
MAP=${2:-E1M1}
[ -f "$WAD" ] || { echo "WAD not found: $WAD (see wads/README.md)"; exit 1; }
WAD=$(cd "$(dirname "$WAD")" && pwd)/$(basename "$WAD")

mkdir -p "$ROOT/build"
cd "$ROOT/build"
export PYTHONPATH="$ROOT/lib:$ROOT/game"

cc -O2 -o bf2macho "$ROOT/compiler/bf2macho.c"
python3 "$ROOT/game/mkassets.py" "$WAD" assets
python3 "$ROOT/game/mkgame.py" "$WAD" "$MAP" game
python3 "$ROOT/game/mkray.py" game ray
python3 "$ROOT/game/mkspr.py" ray spr
python3 "$ROOT/game/mkflr.py" "$WAD" spr flr
python3 "$ROOT/game/mkhud.py" "$WAD" flr hud
python3 "$ROOT/game/mkact.py" "$WAD" hud act
python3 "$ROOT/game/gen_game.py"
./bf2macho -S -d act.dat game.bf game.s
clang -O2 -o game game.s "$ROOT/compiler/bf_runtime.c" $(sdl2-config --cflags --libs)
echo "built build/game   (run: ./build/game 2)"
