# Brainfuck to native executable (Apple Silicon macOS, needs clang and SDL2: brew install sdl2)
#
#   make                  build the small example programs into build/
#   make run P=calculator build it if needed, then run it
#   make game             build the Doom game from wads/doom1.wad (see build_game.sh)
#   make web              build the game for the browser (WebAssembly), see build_web.sh
#   make clean            delete build/ (the compiler, the game data and every built program)
#
# The bigger demos (terrain, sprites, textured walls) and the game load a data file made from a WAD;
# the game is built by build_game.sh, the demos by their gen_*.py scripts (see README).

CC       ?= cc
CLANG    ?= clang
BUILD     = build
COMPILER  = $(BUILD)/bf2macho
RUNTIME   = compiler/bf_runtime.c
SDL_FLAGS = $(shell sdl2-config --cflags --libs)
WAD      ?= wads/doom1.wad
MAP      ?= E1M1

EXAMPLES := $(basename $(notdir $(wildcard examples/basic/*.bf)))
PROGS    := $(addprefix $(BUILD)/,$(EXAMPLES))

.PHONY: all run game web clean

all: $(PROGS)

$(BUILD):
	mkdir -p $@

# 1. build the Brainfuck compiler itself
$(COMPILER): compiler/bf2macho.c | $(BUILD)
	$(CC) -O2 -o $@ $<

# 2. Brainfuck -> ARM64 assembly
$(BUILD)/%.s: examples/basic/%.bf $(COMPILER)
	$(COMPILER) -S $< $@

# 3. assembly -> native executable linked with the SDL2 runtime
$(PROGS): $(BUILD)/%: $(BUILD)/%.s $(RUNTIME)
	$(CLANG) -O2 -o $@ $< $(RUNTIME) $(SDL_FLAGS)

game:
	./build_game.sh "$(WAD)" "$(MAP)"

web:
	./build_web.sh

run:
	@test -n "$(P)" || { echo "usage: make run P=<name without .bf>"; exit 1; }
	@$(MAKE) --no-print-directory $(BUILD)/$(P)
	@./$(BUILD)/$(P)

clean:
	rm -rf $(BUILD)
