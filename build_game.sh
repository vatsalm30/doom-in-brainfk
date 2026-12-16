#!/bin/sh
# Rebuild the whole game from a WAD.
#
#   ./build_game.sh [WAD] [MAP ...]    default: wads/doom1.wad and every map of episode 1 (E1M1 .. E1M9)
#
# Everything generated goes into build/. Run the result with ./build/game (the difficulty 0..3 can follow).
# With one MAP only that level is built, for example ./build_game.sh wads/doom1.wad E1M3.
set -e
ROOT=$(cd "$(dirname "$0")" && pwd)
WAD=${1:-$ROOT/wads/doom1.wad}
[ $# -gt 0 ] && shift
[ -f "$WAD" ] || { echo "WAD not found: $WAD (see wads/README.md)"; exit 1; }
WAD=$(cd "$(dirname "$WAD")" && pwd)/$(basename "$WAD")

mkdir -p "$ROOT/build"
cd "$ROOT/build"

cc -O2 -o bf2macho "$ROOT/compiler/bf2macho.c"
python3 "$ROOT/game/mklevels.py" "$WAD" "$ROOT/build" "$@"
./bf2macho -S -d act.dat game.bf game.s
clang -O2 -o game game.s "$ROOT/compiler/bf_runtime.c" $(sdl2-config --cflags --libs)
echo "built build/game   (run: ./build/game 2)"
