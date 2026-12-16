ROWS = 62
parts = ["Gold to red gradient triangle drawn into the 64 by 64 RGB frame buffer\n"]
for y in range(ROWS):
    h = y // 2
    left = 31 - h
    count = 2 * h + 1
    body = "-<<<->" + "-" * (3 * y + 1) + ">>" + "[->>>+<<<]>>>"
    parts.append(">" * (3 * left + 3) + "+" * count + "[" + body + "]" + ">" * (3 * left) + "\n")
parts.append("Show the frame\n#\n")
open("triangle.bf", "w").write("".join(parts))
