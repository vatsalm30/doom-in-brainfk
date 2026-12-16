#!/bin/sh
# Build the game for the browser (WebAssembly) into build/web/.
#
#   ./build_web.sh          needs the game data (run ./build_game.sh first) and Emscripten: brew install emscripten
#
# Then serve the folder and open it:   cd build/web && python3 -m http.server 8000   ->   http://localhost:8000/?d=2
set -e
ROOT=$(cd "$(dirname "$0")" && pwd)
cd "$ROOT/build"
[ -f act.dat ] || { echo "build/act.dat is missing: run ./build_game.sh first"; exit 1; }
command -v emcc >/dev/null || { echo "emcc not found: brew install emscripten"; exit 1; }

./bf2macho -C -d act.dat game.bf game_c.c
mkdir -p web
FILES="act.dat act.levels act.snd act.mus $(ls act.L*.lvl 2>/dev/null)"
PRELOAD=""
for f in $FILES; do cp "$f" "web/$f"; PRELOAD="$PRELOAD --preload-file web/$f@$f"; done
emcc -O2 game_c.c "$ROOT/compiler/bf_c_main.c" "$ROOT/compiler/bf_runtime.c" \
     -sUSE_SDL=2 -sINITIAL_MEMORY=64MB -sALLOW_MEMORY_GROWTH=1 -sEXIT_RUNTIME=0 \
     $PRELOAD --shell-file "$ROOT/web/shell.html" -o web/index.html
for f in $FILES; do rm -f "web/$f"; done
echo "built build/web/ (index.html, index.js, index.wasm, index.data)"
echo "serve it:  cd build/web && python3 -m http.server 8000   then open http://localhost:8000/?d=2"
