# -*- coding: utf-8 -*-
"""期末速成复习 · 编程/程序填空/函数题投喂数据（实验五）。

程序填空题（FILL_IN_THE_BLANK_FOR_PROGRAMMING）与函数题（CODE_COMPLETION）
都转成「完整程序 + 标准输入输出」的本地编程题：ref 是补全后的完整程序，
alt 是第二套独立实现。
"""

SPECS = {
    # ------------------------------------------------------------------ #
    # 程序填空题 4 道（原 PTA 填空题转完整编程题）
    # ------------------------------------------------------------------ #
    "sdut-fun-平方数（II）": {
        "ref": r"""
import math
def fun(x):
    return int(math.sqrt(x))**2==x
n=int(input())
for i in range(n):
    a,b=map(int,input().split())
    if a>b:
        a,b=b,a
    f1=filter(fun,range(a,b+1))
    lst=list(f1)
    print(sum(lst))
""",
        "alt": r"""
import sys, math
data = list(map(int, sys.stdin.buffer.read().split()))
t = data[0]
p = 1
out = []
for _ in range(t):
    a, b = data[p], data[p + 1]
    p += 2
    lo, hi = (a, b) if a <= b else (b, a)
    start = 0 if lo == 0 else math.isqrt(lo - 1) + 1
    end = math.isqrt(hi)
    out.append(str(sum(k * k for k in range(start, end + 1))))
print("\n".join(out))
""",
        "samples": [("3\n1 4\n3 10\n17 20\n", "5\n13\n0\n")],
        "tests": ["4\n0 0\n10 3\n1 1\n100000000 100000000\n", "2\n99999999 100000000\n2 3\n"],
    },
    "sdut-fun-平方数（III）": {
        "ref": r"""
import math
n=int(input())
for i in range(n):
    a,b=map(int,input().split())
    if a>b:
        a,b=b,a
    f1=filter(lambda x:int(math.sqrt(x))**2==x, range(a,b+1))
    print(sum(f1))
""",
        "alt": r"""
n = int(input())
out = []
for _ in range(n):
    a, b = map(int, input().split())
    lo, hi = min(a, b), max(a, b)
    s = 0
    k = 0
    while k * k <= hi:
        if k * k >= lo:
            s += k * k
        k += 1
    out.append(str(s))
print("\n".join(out))
""",
        "samples": [("3\n1 4\n3 10\n17 20\n", "5\n13\n0\n")],
        "tests": ["4\n0 0\n10 3\n1 1\n10000 10000\n", "2\n99 101\n25 25\n"],
    },
    "sdut-fun-奇数数字之和（II）": {
        "ref": r"""
def fun(x):
    return x%2!=0
while True:
    try:
        m=map(int,input().split())
        f1=filter(fun,m)
        print(sum(f1))
    except:
        break
""",
        "alt": r"""
import sys
for line in sys.stdin:
    vals = [int(x) for x in line.split()]
    if vals:
        print(sum(x for x in vals if x % 2 != 0))
""",
        "samples": [("1 2 3\n1 2 3 4 5\n", "4\n9\n")],
        "tests": ["-5 -4 -3 -2 -1\n", "2 4 6 8\n", "0\n", "99 -99 100 -100 1\n"],
    },
    "sdut-fun-奇数数字之和（III）": {
        "ref": r"""
while True:
    try:
        m=map(int,input().split())
        f1=filter(lambda x:x%2!=0, m)
        print(sum(f1))
    except:
        break
""",
        "alt": r"""
import sys
out = []
for line in sys.stdin:
    total = 0
    for tok in line.split():
        x = int(tok)
        if x % 2:
            total += x
    out.append(str(total))
print("\n".join(out))
""",
        "samples": [("1 2 3\n1 2 3 4 5\n", "4\n9\n")],
        "tests": ["7\n", "-1 -2 -3\n", "10 20 30\n", "1 -1 2 -2 3\n"],
    },
    # ------------------------------------------------------------------ #
    # 函数题 6 道（CODE_COMPLETION 转完整编程题）
    # ------------------------------------------------------------------ #
    "sdut-使用函数求a+aa+aaa++⋯+aa.....aaa(n个a）之和。": {
        "ref": r"""
def fn(a,n):
    s=0
    t=0
    for i in range(n):
        t=t*10+a
        s=s+t
    return s
a,b=input().split()
s=fn(int(a),int(b))
print(s)
""",
        "alt": r"""
def fn(a, n):
    return sum(int(str(a) * k) for k in range(1, n + 1))
a, b = input().split()
print(fn(int(a), int(b)))
""",
        "samples": [("2 3\n", "246\n")],
        "tests": ["1 1\n", "3 4\n", "9 9\n", "5 5\n"],
    },
    "sdut-使用函数求区域内的素数之和": {
        "ref": r"""
def prime(p):
    if p<2:
        return False
    i=2
    while i*i<=p:
        if p%i==0:
            return False
        i=i+1
    return True
def PrimeSum(m,n):
    s=0
    for x in range(m,n+1):
        if prime(x):
            s=s+x
    return s
m,n=input().split()
m=int(m)
n=int(n)
print(PrimeSum(m,n))
""",
        "alt": r"""
def prime(p):
    if p < 2:
        return False
    d = 2
    while d * d <= p:
        if p % d == 0:
            return False
        d += 1
    return True
def PrimeSum(m, n):
    return sum(x for x in range(m, n + 1) if prime(x))
m, n = input().split()
print(PrimeSum(int(m), int(n)))
""",
        "samples": [("1 10\n", "17\n")],
        "tests": ["2 2\n", "1 1\n", "10 20\n", "1 100\n", "97 97\n"],
    },
    "sdut-使用函数统计数字字符在某数字中出现的个数": {
        "ref": r"""
def CountDigit(number,digit):
    s=str(abs(number))
    return s.count(str(digit))
number,digit=input().split()
number=int(number)
digit=int(digit)
count=CountDigit(number,digit )
print("Number of digit {} in {}:{}".format(digit, number, count))
""",
        "alt": r"""
def CountDigit(number, digit):
    n = abs(number)
    c = 0
    if n == 0:
        return 1 if digit == 0 else 0
    while n > 0:
        if n % 10 == digit:
            c += 1
        n //= 10
    return c
number, digit = input().split()
number = int(number)
digit = int(digit)
count = CountDigit(number, digit)
print("Number of digit {} in {}:{}".format(digit, number, count))
""",
        "samples": [("-21252 2\n", "Number of digit 2 in -21252:3\n")],
        "tests": ["12321 1\n", "567 9\n", "-999 9\n", "100000 1\n", "0 1\n"],
    },
    "sdut-使用函数输出Fibonacci数列的值与指定范围内Fibonacci数值的个数": {
        "ref": r"""
def fib(n):
    if n<2:
        return 1
    a=1
    b=1
    i=2
    while i<=n:
        a,b=b,a+b
        i=i+1
    return b
def fibs(a,b):
    lst=[]
    x=1
    y=1
    while x<=b:
        if x>=a:
            lst.append(x)
        x,y=y,x+y
    return lst
n,a,b=input().split()
n=int(n)
a=int(a)
b=int(b)
fb=fib(n)
print("fib({0}) = {1}".format(n,fb))
fiblist=fibs(a, b)
print(len(fiblist))
""",
        "alt": r"""
def fib(n):
    x, y = 1, 1
    for _ in range(n):
        x, y = y, x + y
    return x

def fibs(a, b):
    seq = [1, 1]
    while seq[-1] <= b:
        seq.append(seq[-1] + seq[-2])
    return [x for x in seq if a <= x <= b]

n, a, b = input().split()
n, a, b = int(n), int(a), int(b)
print("fib({0}) = {1}".format(n, fib(n)))
print(len(fibs(a, b)))
""",
        "samples": [("6 20 100\n", "fib(6) = 13\n4\n")],
        "tests": ["0 1 1\n", "1 2 10\n", "10 100 1000\n", "7 1 5\n", "2 100000 100000\n"],
    },
    "sdut-利用函数得到缩写词": {
        "ref": r"""
def acronym(phrase):
    s=''
    for w in phrase.split():
        s=s+w[0].upper()
    return s
phrase=input()
print(acronym(phrase))
""",
        "alt": r"""
def acronym(phrase):
    return "".join(w[0].upper() for w in phrase.split())
phrase = input()
print(acronym(phrase))
""",
        "samples": [("central  processing  unit\n", "CPU\n")],
        "tests": ["random access memory\n", "  leading spaces here\n", "a\n", "to be or not to be\n"],
    },
    "sdut-求嵌套列表的平均值": {
        "ref": r"""
def Avg(lst):
    res=[]
    for x in lst:
        res.append(sum(x)/len(x))
    return res
lst=eval(input())
result=Avg(lst)
for value in result:
    print("{:.1f}".format(value),end=" ")
""",
        "alt": r"""
def Avg(lst):
    return [sum(row) / len(row) for row in lst]
lst = eval(input())
result = Avg(lst)
for value in result:
    print("{:.1f}".format(value), end=" ")
""",
        "samples": [("[[95,92,80],[66,75,40],[89,72,100,91]]\n", "89.0 60.3 88.0\n")],
        "tests": ["[[1]]\n", "[[1,2],[3,4,5]]\n", "[[-1,-2,-3]]\n", "[[10,20,30,40]]\n"],
    },
    # ------------------------------------------------------------------ #
    # 编程题 7 道
    # ------------------------------------------------------------------ #
    "sdut-求全排列": {
        "alt": r"""
def dfs(rest, path):
    if not rest:
        print("".join(str(x) for x in path))
        return
    for i in range(len(rest)):
        dfs(rest[:i] + rest[i + 1:], path + [rest[i]])

n = int(input())
dfs(list(range(1, n + 1)), [])
""",
        "tests": ["4\n", "5\n"],
    },
    "sdut-列表数字元素加权和(2)": {
        "alt": r"""
def total(lst, depth):
    s = 0
    for x in lst:
        if type(x) is list:
            s += total(x, depth + 1)
        else:
            s += x * depth
    return s

print(total(eval(input()), 1))
""",
        "tests": ["[1,2,3]\n", "[[1,2],[3,[4]]]\n", "[[]]\n", "[5]\n", "[1,[2,[3,[4,[5]]]]]\n"],
    },
    "sdut-列表或元组的数字元素求和（yeild)": {
        "alt": r"""
def total(x):
    if isinstance(x, bool):
        return 0
    if isinstance(x, (int, float)):
        return x
    if isinstance(x, (list, tuple)):
        return sum(total(y) for y in x)
    return 0

print(total(eval(input())))
""",
        "tests": ["[1,[2,(3,4)],\"5\",True]\n", "(1,2,[3,(\"x\",4.5)])\n", "[]\n", "[True,False,[1.5,2]]\n"],
    },
    "sdut-学生互助组队": {
        "alt": r"""
n = int(input())
sex = []
name = []
for _ in range(n):
    s, nm = input().split()
    sex.append(int(s))
    name.append(nm)
used = [False] * n
boys = [i for i in range(n) if sex[i] == 1]
girls = [i for i in range(n) if sex[i] == 0]
for i in range(n):
    if used[i]:
        continue
    pool = girls if sex[i] == 1 else boys
    while pool and (used[pool[-1]] or pool[-1] < i):
        pool.pop()
    j = pool.pop()
    used[i] = used[j] = True
    print(name[i], name[j])
""",
        "tests": [
            "4\n0 A\n0 B\n1 C\n1 D\n",
            "4\n1 A\n0 B\n1 C\n0 D\n",
            "6\n1 A\n1 B\n1 C\n0 D\n0 E\n0 F\n",
            "2\n0 G\n1 H\n",
        ],
    },
    "sdut-求指定层的元素个数": {
        "alt": r"""
lst = eval(input())
k = int(input())
level = [lst]
for _ in range(k):
    nxt = []
    for x in level:
        if type(x) is list:
            nxt.extend(x)
    level = nxt
print(len(level))
""",
        "tests": [
            "[1,2,[3,4,[5,6],7],8]\n1\n",
            "[1,2,[3,4,[5,6],7],8]\n2\n",
            "[1,2,[3,4,[5,6],7],8]\n4\n",
            "[1,[2,[3,[4]]]]\n4\n",
            "[1,[2]]\n3\n",
        ],
    },
    "sdut-oop-8 分数四则运算": {
        "alt": r"""
import re
from fractions import Fraction
n = int(input())
pat = re.compile(r"^(\d+)/(\d+)([+\-*\\])(\d+)/(\d+)$")
ops = {
    "+": lambda x, y: x + y,
    "-": lambda x, y: x - y,
    "*": lambda x, y: x * y,
    "\\": lambda x, y: x / y,
}
out = []
for _ in range(n):
    m = pat.match(input().strip())
    a, b, op, c, d = m.groups()
    x = Fraction(int(a), int(b))
    y = Fraction(int(c), int(d))
    out.append(str(ops[op](x, y)))
print("\n".join(out))
""",
        "tests": [
            "3\n2/4+1/4\n1/2-2/4\n3/4*4/3\n",
            "3\n1/3\\2/1\n0/5+0/3\n7/8-1/8\n",
            "2\n1000000000/3+1/3\n5/2-3/2\n",
            "4\n-0/5+1/2\n".replace("-0/5+1/2", "2/3*3/2") + "1/9\\1/3\n0/1*9/9\n8/12-2/12\n",
        ],
    },
    "sdut-分数加减法": {
        "alt": r"""
import re
import sys
from math import gcd
out = []
for line in sys.stdin:
    m = re.match(r"^(\d+)/(\d+)([+-])(\d+)/(\d+)$", line.strip())
    if not m:
        continue
    a, b, op, c, d = m.group(1), int(m.group(2)), m.group(3), int(m.group(4)), int(m.group(5))
    a = int(a)
    num = a * d + c * b if op == "+" else a * d - c * b
    den = b * d
    if num == 0:
        out.append("0")
        continue
    g = gcd(abs(num), den)
    num //= g
    den //= g
    out.append(str(num) if den == 1 else "%d/%d" % (num, den))
print("\n".join(out))
""",
        "tests": [
            "0/5+0/3\n",
            "1/2+1/3\n8/9-1/9\n",
            "9/9-9/9\n1/2-1/3\n",
            "7/8-5/8\n2/3+1/3\n",
        ],
    },
}
