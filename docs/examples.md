# Building the examples

The generators write their `.bf` file and read their data files in the current folder, and they import each other
(`lib/gen_terrain.py` is shared). So run them from `build/` with `PYTHONPATH` pointing at `lib/` and `game/`:

    mkdir -p build && cd build
    export PYTHONPATH=$PWD/../lib:$PWD/../game
    cc -O2 -o bf2macho ../compiler/bf2macho.c

## No data file needed

    python3 ../examples/basic/gen_cube.py            # also gen_triangle, gen_square, gen_spin, gen_move
    ./bf2macho -S cube.bf cube.s && clang -O2 -o cube cube.s ../compiler/bf_runtime.c $(sdl2-config --cflags --libs) && ./cube

    python3 ../lib/gen_terrain.py                    # terrain.bf, the terrain viewer
    python3 ../examples/3d/gen_iso.py                # iso.bf, isometric view
    python3 ../examples/3d/gen_fly.py                # fly.bf, fly over the terrain

The small ready-made programs `calculator`, `triangle`, `spin`, `square` and `square_move` are built by `make`.

## Flat coloured Doom level

    python3 ../examples/3d/wad2level.py ../wads/doom1.wad E1M1 level.json
    python3 ../examples/3d/gen_doom.py               # doom.bf

## Needs data from the WAD

Make the data first (once), then build the demo with `-d`:

    python3 ../game/mkassets.py ../wads/doom1.wad assets
    python3 ../examples/sprites/gen_sprite_demo.py   # also gen_sprite_scale, gen_multi
    ./bf2macho -S -d assets.dat sprite_demo.bf sprite_demo.s && clang -O2 -o sprite_demo sprite_demo.s ../compiler/bf_runtime.c $(sdl2-config --cflags --libs)

    python3 ../game/mkgame.py ../wads/doom1.wad E1M1 game
    python3 ../examples/walls/gen_wall_demo.py       # textured walls
    ./bf2macho -S -d game.dat wall_demo.bf wall_demo.s && clang -O2 -o wall_demo wall_demo.s ../compiler/bf_runtime.c $(sdl2-config --cflags --libs)

    python3 ../game/mkray.py game ray
    python3 ../examples/walls/gen_ray.py             # the first textured ray caster
    ./bf2macho -S -d ray.dat ray.bf ray.s && clang -O2 -o ray ray.s ../compiler/bf_runtime.c $(sdl2-config --cflags --libs)

The Python files `*_model.py` are plain Python versions of the same programs, used as references.
