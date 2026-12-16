# -*- coding: utf-8 -*-
"""期末速成复习 · 编程题投喂数据（实验四）。"""

SPECS = {
    "sdut-ASCII码排序": {
        "alt": r"""
import sys
out = []
for line in sys.stdin:
    s = line.strip()
    if s:
        out.append(" ".join(sorted(s)))
print("\n".join(out))
""",
        "tests": [
            "Input1231\nqwe1321\nasddsfadsfadsf\nzxc1321132dsfa\nabcABCDFdefgDEFGHIJhijakfdsadsf;dsa\n",
            "cba\n", "Zz09\n", "a\n",
        ],
    },
    "sdut-数据逆序": {
        "alt": r"""
import sys
out = []
for line in sys.stdin:
    parts = line.split()
    if parts:
        out.append(" ".join(reversed(parts)))
print("\n".join(out))
""",
        "tests": ["1 2 3\n", "-1 0 1 00\n", "7\n", "a b c d\n"],
    },
    "sdut-统计身高超过平均值的学生": {
        "alt": r"""
nums = [int(x) for x in input().split()]
avg = sum(nums) / len(nums)
print("".join("%d " % x for x in nums if x > avg))
""",
        "tests": ["150 150 151\n", "160 170 180 190\n", "100\n", "120 130 140 150 160\n"],
    },
    "sdut-求整数的位数及各位数字之和": {
        "alt": r"""
s = input().strip()
print(len(s), sum(ord(c) - 48 for c in s))
""",
        "tests": ["1\n", "999999999\n", "100000\n", "12345678901234567890\n"],
    },
    "sdut-字母替换": {
        "alt": r"""
s = input()
table = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ",
                      "ZYXWVUTSRQPONMLKJIHGFEDCBA")
print(s.translate(table))
""",
        "tests": ["ABC XYZ\n", "Hello, World!\n", "Z\n", "abcdefghijklmnopqrstuvwxyz\n", "AZaz\n"],
    },
    "sdut-输出字母在字符串中位置索引": {
        "alt": r"""
s = input()
c1, c2 = input().split()
for i in range(len(s) - 1, -1, -1):
    ch = s[i]
    if ch == c1 or ch == c2:
        print(i, ch)
""",
        "tests": ["aaaa\na a\n", "ab\nb a\n", "banana\nn a\n", "xyz\nq q\n"],
    },
    "sdut- 输出10个不重复的英文字母": {
        "alt": r"""
s = input()
seen = set()
picked = []
for ch in s:
    if ch.isalpha():
        k = ch.lower()
        if k not in seen:
            seen.add(k)
            picked.append(ch)
if len(picked) >= 10:
    print("".join(picked[:10]))
else:
    print("not found")
""",
        "tests": [
            "abcdefghij\n",
            "AbCdEfGhIjKl\n",
            "abcdeABCDE\n",
            "a1b2c3d4e5f6g7h8i9j0\n",
            "hello\n",
        ],
    },
    "sdut-判断两个字符串是否为变位词": {
        "alt": r"""
from collections import Counter
a = input().lower()
b = input().lower()
print("yes" if Counter(a) == Counter(b) else "no")
""",
        "tests": [
            "heart\nearth\n",
            "aab\nabb\n",
            "listen\nsilent\n",
            "Dormitory\ndirty room\n",
            "a  b\nab \n",
        ],
    },
    "sdut-猴子选大王": {
        "alt": r"""
n = int(input())
monkeys = list(range(1, n + 1))
idx = 0
while len(monkeys) > 1:
    idx = (idx + 2) % len(monkeys)
    monkeys.pop(idx)
print(monkeys[0])
""",
        "tests": ["1\n", "2\n", "3\n", "10\n", "100\n", "1000\n"],
    },
    "sdut-找出两组数据中非公共元素": {
        "alt": r"""
a = input().split()
b = input().split()
sa, sb = set(a), set(b)
out = [x for x in a if x not in sb] + [x for x in b if x not in sa]
print(" ".join(out))
""",
        "tests": ["1 2 2\n2 3 3\n", "a b c\nc d e\n", "1 2 3\n1 2 3 4\n", "x x y\ny z\n"],
    },
    "sdut-矩阵行、列、对角线和的最大值": {
        "alt": r"""
v = list(map(int, input().split()))
best = -10**18
for r in range(3):
    best = max(best, sum(v[r * 3:r * 3 + 3]))
for c in range(3):
    best = max(best, sum(v[c::3]))
best = max(best, v[0] + v[4] + v[8], v[2] + v[4] + v[6])
print(best)
""",
        "tests": [
            "0 0 0 0 0 0 0 0 0\n",
            "1 2 3 4 5 6 7 8 9\n",
            "-1 -2 -3\n-4 -5 -6\n-7 -8 -9\n".replace("\n", " ") + "\n",
            "9 1 1 1 9 1 1 1 9\n",
            "1 1 1 1 9 1 1 1 1\n",
        ],
    },
    "sdut-打印显示直角字母图形": {
        "alt": r"""
n = int(input())
for i in range(1, n + 1):
    print("".join(chr(65 + j) for j in range(i)))
""",
        "tests": ["1\n", "2\n", "7\n", "10\n"],
    },
    "sdut-array2-5 打印“杨辉三角“ 品中国数学史 增民族自豪感（2）": {
        "alt": r"""
import math
n = int(input())
for i in range(n):
    row = [math.comb(i, j) for j in range(i + 1)]
    print("  " * (n - 1 - i) + "".join("%-4d" % x for x in row))
""",
        "tests": ["1\n", "2\n", "3\n", "5\n", "6\n", "13\n"],
    },
    "sdut-列表去重": {
        "alt": r"""
import ast
lst = ast.literal_eval(input().strip())
out = []
for x in lst:
    if x not in out:
        out.append(x)
print(" ".join(str(x) for x in out))
""",
        "tests": [
            "[1,2,1,3,2]\n",
            '["a","b","a","c"]\n',
            "[5]\n",
            '[1,"1",1.0,"1"]\n',
            "[3,3,2,1,3,2]\n",
        ],
    },
    "sdut-期末考试之排名次": {
        "alt": r"""
n = int(input())
vals = []
for _ in range(n):
    vals.append(sum(map(int, input().split())))
print("\n".join(map(str, sorted(vals, reverse=True))))
""",
        "tests": ["1\n1 2 3\n", "4\n0 0 0\n100 100 100\n50 50 50\n100 0 100\n", "5\n1 1 1\n2 2 2\n3 3 3\n4 4 4\n5 5 5\n"],
    },
    "sdut- 矩阵转置(II)": {
        "alt": r"""
import sys
v = list(map(int, sys.stdin.read().split()))
m, n = v[0], v[1]
a = v[2:]
for j in range(n):
    print(" ".join(str(a[i * n + j]) for i in range(m)))
""",
        "tests": [
            "2 2\n1 2\n3 4\n",
            "2 3\n1 2 3\n4 5 6\n",
            "3 2\n1 2\n3 4\n5 6\n",
            "3 5\n1 2 3 4 5\n1 2 3 4 5\n1 2 3 4 5\n",
        ],
    },
    "sdut-对称矩阵的判定": {
        "alt": r"""
import sys
data = list(map(int, sys.stdin.read().split()))
p = 0
out = []
while p < len(data):
    n = data[p]
    p += 1
    if n == 0:
        break
    rows = [data[p + i * n:p + (i + 1) * n] for i in range(n)]
    p += n * n
    ok = all(rows[i][j] == rows[j][i] for i in range(n) for j in range(n))
    out.append("yes" if ok else "no")
print("\n".join(out))
""",
        "tests": [
            "1\n5\n0\n",
            "2\n1 2\n2 1\n0\n",
            "2\n1 2\n3 4\n0\n",
            "3\n6 3 12\n3 18 8\n12 8 7\n3\n6 9 12\n3 5 8\n12 6 3\n0\n",
        ],
    },
    "sdut-查验身份证": {
        "alt": r"""
W = [7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2]
M = "10X98765432"
n = int(input())
bad = []
for _ in range(n):
    s = input().strip()
    if len(s) != 18 or any(c < "0" or c > "9" for c in s[:17]):
        bad.append(s)
        continue
    z = sum(int(s[i]) * W[i] for i in range(17)) % 11
    if s[17].upper() != M[z]:
        bad.append(s)
print("\n".join(bad) if bad else "All passed")
""",
        "tests": [
            "1\n320124198808240056\n",
            "3\n110108196711301862\n320124198808240056\n320124198808240057\n",
            "2\n12010X198901011234\n110108196711301862\n",
            "2\n123\n32012419880824005X\n",
            "4\n320124198808240056\n12010X198901011234\n110108196711301866\n37070419881216001X\n",
        ],
    },
    "sdut-统计两个字符串中相同的字符个数": {
        "alt": r"""
a = set(input().strip())
b = set(input().strip())
print(sum(1 for ch in a if ch in b))
""",
        "tests": ["abc\nabc\n", "aabb\nbbcc\n", "abc\nxyz\n", "Aa\naa\n", "a b\nb c\n"],
    },
    "sdut-分析每队活动投票情况": {
        "alt": r"""
votes = set()
for tok in input().replace(" ", "").split(","):
    if tok:
        votes.add(int(tok))
first = [str(i) for i in range(1, 6) if i not in votes]
second = [str(i) for i in range(6, 11) if i not in votes]
print(" ".join(first))
print(" ".join(second))
""",
        "tests": [
            "1,2,3,4,5,6,7,8,9,10\n",
            "6,7,8,9,10\n",
            "1,1,2,2,3,3,3\n",
            "10,9,8,7,6,5,4,3,2,1\n",
        ],
    },
    "sdut-统计字符在字符串中出现的次数": {
        "alt": r"""
s = input().rstrip("\r\n")
c = input().strip()
if not c:
    c = " "
print(sum(1 for ch in s if ch == c))
""",
        "tests": ["hello world\no\n", "a b c\n \n", "abcdef\nz\n", "aaaa\na\n"],
    },
    "sdut-四则运算（用字典实现）": {
        "alt": r"""
a = float(input())
op = input().strip()
b = float(input())
if op == "+":
    r = a + b
elif op == "-":
    r = a - b
elif op == "*":
    r = a * b
else:
    if b == 0:
        print("divided by zero")
        raise SystemExit
    r = a / b
print("%.2f" % r)
""",
        "tests": ["2\n+\n3\n", "7\n-\n12\n", "2.5\n*\n4\n", "0\n/\n5\n", "1\n/\n0\n", "-7\n/\n2\n"],
    },
    "sdut-统计工龄": {
        "alt": r"""
import sys
from collections import Counter
d = list(map(int, sys.stdin.read().split()))
n = d[0]
cnt = Counter(d[1:1 + n])
print("\n".join("%d:%d" % (k, cnt[k]) for k in sorted(cnt)))
""",
        "tests": ["1\n0\n", "5\n50\n50\n1\n50\n1\n", "4\n0 0 0 0\n"],
    },
    "sdut-字典合并": {
        "alt": r"""
import ast
d1 = ast.literal_eval(input().strip())
d2 = ast.literal_eval(input().strip())
res = dict(d1)
for k, v in d2.items():
    res[k] = res.get(k, 0) + v
def order(k):
    return k if isinstance(k, int) else ord(k)
for k in sorted(res, key=order):
    if isinstance(k, str):
        print("'%s':%d" % (k, res[k]))
    else:
        print("%d:%d" % (k, res[k]))
""",
        "tests": [
            '{"b":1,"a":2}\n{"a":3}\n',
            '{"0":4}\n{2:3,9:1}\n',
            '{1:1}\n{"1":2}\n',
            '{"z":10}\n{"z":-5}\n',
        ],
    },
    "sdut-集合相等问题": {
        "alt": r"""
import sys
d = sys.stdin.read().split()
n = int(d[0])
a = sorted(d[1:1 + n])
b = sorted(d[1 + n:1 + 2 * n])
print("YES" if a == b else "NO")
""",
        "tests": ["1\n5\n5\n", "3\n1 2 3\n3 2 1\n", "3\n1 2 3\n1 2 4\n", "5\n9 8 7 6 5\n5 6 7 8 0\n"],
    },
    "sdut-植物与颜色": {
        "alt": r"""
mapping = [
    ("red", "Rose"), ("orange", "Poppies"), ("yellow", "Sunflower"),
    ("green", "Grass"), ("blue", "Bluebells"), ("violet", "Violets"),
]
lookup = dict(mapping)
import sys
d = sys.stdin.read().split()
n = int(d[0])
out = []
for c in d[1:1 + n]:
    if c in lookup:
        out.append("%s are %s." % (lookup[c], c))
    else:
        out.append("I don't know about the color %s." % c)
print("\n".join(out))
""",
        "tests": [
            "6\nred\norange\nyellow\ngreen\nblue\nviolet\n",
            "2\nblack\nwhite\n",
            "1\nRED\n",
            "3\nviolet\nviolet\nred\n",
        ],
    },
    "sdut-众数": {
        "alt": r"""
import sys
from collections import Counter
d = list(map(int, sys.stdin.read().split()))
p = 0
out = []
while p < len(d):
    n = d[p]
    p += 1
    arr = d[p:p + n]
    p += n
    x, c = Counter(arr).most_common(1)[0]
    out.append("%d %d" % (x, c))
print("\n".join(out))
""",
        "tests": ["1\n5\n", "6\n4 4 1 2 3 4\n", "3\n0 0 9\n4\n5 5 5 1\n", "5\n1 2 3 4 5\n"],
    },
}
