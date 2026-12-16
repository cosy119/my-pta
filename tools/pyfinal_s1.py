# -*- coding: utf-8 -*-
"""期末速成复习 · 编程题投喂数据（实验一）。键 = PTA 题目标题。

- alt：第二套独立实现（verify_bank 双撞用），不许照抄参考解改变量名
- tests：额外测试输入（官方样例另由生成器从 PTA 配置里取，不写在这里）
"""

SPECS = {
    "sdut-入门-买糖果": {
        "alt": r"""
n = int(input().strip())
q, r = divmod(n * 10, 3)
print(q, r)
""",
        "tests": ["0\n", "1\n", "5\n", "10\n", "100\n"],
    },
    "sdut-入门-三个整数和、积与平均值": {
        "alt": r"""
import math
v = [int(x) for x in input().split()]
print(sum(v), math.prod(v), "%.2f" % (sum(v) / len(v)))
""",
        "tests": ["1 1 1\n", "10 20 30\n", "4 5 6\n", "9 9 9\n"],
    },
    "sdut-入门-转换字母": {
        "alt": r"""
c = input().strip()
print(chr(ord(c) - ord('a') + ord('A')))
""",
        "tests": ["z\n", "m\n", "b\n"],
    },
    "sdut-温度转换": {
        "alt": r"""
f = float(input())
print("%.2f" % ((f - 32) * 5 / 9))
""",
        "tests": ["212\n", "-40\n", "98.6\n", "0\n", "100\n"],
    },
    "sdut-oop-1 简单的复数运算": {
        "alt": r"""
import sys
lines = [ln for ln in sys.stdin.read().splitlines() if ln.strip()]
x, y = map(int, lines[0].split())
for ln in lines[1:]:
    a, b, op = map(int, ln.split())
    if op == 0:
        break
    if op == 1:
        x, y = x + a, y + b
    elif op == 2:
        x, y = x - a, y - b
    elif op == 3:
        x, y = x * a - y * b, x * b + y * a
print(x, y)
""",
        "tests": [
            "0 0\n1 2 1\n0 0 0\n",
            "2 3\n1 1 1\n2 4 2\n3 5 3\n0 0 0\n",
            "1 2\n-1 -2 3\n0 0 0\n",
            "5 -3\n2 7 3\n-1 4 2\n0 0 0\n",
        ],
    },
    "sdut-计算球体积": {
        "alt": r"""
import sys
PI = 3.1415926
out = []
for tok in sys.stdin.read().split():
    out.append("%.3f" % (4.0 / 3.0 * PI * float(tok) ** 3))
print("\n".join(out))
""",
        "tests": ["2\n", "0\n", "2.5\n", "1\n2\n3\n", "0.5\n10\n"],
    },
    "sdut-数据类型-1-求班级男女生比例": {
        "alt": r"""
n, m = map(int, input().split())
total = n + m
print("%.2f%% %.2f%%" % (n * 100.0 / total, m * 100.0 / total))
""",
        "tests": ["1 1\n", "1 3\n", "999 1\n", "7 3\n", "123 456\n"],
    },
    "sdut-常用类-骄傲的代价": {
        "alt": r"""
import sys
data = sys.stdin.read().split()
t = int(data[0])
out = []
for i in range(t):
    a = int(data[2 * i + 1])
    b = int(data[2 * i + 2])
    out.extend([
        "%d+%d=%d" % (a, b, a + b),
        "%d-%d=%d" % (a, b, a - b),
        "%d*%d=%d" % (a, b, a * b),
        "%d/%d=%d" % (a, b, a // b),
        "%d%%%d=%d" % (a, b, a % b),
    ])
print("\n".join(out))
""",
        "tests": [
            "1\n5 3\n",
            "2\n100 25\n7 10\n",
            "1\n12345678901234567890 9876543210\n",
            "2\n0 5\n9 4\n",
        ],
    },
    "sdut-求奇数分之一序列的前N项近似和": {
        "alt": r"""
import math
n = int(input())
total = 0.0
for k in range(n):
    total += 1.0 / (2 * k + 1)
print("sum≈" + str(math.ceil(total)))
""",
        "tests": ["1\n", "2\n", "10\n", "100\n", "1000\n"],
    },
    "sdut-求平方与倒数序列的近似和": {
        "alt": r"""
import math
m, n = map(int, input().split())
total = 0.0
for k in range(m, n + 1):
    total += k * k + 1.0 / k
print("sum≈" + str(math.floor(total)))
""",
        "tests": ["1 1\n", "1 5\n", "10 20\n", "100 100\n", "2 100\n"],
    },
}
