# Tape cells the runtime uses

`bf_present` (the `#` command) reads and writes these cells. See the header of `bf_runtime.c` for all modes.

| Cell | Meaning |
|---|---|
| 12288 | angle: the picture is turned by cell * 360 / 256 degrees |
| 12289..12292 | keys, written on every `#`: up, down, left, right (WASD and arrows) |
| 12296 | 1 once when Space or R is pressed |
| 12297 | 1 while Space, R or the left mouse button is held |
| 12298 | weapon key 1, 2 or 3 pressed since the last `#` |
| 12299 | difficulty 0..3, written once at start when the data file has the marker `DIFQ` at 12300 |
| 12308, 12309 | mouse movement since the last `#`, signed bytes (x, then y, down is positive) |

Sized picture mode uses a control block at tape address `0x20000` (width, height, picture address, pitch,
palette address, column layout, x scale). The game uses an 80 x 120 picture: 100 view rows and 20 status bar rows.
