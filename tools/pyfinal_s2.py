# -*- coding: utf-8 -*-
"""期末速成复习 · 编程题投喂数据（实验二）。"""

SPECS = {
    "sdut-sel-10 直角坐标系象限判断": {
        "alt": r"""
import sys
nums = list(map(int, sys.stdin.read().split()))
out = []
for i in range(0, len(nums), 2):
    x, y = nums[i], nums[i + 1]
    if x > 0:
        out.append("1" if y > 0 else "4")
    else:
        out.append("2" if y > 0 else "3")
print("\n".join(out))
""",
        "tests": ["1 1\n", "-1 1\n-1 -1\n", "1 -1\n2 2\n-3 4\n", "100 -1\n-100 -1\n"],
    },
    "sdut-sel-2 汽车超速罚款（选择结构）": {
        "alt": r"""
limit, speed = map(int, input().split())
d = speed - limit
if d <= 0:
    print("Congratulations, you are within the speed limit!")
else:
    fine = 100 if d <= 20 else (270 if d <= 30 else 500)
    print("You are speeding and your fine is %d." % fine)
""",
        "tests": ["40 40\n", "40 41\n", "100 121\n", "100 130\n", "100 131\n", "0 1\n"],
    },
    "sdut-运输计费问题": {
        "alt": r"""
w, s = map(float, input().split())
if s < 250:
    rate = 1.0
elif s < 500:
    rate = 0.98
elif s < 1000:
    rate = 0.95
elif s < 2000:
    rate = 0.92
elif s < 3000:
    rate = 0.90
else:
    rate = 0.85
print(round(w * s * rate))
""",
        "tests": [
            "1 249\n", "10 250\n", "10 499\n", "10 500\n",
            "10 1000\n", "10 2000\n", "10 3000\n", "100 10000\n",
        ],
    },
    "sdut-阶梯电价": {
        "alt": r"""
e, x = map(float, input().split())
if e <= 0:
    pay = 0.0
elif e <= 50:
    pay = 0.53 * e
else:
    pay = 26.5 + (e - 50) * (0.53 + x)
print("cost=%.2f" % pay)
""",
        "tests": ["0 0.1\n", "-5 0.05\n", "50 0.05\n", "51 0.05\n", "51.5 0.1\n", "1000 0.3\n"],
    },
    "sdut-分段计算居民水费": {
        "alt": r"""
x = float(input())
y = 4.0 * x / 3.0 if x <= 15 else 2.5 * x - 17.5
print("%.2f" % y)
""",
        "tests": ["0\n", "15\n", "15.1\n", "30\n", "0.5\n", "100\n"],
    },
    "sdut-循环-乘法运算": {
        "alt": r"""
n = int(input())
print("\n".join("%d*%d=%d" % (i, n, i * n) for i in range(1, n + 1)))
""",
        "tests": ["1\n", "2\n", "4\n", "10\n", "100\n"],
    },
    "sdut-求π的近似值": {
        "alt": r"""
import math
eps = float(input())
s = 0.0
k = 1
while 1.0 / (k * k) >= eps:
    s += 1.0 / (k * k)
    k += 1
print("%.6f" % math.sqrt(6.0 * s))
""",
        "tests": ["0.1\n", "0.01\n", "0.0001\n", "0.000001\n", "1\n"],
    },
    "sdut-求误差小于输入值的e的近似值": {
        "alt": r"""
err = float(input())
total = 1.0
fact = 1.0
k = 1
while True:
    fact *= k
    term = 1.0 / fact
    total += term
    if term < err:
        break
    k += 1
print("%.6f" % total)
""",
        "tests": ["0.1\n", "0.01\n", "0.001\n", "0.0001\n", "0.005\n"],
    },
    "sdut-入门-2 A+B for Input-Output Practice (II)": {
        "alt": r"""
import sys
d = list(map(int, sys.stdin.read().split()))
out = [str(d[1 + 2 * i] + d[2 + 2 * i]) for i in range(d[0])]
print("\n".join(out))
""",
        "tests": ["0\n", "1\n-5 5\n", "3\n100 200\n-1 -2\n0 0\n"],
    },
    "sdut0-入门-3 A+B for Input-Output Practice (III)": {
        "alt": r"""
import sys
d = list(map(int, sys.stdin.read().split()))
out = []
for i in range(0, len(d), 2):
    a, b = d[i], d[i + 1]
    if a == 0 and b == 0:
        break
    out.append(str(a + b))
print("\n".join(out))
""",
        "tests": ["0 0\n", "-5 3\n100 200\n0 0\n", "1 1\n2 2\n3 3\n0 0\n"],
    },
    "sdut-入门-4 A+B for Input-Output Practice (IV)": {
        "alt": r"""
import sys
out = []
for line in sys.stdin:
    v = list(map(int, line.split()))
    if not v or v[0] == 0:
        break
    out.append(str(sum(v[1:1 + v[0]])))
print("\n".join(out))
""",
        "tests": ["1 5\n2 -1 1\n0\n", "3 10 20 30\n0\n", "0\n", "1 -100\n0\n"],
    },
    "sdut-入门-5 A+B for Input-Output Practice (V)": {
        "alt": r"""
import sys
d = list(map(int, sys.stdin.read().split()))
p = 1
out = []
for _ in range(d[0]):
    m = d[p]
    p += 1
    out.append(str(sum(d[p:p + m])))
    p += m
print("\n".join(out))
""",
        "tests": ["0\n", "1\n3 1 2 3\n", "3\n1 100\n2 -1 1\n5 10 20 30 40 50\n"],
    },
    "sdut-九九乘法表": {
        "alt": r"""
import sys
for line in sys.stdin:
    if not line.strip():
        continue
    n = int(line)
    for i in range(1, n + 1):
        row = ""
        for j in range(1, i + 1):
            row += "%d*%d=%-2d " % (j, i, j * i)
        print(row.rstrip())
    print()
""",
        "tests": ["1\n", "4\n", "9\n", "2\n4\n"],
    },
    "sdut-平方数（I）": {
        "alt": r"""
import math
t = int(input())
out = []
for _ in range(t):
    a, b = map(int, input().split())
    lo, hi = min(a, b), max(a, b)
    first = 0 if lo == 0 else math.isqrt(lo - 1) + 1
    last = math.isqrt(hi)
    out.append(str(sum(k * k for k in range(first, last + 1))))
print("\n".join(out))
""",
        "tests": ["3\n1 4\n3 10\n17 20\n", "4\n0 0\n1 0\n10 1\n100000000 100000000\n", "2\n99999999 100000000\n5 5\n"],
    },
    "sdut-求交错序列前N项和": {
        "alt": r"""
n = int(input())
ans = 0.0
for k in range(1, n + 1):
    term = k / (2 * k - 1)
    ans += term if k % 2 else -term
print("%.3f" % ans)
""",
        "tests": ["1\n", "2\n", "10\n", "100\n", "999\n"],
    },
    "sdut-生成输入数的乘方表": {
        "alt": r"""
x, n = input().split()
x = float(x)
n = int(n)
for k in range(n + 1):
    print("%s**%d=%.2f" % (x, k, x ** k))
""",
        "tests": ["1 5\n", "0 3\n", "1.5 4\n", "2.50 3\n", "10 10\n"],
    },
    "sdut-水仙花数": {
        "alt": r"""
n = int(input())
out = []
for num in range(10 ** (n - 1), 10 ** n):
    if sum(int(d) ** n for d in str(num)) == num:
        out.append(str(num))
print("\n".join(out))
""",
        "tests": ["3\n", "4\n", "5\n"],
    },
    "sdut-最大公约数和最小公倍数": {
        "alt": r"""
import sys
import math
out = []
for line in sys.stdin:
    if not line.strip():
        continue
    a, b = map(int, line.split())
    out.append("%d %d" % (math.gcd(a, b), a // math.gcd(a, b) * b))
print("\n".join(out))
""",
        "tests": ["1 1\n", "1000 999\n", "12 18\n\n25 45\n", "7 13\n100 100\n"],
    },
    "sdut-求满足条件的斐波那契数": {
        "alt": r"""
n = int(input())
fib = [1, 1]
while fib[-1] <= n:
    fib.append(fib[-1] + fib[-2])
for x in fib:
    if x > n:
        print(x)
        break
""",
        "tests": ["10\n", "13\n", "100\n", "1000\n", "1000000\n"],
    },
    "sdut-冒泡排序中数据交换的次数": {
        "alt": r"""
t = int(input())
out = []
for _ in range(t):
    a = list(map(int, input().split()))
    n = a[0]
    v = a[1:1 + n]
    inv = sum(1 for i in range(n) for j in range(i + 1, n) if v[i] > v[j])
    out.append(str(inv))
print("\n".join(out))
""",
        "tests": ["1\n1 5\n", "2\n5 5 4 3 2 1\n4 2 2 1 1\n", "3\n3 3 2 1\n4 1 2 3 4\n5 1 3 2 5 4\n"],
    },
}
