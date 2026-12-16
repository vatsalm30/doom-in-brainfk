TOP, SIZE, LEFT = 16, 32, 16
ROW = 64 * 3
ANGLE_CELL = 64 * 64 * 3
SPEED = 2                              # change this to spin faster or slower

parts = ["Spinning cyan to blue square: draw it once then turn the frame forever\n"]
parts.append(">" * (TOP * ROW) + "\n")
for i in range(SIZE):
    body = "-<<<>" + "-" * (4 * i + 1) + ">-" + ">" + "[->>>+<<<]>>>"
    after = ROW - 3 * LEFT - 3 * SIZE - 3
    parts.append(">" * (3 * LEFT + 3) + "+" * SIZE + "[" + body + "]" + ">" * after + "\n")

parts.append("Move to the angle cell\n")
parts.append(">" * (ANGLE_CELL - (TOP + SIZE) * ROW) + "\n")
parts.append("A flag twelve cells on keeps the loop running forever and is clear of the key cells\n")
parts.append(">" * 12 + "+[" + "<" * 12 + "+" * SPEED + "#" + ">" * 12 + "]\n")

open("spin.bf", "w").write("".join(parts))
