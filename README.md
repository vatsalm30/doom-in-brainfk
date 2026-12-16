# Doom in Brainfuck

**Play it in the browser: https://doom-in-brainfk.vercel.app/** (built from the shareware `doom1.wad`)

A first-person Doom-style shooter written entirely in Brainfuck. It reads the real `doom1.wad` (all nine levels of episode 1, wall
textures, sprites, weapon and status bar) and runs as a native program, with the engine itself being generated
Brainfuck code and not C or assembly.

It comes with the tools needed to run Brainfuck at that size:

- `compiler/bf2macho.c`: a Brainfuck to ARM64 compiler with a few extra commands (below).
- `compiler/bf_runtime.c`: a small SDL2 runtime that opens the window and passes keys and mouse movement to the program.
- `game/`: Python generators that build the data tables from the WAD and write the game's Brainfuck program.

## What the game has

- Textured walls, floors and ceilings, with light that fades with distance.
- Music from the WAD (a small software synthesizer plays the level tunes) and sound effects from the WAD (weapons, doors, pickups, monster sights, pain, attacks and deaths), mixed by the runtime.
- Look left, right, up and down with the mouse.
- All nine episode 1 levels: the exit switch takes you to the next one (E1M3 also has the secret exit to E1M9),
  keeping your health, armor, ammo and weapons.
