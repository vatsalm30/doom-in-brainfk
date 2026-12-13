# Brainfuck to native executable (Apple Silicon)
#
#   make                  build every .bf file in this folder
#   make calculator       build just calculator.bf into ./calculator
#   make run P=calculator build it if needed, then run it
#   make clean            delete the compiler, .s files and built programs

CC      ?= cc
CLANG   ?= clang
COMPILER = bf2macho
SDL_FLAGS := $(shell sdl2-config --cflags --libs)

BF    := $(wildcard *.bf)
ASM   := $(BF:.bf=.s)
PROGS := $(BF:.bf=)

.PHONY: all run clean

all: $(PROGS)

# 1. build the Brainfuck compiler itself
$(COMPILER): bf2macho.c
	$(CC) -O2 -o $@ $<

# 2. Brainfuck -> ARM64 assembly
$(ASM): %.s: %.bf $(COMPILER)
	./$(COMPILER) -S $< $@

# 3. assembly -> signed native executable
$(PROGS): %: %.s bf_runtime.c
	$(CLANG) -O2 -o $@ $< bf_runtime.c $(SDL_FLAGS)

run:
	@test -n "$(P)" || { echo "usage: make run P=<name without .bf>"; exit 1; }
	@$(MAKE) --no-print-directory $(P)
	@./$(P)

clean:
	rm -f $(COMPILER) $(ASM) $(PROGS)
