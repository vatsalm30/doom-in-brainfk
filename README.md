# Brainfuck Doom

A Brainfuck to ARM64 compiler (`bf2macho.c`) with an SDL2 runtime (`bf_runtime.c`), generator scripts that write
Brainfuck, and in the end a Doom style engine written entirely in Brainfuck that reads real `doom1.wad` data.

## Basics

    make            # builds the small demo programs
    ./bf2macho -S prog.bf prog.s
    clang -O2 -o prog prog.s bf_runtime.c $(sdl2-config --cflags --libs)

Extra commands: `#` shows a frame, `@` and `$` load and store through a 24 bit address held in three cells,
`=` copies a cell to a cell some places away, `>{300}` repeats a command.

## Demos

`gen_terrain.py` (terrain, `P` writer class), `gen_iso.py` (isometric viewer), `gen_fly.py` (fly over terrain),
`gen_doom.py` (flat coloured ray caster from `level.json`, made by `wad2level.py`).
