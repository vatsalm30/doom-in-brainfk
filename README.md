# Doom in Brainfuck

A first-person Doom-style shooter written entirely in Brainfuck. It reads the real `doom1.wad` (level E1M1, wall
textures, sprites, weapon and status bar) and runs as a native program, with the engine itself being generated
Brainfuck code and not C or assembly.

It comes with the tools needed to run Brainfuck at that size:

- `bf2macho.c`: a Brainfuck to ARM64 compiler with a few extra commands (below).
- `bf_runtime.c`: a small SDL2 runtime that opens the window and passes keys and mouse movement to the program.
- `gen_*.py`, `mk*.py`: Python generators that write the Brainfuck program and build its data tables from the WAD.

## What the game has

- Textured walls, floors and ceilings, with light that fades with distance.
- Look left, right, up and down with the mouse.
- Monsters (zombieman, shotgunner, imp, demon) that wake up, chase, attack and die, plus items to pick up.
- Pistol, shotgun and chaingun, a status bar with ammo, health, armor and face.
- Difficulty 0 to 3 (0 means you cannot die).

It is a tech demo, not a full port: one level, front-facing sprites only, no sound, no doors or keys, enemies do
not avoid each other perfectly.

## Requirements

- A Mac with Apple Silicon (the compiler writes ARM64 assembly) and `clang`.
- SDL2: `brew install sdl2`
- Python 3.
- `doom1.wad` in this folder. It is not included. The shareware WAD can be downloaded freely, or use the one from
  a copy of Doom you own.

## Build and run

    make game          # same as ./build_game.sh doom1.wad E1M1
    ./game             # asks for the difficulty, or: ./game 2

The first build takes a while because it generates several large data tables (about 13 MB of tape data).
Click the window to capture the mouse.

| Input | Action |
|---|---|
| Mouse | turn and look up and down |
| W / S | walk forward and back |
| A / D (or arrow keys) | strafe |
| Space, R or left mouse button | fire (hold for the chaingun) |
| 1 / 2 / 3 | pistol, shotgun, chaingun (once you have picked them up) |
| Space or R when dead | restart |
| Esc | quit |

Difficulty: `./game 0` you cannot die and no extra enemies, `1` easy (half damage), `2` normal, `3` hard (most
enemies). With no argument the game asks in the terminal.

## The small demos

`make` builds the example programs that need no data (calculator, triangle, spinning and moving shapes):

    make run P=calculator

The bigger demos (terrain, isometric view, fly-over, sprites, textured walls) are made by the matching
`gen_*.py` scripts; each one's docstring says how to build it.

## Brainfuck extensions

Plain Brainfuck is too slow and too small for this, so `bf2macho` adds a few commands:

| Command | Meaning |
|---|---|
| `#` | show a frame (calls the runtime, which also reads keys and the mouse) |
| `@` | load the byte at the 24 bit address held in the three cells under the pointer into the cell 3 to the right |
| `$` | store a byte to such an address |
| `=` | copy the current cell to a cell some places away, written like `={-3}` |
| `>{300}` | repeat a command 300 times |

Options: `-S` write assembly, `-g` check the pointer stays on the tape, `-t MB` tape size (default 16),
`-d FILE` load a data file before the program starts. All arithmetic in the engine is done with lookup tables
read through `@`. See [docs/tape-layout.md](docs/tape-layout.md) and [docs/data-files.md](docs/data-files.md).

## How it is put together

    doom1.wad
       |  mkassets.py   sprites, textures, flats
       |  mkgame.py     map, textures, things
       |  mkray.py      ray caster tables, walking, mouse
       |  mkspr.py      sprite tables
       |  mkflr.py      floors, ceilings, looking up and down
       |  mkhud.py      weapon, status bar
       |  mkact.py      enemies, items, damage, weapons
       v
    act.dat  +  gen_game.py (with spr_blocks.py, hud_blocks.py)  ->  game.bf
       |  bf2macho -S -d act.dat game.bf game.s
       |  clang ... bf_runtime.c -> ./game

The `*_model.py` files are Python reference versions of the early stages that the Brainfuck output was compared with.

## Notes

This is a hobby project. Doom is a trademark of id Software; no Doom data is included here.
