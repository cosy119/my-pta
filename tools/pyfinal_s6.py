# -*- coding: utf-8 -*-
"""期末速成复习 · 编程题投喂数据（实验六）。"""

SPECS = {
    "sdut-oop-2 Shift Dot(类和对象）": {
        "alt": r"""
import sys
d = list(map(int, sys.stdin.read().split()))
p = 0
out = []
while p < len(d):
    x, y, n = d[p], d[p + 1], d[p + 2]
    p += 3
    for _ in range(n):
        x += d[p]
        y += d[p + 1]
        p += 2
    out.append("(%d,%d)" % (x, y))
print("\n".join(out))
""",
        "tests": [
            "1 2 0\n",
            "5 5 2\n-5 -5\n1 1\n",
            "10 -3 3\n1 2\n-4 5\n7 -8\n0 0 1\n-1 -1\n",
            "-1 -2 2\n-3 -4\n5 6\n",
        ],
    },
    "sdut-谁是最强的女汉子": {
        "alt": r"""
import sys
d = list(map(int, sys.stdin.read().split()))
t = d[0]
pairs = [(d[1 + 2 * i], d[2 + 2 * i]) for i in range(t)]
minx = min(x for x, _ in pairs)
ys = [y for x, y in pairs if x == minx]
print(len(ys), sum(ys))
""",
        "tests": [
            "1\n5 7\n",
            "3\n1 2\n1 4\n2 1\n",
            "4\n3 10\n3 20\n2 1\n3 30\n",
            "5\n1000000000 1999999999\n1000000000 1999999999\n2 0\n1000000000 1\n3 5\n",
        ],
    },
    "sdut-oop-5 计算长方体和四棱锥的表面积和体积（类的继承）": {
        "alt": r"""
import sys
import math
out = []
for line in sys.stdin:
    p = line.split()
    if len(p) < 3:
        continue
    l, h, z = float(p[0]), float(p[1]), float(p[2])
    if l <= 0 or h <= 0 or z <= 0:
        out.append("0.00 0.00 0.00 0.00")
        continue
    cuboid = 2 * (l * h + l * z + h * z)
    cvol = l * h * z
    pyramid = l * h + l * math.hypot(z, h / 2) + h * math.hypot(z, l / 2)
    pvol = l * h * z / 3
    out.append("%.2f %.2f %.2f %.2f" % (cuboid, cvol, pyramid, pvol))
print("\n".join(out))
""",
        "tests": [
            "2 3 4\n",
            "2.5 3.5 4.5\n1.2 2.4 3.6\n",
            "0 0 0\n-1 -2 -3\n1 -2 3\n",
            "10 10 10\n",
        ],
    },
    "sdut-oop-6 计算各种图形的周长（多态）": {
        "alt": r"""
import sys
out = []
for line in sys.stdin:
    v = [float(x) for x in line.split()]
    if not v:
        continue
    if len(v) == 1:
        p = 2 * 3.14 * v[0] if v[0] > 0 else 0.0
    elif len(v) == 2:
        a, b = v
        p = 2 * (a + b) if a > 0 and b > 0 else 0.0
    elif len(v) == 3:
        a, b, c = v
        ok = a > 0 and b > 0 and c > 0 and a + b > c and a + c > b and b + c > a
        p = a + b + c if ok else 0.0
    else:
        continue
    out.append("%.2f" % p)
print("\n".join(out))
""",
        "tests": [
            "1 2 3\n3 4 5\n2 2\n2.5\n",
            "0 3 3 4\n1 1 3\n-1 2 2\n",
            "5\n",
            "0\n-1 -2 -3\n",
        ],
    },
    "sdut-oop-9 计算长方形的周长和面积（类和对象）": {
        "alt": r"""
import sys
out = []
for line in sys.stdin:
    v = [int(x) for x in line.split()]
    if not v:
        continue
    if len(v) == 1:
        l = w = v[0]
    elif len(v) >= 2:
        l, w = v[0], v[1]
    else:
        continue
    if l <= 0 or w <= 0:
        l = w = 0
    out.append("%d %d %d %d" % (l, w, 2 * (l + w), l * w))
print("\n".join(out))
""",
        "tests": [
            "5\n",
            "-2 3\n0\n0 5\n",
            "10 1\n7 7\n",
        ],
    },
    "sdut-oop-7 答答租车系统（类的继承与多态 面向对象综合练习）": {
        "alt": r"""
import sys
CARS = {
    1: (5, 0.0, 800), 2: (5, 0.0, 400), 3: (5, 0.0, 800),
    4: (51, 0.0, 1300), 5: (55, 0.0, 1500),
    6: (5, 0.45, 500), 7: (5, 2.0, 450),
    8: (0, 3.0, 200), 9: (0, 25.0, 1500), 10: (0, 35.0, 2000),
}
d = list(map(int, sys.stdin.read().split()))
p = 0
out = []
while p < len(d):
    flag = d[p]
    p += 1
    if flag == 0:
        out.append("0 0.00 0")
        break
    n = d[p]
    p += 1
    seats = 0
    load = 0.0
    money = 0
    for _ in range(n):
        m, days = d[p], d[p + 1]
        p += 2
        s, l, r = CARS[m]
        seats += s * days
        load += l * days
        money += r * days
    out.append("%d %.2f %d" % (seats, load, money))
print("\n".join(out))
""",
        "tests": [
            "0\n",
            "1\n3\n6 2\n8 3\n10 1\n",
            "1\n10\n1 1\n2 1\n3 1\n4 1\n5 1\n6 1\n7 1\n8 1\n9 1\n10 1\n",
            "1\n2\n4 2\n5 3\n",
        ],
    },
}
