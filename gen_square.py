TOP, SIZE, LEFT = 16, 32, 16          # square covers rows 16..47 and columns 16..47
ROW = 64 * 3                          # cells per pixel row

parts = ["Cyan to blue square drawn into the 64 by 64 RGB frame buffer\n"]
parts.append(">" * (TOP * ROW) + "\n")
for i in range(SIZE):
    body = "-<<<>" + "-" * (4 * i + 1) + ">-" + ">" + "[->>>+<<<]>>>"
    after = ROW - 3 * LEFT - 3 * SIZE - 3
    parts.append(">" * (3 * LEFT + 3) + "+" * SIZE + "[" + body + "]" + ">" * after + "\n")
parts.append("Show the frame\n#\n")

open("square.bf", "w").write("".join(parts))
