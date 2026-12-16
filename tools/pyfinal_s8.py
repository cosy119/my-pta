# -*- coding: utf-8 -*-
"""期末速成复习 · 编程/函数题投喂数据（实验八 异常）。

实验八共 7 道编程类题：6 道编程 + 1 道函数题（jmu-python-判断质数）。
ref = PTA 上已提交并通过的代码（函数题补上主程序）；
alt = 另写的第二套独立实现；samples = 官方样例（函数题无 official sample 数据，按题面抄录）。
"""

SPECS = {
    # ------------------------------------------------------------------ #
    # 函数题 1 道
    # ------------------------------------------------------------------ #
    "jmu-python-判断质数": {
        "ref": r"""
def isPrime(num):
    try:
        n = int(num)
    except (ValueError, TypeError):
        return False
    if n < 2:
        return False
    i = 2
    while i * i <= n:
        if n % i == 0:
            return False
        i = i + 1
    return True


num = input()
if isPrime(num):
    print('yes')
else:
    print('no')
""",
        "alt": r"""
import sys


def isPrime(num):
    try:
        v = int(num)
    except Exception:
        return False
    if v <= 1:
        return False
    if v <= 3:
        return True
    if v % 2 == 0 or v % 3 == 0:
        return False
    k = 5
    while k * k <= v:
        if v % k == 0 or v % (k + 2) == 0:
            return False
        k += 6
    return True


line = sys.stdin.readline().rstrip('\n')
print('yes' if isPrime(line) else 'no')
""",
        "samples": [("ab\n", "no\n"), ("1.1\n", "no\n"), ("11\n", "yes\n")],
        "tests": ["2\n", "4\n", "97\n", "-3\n", "0\n", " 7 \n"],
    },
    # ------------------------------------------------------------------ #
    # 编程 6 道
    # ------------------------------------------------------------------ #
    "try-except-else异常": {
        "ref": r"""
try:
    a = int(input())
    print('20除以%d的结果是: %.2f' % (a, 20 / a))
except ValueError:
    print('值错误，您必须输入数值')
except ZeroDivisionError:
    print('算术错误，您不能输入0')
else:
    print('没有出现异常')
""",
        "alt": r"""
import sys


def main():
    raw = sys.stdin.readline().strip()
    try:
        a = int(raw)
        if a == 0:
            raise ZeroDivisionError
    except ValueError:
        print('值错误，您必须输入数值')
    except ZeroDivisionError:
        print('算术错误，您不能输入0')
    else:
        print('20除以%d的结果是: %.2f' % (a, 20 / a))
        print('没有出现异常')


main()
""",
        "tests": ["4\n", "abc\n", "-5\n", "1\n", "2.5\n"],
    },
    "jmu-python-数据异常处理": {
        "ref": r"""
try:
    n = int(input())
    total = 0.0
    for i in range(n):
        total = total + float(input())
    avg = total / n
    print('正确')
    print('avg=%.2f' % avg)
except ValueError:
    print('数值错误')
except ZeroDivisionError:
    print('除0错误，n不能等0')
finally:
    print('程序结束')
""",
        "alt": r"""
import sys


def main():
    lines = sys.stdin.read().split('\n')
    idx = 0
    try:
        n = int(lines[idx].strip())
        idx += 1
        if n == 0:
            raise ZeroDivisionError
        vals = []
        for _ in range(n):
            vals.append(float(lines[idx].strip()))
            idx += 1
        avg = sum(vals) / n
    except ValueError:
        print('数值错误')
    except ZeroDivisionError:
        print('除0错误，n不能等0')
    else:
        print('正确')
        print('avg=%.2f' % avg)
    finally:
        print('程序结束')


main()
""",
        "tests": ["2\n10\n20\n", "1\nx\n", "1\n-5\n", "4\n1\n2\n3\n4\n"],
    },
    "jmu-python-字符串异常处理": {
        "ref": r"""
try:
    s = input()
    i = int(input())
    print(s[i])
except ValueError:
    print('下标要整数')
except IndexError:
    print('下标越界')
""",
        "alt": r"""
s = input()
raw = input()
try:
    idx = int(raw)
except ValueError:
    print('下标要整数')
else:
    if -len(s) <= idx < len(s):
        print(s[idx])
    else:
        print('下标越界')
""",
        "tests": ["hello\n0\n", "python\n-1\n", "python\n6\n", "python\n1.5\n", "abc\n 2 \n"],
    },
    "jmu-python-简单计算器": {
        "ref": r"""
n = int(input())
for i in range(n):
    s = input()
    try:
        print('%.2f' % eval(s))
    except Exception as e:
        print(type(e).__name__)
""",
        "alt": r"""
import sys


def calc(expr):
    try:
        val = eval(expr)
        return '%.2f' % val
    except Exception as err:
        return err.__class__.__name__


lines = sys.stdin.read().splitlines()
n = int(lines[0].strip())
print('\n'.join(calc(lines[i + 1]) for i in range(n)))
""",
        "tests": ["4\n10/4\n3-5\n2*(3+4)\n10**-1\n", "3\n1+\n1/0\nx\n", "2\n'abc'\n1+1\n", "1\n2**0.5\n"],
    },
    "jmu-python-异常-学生成绩处理基本版": {
        "ref": r"""
n = int(input())
total = 0
count = 0
ok = True
for i in range(n):
    s = input()
    try:
        v = int(s.strip())
    except ValueError:
        print('Error for data "%s"! Break' % s)
        ok = False
        break
    total = total + v
    count = count + 1
if ok:
    print('All OK')
    print('avg grade = %.2f' % (total / count))
print('Process Completed')
""",
        "alt": r"""
import sys


def main():
    lines = sys.stdin.read().split('\n')
    n = int(lines[0].strip())
    nums = []
    err = None
    for k in range(1, n + 1):
        raw = lines[k] if k < len(lines) else ''
        try:
            nums.append(int(raw.strip()))
        except ValueError:
            err = raw
            break
    if err is None:
        print('All OK')
        print('avg grade = %.2f' % (sum(nums) / len(nums)))
    else:
        print('Error for data "%s"! Break' % err)
    print('Process Completed')


main()
""",
        "tests": ["2\n10\n20\n", "3\n  -5  \n5\n15\n", "2\n1\nx y\n", "1\n1.5\n", "4\n  \n1\n2\n3\n"],
    },
    "jmu-python-异常-学生成绩处理中级版": {
        "ref": r"""
n = int(input())
total = 0
count = 0
ok = True
while count < n:
    s = input()
    try:
        v = int(s.strip())
    except ValueError:
        print('Error for data %s! Reinput' % s)
        ok = False
        continue
    total = total + v
    count = count + 1
if ok:
    print('All OK')
print('avg grade = %.2f' % (total / count))
""",
        "alt": r"""
import sys


def main():
    lines = sys.stdin.read().split('\n')
    n = int(lines[0].strip())
    idx = 1
    vals = []
    had_err = False
    while len(vals) < n:
        raw = lines[idx] if idx < len(lines) else ''
        idx += 1
        try:
            vals.append(int(raw.strip()))
        except ValueError:
            print('Error for data %s! Reinput' % raw)
            had_err = True
    if not had_err:
        print('All OK')
    print('avg grade = %.2f' % (sum(vals) / len(vals)))


main()
""",
        "tests": ["2\n10\n20\n", "3\nx\n1\n2\n3\n", "2\n1.5\n2\n3\n", "4\n-1\n-2\n  4  \n0\n"],
    },
}
