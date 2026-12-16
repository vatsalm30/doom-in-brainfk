# Brainfuck to native executable (Apple Silicon macOS, needs clang and SDL2: brew install sdl2)
#
#   make                  build the demo programs that need no data file
#   make calculator       build just calculator.bf into ./calculator
#   make run P=calculator build it if needed, then run it
#   make game             build the Doom game (needs doom1.wad in this folder, runs build_game.sh)
#   make clean            delete the compiler, generated assembly and built programs
#
# The big programs (sprite_demo, wall_demo, ray, game ...) load a data file made from a WAD, so they
# are built by build_game.sh and the gen_*.py scripts, not by the generic rules below.

CC       ?= cc
CLANG    ?= clang
COMPILER  = bf2macho
SDL_FLAGS = $(shell sdl2-config --cflags --libs)
WAD      ?= doom1.wad
MAP      ?= E1M1

# programs that load a data file with bf2macho -d
DATA_PROGS := sprite_demo sprite_scale multi_sprites wall_demo ray game

BF    := $(wildcard *.bf)
PROGS := $(filter-out $(DATA_PROGS),$(BF:.bf=))
ASM   := $(PROGS:=.s)

.PHONY: all run clean game

all: $(PROGS)

# 1. build the Brainfuck compiler itself
$(COMPILER): bf2macho.c
	$(CC) -O2 -o $@ $<

# 2. Brainfuck -> ARM64 assembly
$(ASM): %.s: %.bf $(COMPILER)
	./$(COMPILER) -S $< $@

# 3. assembly -> native executable linked with the SDL2 runtime
$(PROGS): %: %.s bf_runtime.c
	$(CLANG) -O2 -o $@ $< bf_runtime.c $(SDL_FLAGS)

# the game and the data programs: regenerate everything from the WAD
game:
	@test -f "$(WAD)" || { echo "put $(WAD) in this folder (see README)"; exit 1; }
	./build_game.sh "$(WAD)" "$(MAP)"

run:
	@test -n "$(P)" || { echo "usage: make run P=<name without .bf>"; exit 1; }
	@$(MAKE) --no-print-directory $(P)
	@./$(P)

clean:
	rm -f $(COMPILER) $(ASM) $(PROGS) $(DATA_PROGS) $(DATA_PROGS:=.s)
