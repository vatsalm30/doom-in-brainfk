import re
import sys


def note(text):
    """Comment line for the .bf file: every Brainfuck command character is removed."""
    return re.sub(r"[+\-<>\[\],.#]", " ", text) + "\n"


SHAPE = sys.argv[1] if len(sys.argv) > 1 else "square"
SPIN = 0                       # angle added per frame, 0 means no spin
ROW = 64 * 3
ANGLE = 64 * 64 * 3            # angle cell; keys follow it, then x, y, and a loop flag

parts = [note(f"{SHAPE.capitalize()} you can move with W A S D or the arrow keys")]
if SHAPE == "square":
    TOP, SIZE, LEFT = 16, 32, 16
    parts.append(">" * (TOP * ROW) + "\n")
    for i in range(SIZE):
        body = "-<<<>" + "-" * (4 * i + 1) + ">-" + ">" + "[->>>+<<<]>>>"
        after = ROW - 3 * LEFT - 3 * SIZE - 3
        parts.append(">" * (3 * LEFT + 3) + "+" * SIZE + "[" + body + "]" + ">" * after + "\n")
    end = (TOP + SIZE) * ROW
elif SHAPE == "triangle":
    for y in range(62):
        h, left, count = y // 2, 31 - y // 2, 2 * (y // 2) + 1
        body = "-<<<->" + "-" * (3 * y + 1) + ">>" + "[->>>+<<<]>>>"
        parts.append(">" * (3 * left + 3) + "+" * count + "[" + body + "]" + ">" * (3 * left) + "\n")
    end = 62 * ROW
else:
    sys.exit("shape must be square or triangle")

# cells: A angle, 1 up, 2 down, 3 left, 4 right, 5 x, 6 y, 7 flag
parts.append(note("Go to the loop flag cell and set it so the loop runs forever"))
parts.append(">" * (ANGLE + 7 - end) + "+\n")
parts.append(note("Loop: optional spin, show the frame, then read the four key cells"))
spin = "<<<<<<<" + "+" * SPIN + ">>>>>>>" if SPIN else ""
parts.append("[" + spin + "#\n")
parts.append("<<<<<<[->>>>>-<<<<<]\n")  # up: y minus one
parts.append(">[->>>>+<<<<]\n")          # down: y plus one
parts.append(">[->>-<<]\n")              # left: x minus one
parts.append(">[->+<]\n")                # right: x plus one
parts.append(">>>]\n")                   # back to the flag, repeat

name = f"{SHAPE}_move.bf"
open(name, "w").write("".join(parts))
print("wrote", name)
