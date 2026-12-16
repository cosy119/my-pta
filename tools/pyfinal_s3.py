# -*- coding: utf-8 -*-
"""期末速成复习 · 编程题投喂数据（实验三）。"""

SPECS = {
    "sdut-字符串排序": {
        "alt": r"""
import sys
words = sys.stdin.readline().split()
sys.stdout.write(" ".join(sorted(words)) + "\n")
""",
        "tests": ["z a m\n", "apple Apple banana\n", "one\n", "b a c b a\n", "100 20 3 1000\n"],
    },
    "sdut-字符之比较大小": {
        "alt": r"""
import sys
chars = [chr(int(x)) for x in sys.stdin.read().split()]
sys.stdout.write("<".join(sorted(chars)) + "\n")
""",
        "tests": ["122 97 48\n", "51 50 49\n", "90 65 97\n", "100 100 100\n"],
    },
    "sdut-判断回文字符串": {
        "alt": r"""
raw = input()
clean = [c.lower() for c in raw if c.isalnum()]
print("yes" if clean == clean[::-1] else "no")
""",
        "tests": ["abc\n", "A1b2B1a\n", "0P\n", "Was it a car or a cat I saw?\n", "12321\n"],
    },
    "sdut-删除字符": {
        "alt": r"""
s = input().strip()
c = input().strip().lower()
print("result: " + "".join(ch for ch in s if ch.lower() != c))
""",
        "tests": ["abcdef\nc\n", "AbCdEf\nC\n", "hello\nz\n", "aaa\na\n", "  x y x  \n x \n"],
    },
    "sdut-逆序的N位数": {
        "alt": r"""
n = int(input().strip())
print(int(str(n)[::-1]))
""",
        "tests": ["1001\n", "1200\n", "9\n", "1000000000000000000\n", "10101\n"],
    },
    "sdut-输出字符串中最大字符及其索引位置": {
        "alt": r"""
s = input()
best = s[0]
pos = 0
for i, ch in enumerate(s):
    if ch >= best:
        best = ch
        pos = i
print("%s   %d" % (best, pos))
""",
        "tests": ["a b\n", "zzaz\n", "abcABC\n", "12345\n", "a\n"],
    },
    "sdut-计算多个字符串中最长的字符串长度": {
        "alt": r"""
n = int(input())
lens = [len(input().strip()) for _ in range(n)]
print("length=%d" % max(lens))
""",
        "tests": ["2\na\nabcdef\n", "3\n   abc\ndefgh\n  x\n", "1\nhello\n", "5\na\nbb\nccc\ndddd\ne\n"],
    },
    "sdut-十进制数转换成二进制后1和0的个数 ": {
        "alt": r"""
x = int(input())
b = format(x, "b")
print(b.count("1"), len(b) - b.count("1"))
""",
        "tests": ["0\n", "1\n", "255\n", "10\n", "1024\n", "123456789\n"],
    },
    "sdut-整数的二进制相加 ": {
        "alt": r"""
a = int(input())
b = int(input())
print(format(a, "08b"))
print(format(b, "08b"))
print("-" * 8)
print(format(a + b, "08b"))
""",
        "tests": ["0\n0\n", "63\n63\n", "1\n2\n", "15\n16\n"],
    },
    "sdut-汉明距离": {
        "alt": r"""
x, y = map(int, input().split())
z = x ^ y
d = 0
while z:
    d += z & 1
    z >>= 1
print(d)
""",
        "tests": ["0 0\n", "2147483647 0\n", "12345 54321\n", "255 0\n", "7 7\n"],
    },
    "sdut-输出一个字符串的字符的16-10-8-2进制数": {
        "alt": r"""
import re
s = input()
digits = "".join(re.findall(r"[0-9a-fA-F]", s)).lower()
if digits:
    n = int(digits, 16)
    print(f"{n:x} {n:d} {n:o} {n:b}")
else:
    print("0 0 0 0")
""",
        "tests": ["ZZZ\n", "0\n", "Ff\n", "1aZ\n", "xyzABC\n"],
    },
    "sdut-显示数字出现次数": {
        "alt": r"""
x = int(input())
c = input().strip().lower()
h = format(x, "x")
print(sum(1 for ch in h if ch == c))
""",
        "tests": ["84117512\n8\n", "46883310\ne\n", "255\nf\n", "16\n1\n", "0\n0\n", "12345\nf\n"],
    },
}