- Doors you open with Use and key doors (keys are picked up).
- Monsters (zombieman, shotgunner, imp, demon) that wake up, chase, attack and die, plus items to pick up. The Baron of Hell (E1M8) has the same AI with green fireballs and 250 hit points. Imps throw fireballs (a projectile object, `game/proj_blocks.py`) that fly at where you were, explode on walls and hurt you.
- Fist, chainsaw, pistol, shotgun, chaingun and rocket launcher (rockets are projectiles that explode and hurt everything near, you included), a status bar with ammo, health, armor, face and keys. The plasma gun and BFG are missing: the shareware WAD has no sprites for them.
- An intermission screen after every level (kills %, items %, time) before the next one starts.
- An automap (Tab): the 80 x 100 cells around you, walls red, doors yellow, exit switches green.
- A title screen and a skill menu (arrow keys and Enter, or keys 1 to 5, choose I'm too young to die ... Nightmare), both drawn from the WAD's own pictures by a Brainfuck copy loop. Difficulty 0 to 3 (0 means you cannot die); a difficulty argument skips the title and menu.

It is a tech demo, not a full port: front-facing sprites only, enemies do not open doors or avoid each other
perfectly. The keys you hold are not shown on the status bar yet. Levels with more than 215 things (E1M3, E1M5, E1M6,
E1M7) lose some scenery because thing numbers are one byte. Only zombieman, shotgunner, imp, demon and baron move and
attack; the other monsters stand still (the shareware WAD has no cacodemon or lost soul sprites). The two barons of E1M8 stand on cells
the engine treats as solid, so they cannot be reached until sector heights are supported. `BF_LEVEL=n ./build/game` starts in level n+1.

## Requirements

- A Mac with Apple Silicon (the compiler writes ARM64 assembly) and `clang`.
- SDL2: `brew install sdl2`
- Python 3.
- `doom1.wad` in the `wads/` folder. It is not included. The shareware WAD can be downloaded freely, or use the one from
  a copy of Doom you own.

## Build and run

    make game              # same as ./build_game.sh wads/doom1.wad (all levels); add a map name to build just that one
    ./build/game           # title screen and skill menu, or skip them with a difficulty: ./build/game 2

Everything generated (compiler, data tables, assembly, programs) goes into `build/`, about 13 MB of tape data for
the game. Click the window to capture the mouse.

| Input | Action |
|---|---|
| Mouse | turn and look up and down |
| W / S | walk forward and back |
| A / D (or arrow keys) | strafe |
| Space, R or left mouse button | fire (hold for the chaingun) |
| Tab | automap on / off |
| 1 / 2 / 3 / 4 / 5 | fist (again: chainsaw), pistol, shotgun, chaingun, rocket launcher (once you have picked them up) |
| E, F, Enter or right mouse button | use: open a door, press the exit switch (face it from up to 2 cells away) |
| Space or R when dead | restart |
| Esc | quit |

Difficulty: `./build/game 0` you cannot die and no extra enemies, `1` easy (half damage), `2` normal, `3` hard (most
enemies). With no argument the game asks in the terminal.

## In the browser

The compiler can also write C (`bf2macho -C`), and Emscripten turns that into WebAssembly:

    brew install emscripten
    make web                                   # or ./build_web.sh, after make game
    cd build/web && python3 -m http.server 8000

Then open http://localhost:8000/?d=2 (the `d` is the difficulty, 0 to 3; without it the title screen and skill menu come first). Click the picture to capture the mouse.
The C output matches the native build cell for cell (compared after 1, 60 and 200 frames). It has not been
checked in a browser yet, so frame rate and mouse look there are untested.

## The small demos

`make` builds the example programs that need no data (calculator, triangle, spinning and moving shapes):

    make run P=calculator

The bigger demos (terrain, isometric view, fly-over, sprites, textured walls) are written by the `gen_*.py` scripts
in `examples/`. See [docs/examples.md](docs/examples.md) for how to build and run each one.

## How levels work

One Brainfuck program runs every level. `game/mklevels.py` builds each map with the same layout (the same tables at the
same addresses, and one sprite pool for the whole episode), checks that the program it generates is identical for every
map, and writes the first map as `build/act.dat` plus one overlay per level (`act.L<k>.lvl`): the 256 byte blocks of the
tape that differ between levels. The numbers that differ (how many things, where the player starts) sit in a small
header in the tape (`game/level_blocks.py`). When you press an exit switch the program writes to cell 12312, the runtime
swaps in the next overlay and sets cell 12313, and the program starts the level.

## How doors work

The map is a grid of wall cells that the ray caster reads from the tape, so a door is just a few wall cells that the
program clears and restores. `game/mkgame.py` finds the door sectors in the WAD (manual door linedefs, with or
without a key) and the exit switch, and writes tables for them. Each frame the ray caster remembers which cell the
centre column hit; on Use the Brainfuck code (`game/door_blocks.py`) looks that cell up, checks the key, and writes
0 into `MAPT2` (what is drawn) and `MAPB` (what stops walkers). A door closes again after four seconds unless you
are standing next to it. Restarting closes every door and takes the keys back.

## Brainfuck extensions

Plain Brainfuck is too slow and too small for this, so `bf2macho` adds a few commands:

| Command | Meaning |
|---|---|
| `#` | show a frame (calls the runtime, which also reads keys and the mouse) |
| `@` | load the byte at the 24 bit address held in the three cells under the pointer into the cell 3 to the right |
| `$` | store a byte to such an address |
| `=` | copy the current cell to a cell some places away, written like `={-3}` |
| `>{300}` | repeat a command 300 times |

Options: `-S` write assembly, `-C` write C (for the web, see above), `-g` check the pointer stays on the tape, `-t MB` tape size (default 16),
`-d FILE` load a data file before the program starts. All arithmetic in the engine is done with lookup tables
read through `@`. See [docs/tape-layout.md](docs/tape-layout.md) and [docs/data-files.md](docs/data-files.md).

## How it is put together

    doom1.wad
       |  game/mkassets.py   sprites, textures, flats
       |  game/mkgame.py     map, textures, things
       |  game/mkray.py      ray caster tables, walking, mouse
       |  game/mkspr.py      sprite tables
       |  game/mkflr.py      floors, ceilings, looking up and down
       |  game/mkhud.py      weapon, status bar
       |  game/mkact.py      enemies, items, damage, weapons
       v
    act.dat  +  game/gen_game.py (with spr_blocks.py, hud_blocks.py)  ->  game.bf
       |  bf2macho -S -d act.dat game.bf game.s
       |  clang ... compiler/bf_runtime.c -> build/game

The `*_model.py` files in `examples/` are Python reference versions of the early stages that the Brainfuck output
was compared with.

## Repository layout

    compiler/    bf2macho.c (the compiler), bf_runtime.c (SDL2 runtime), bf_c_main.c (frame loop for -C output)
    lib/         gen_terrain.py: the shared Brainfuck writer (class P) used by every generator
    game/        the game: data builders (mk*.py), gen_game.py and its blocks (spr_blocks.py, hud_blocks.py)
    examples/
      basic/     calculator, triangle, square, spinning and moving shapes, cube
      3d/        isometric terrain, fly-over, flat coloured Doom level, WAD to level converter
      sprites/   sprite demos (loading, scaling, several) and their reference models
      walls/     textured walls and the first textured ray caster
    web/         page template for the browser build
    docs/        tape layout, data file format, how to build the examples
    wads/        put doom1.wad here (not in the repository)
    build/       all generated files (not in the repository)

## Notes

This is a hobby project. Doom is a trademark of id Software; no Doom data is included here.
