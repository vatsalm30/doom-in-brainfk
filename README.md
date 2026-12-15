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

## Data loader and sprites

`mkassets.py` turns a WAD into sprites, textures and flats. Programs built with `bf2macho -d file.dat` get that data
on the tape. `gen_sprite_demo.py`, `gen_sprite_scale.py` and `gen_multi.py` draw sprites; each has a Python reference
model (`*_model.py`) to compare against.

## Textured walls

`mkgame.py` builds textures, map and things from a map of the WAD. `mkray.py` adds the ray tables and `gen_ray.py`
is the textured ray caster, with walking, wall collision and mouse turning.

## The game

`gen_game.py` is the full program generator. It uses `spr_blocks.py` (things as sprites, depth tested against walls),
`hud_blocks.py` (weapons, status bar, enemies) and the tables from `mkspr.py`, `mkflr.py` (floors, ceilings, looking
up and down), `mkhud.py` and `mkact.py`. Run `./build_game.sh` to rebuild everything.

Controls: mouse turns and looks up and down (click the window first), W/S walk, A/D strafe, Space/R/left mouse fires,
1/2/3 pick the pistol, shotgun or chaingun, Esc quits.

## Difficulty

`./game 0..3` (or answer the prompt): 0 you cannot die and no extra enemies, 1 easy (8 extra, half damage),
2 normal (16 extra), 3 hard (32 extra). Restart after death with Space or R.
