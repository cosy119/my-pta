"""前端判题驱动 —— Node 与浏览器共用同一份。

和 `app/judge/runner_python.py` 的区别**只有一个**：

| | 现有后端 | 这里 |
|---|---|---|
| 怎么执行 | 起子进程 `python main.py` | 同一个解释器里 `exec()` |
| stdin/stdout | 真实管道 | UTF-8 字节流包装为文本输入，限长文本输出 |
| 判题口径 | `compare.compare()` | **同一份 `compare.py`，原样 import** |

也就是说：**判题口径零重写**，只有「执行方式」换了。这样前端判出来的
AC/WA 才和后端一致 —— 换个口径重写一遍，两边必然对不上。

为什么返回 JSON 字符串而不是 dict：跨 JS/Python 传参时，字符串最不容易踩
类型转换的坑（dict → PyProxy 还要手动 toJs）。
"""
from __future__ import annotations

import io
import json
import sys
import time
import traceback

import compare as _cmp

SRC_NAME = "main.py"
MAX_OUTPUT = 1024 * 1024


class OutputLimitError(Exception):
    pass


class CappedStringIO(io.StringIO):
    def __init__(self):
        super().__init__()
        self.size = 0

    def write(self, text):
        self.size += len(text.encode("utf-8"))
        if self.size > MAX_OUTPUT:
            raise OutputLimitError("输出超过 1 MB")
        return super().write(text)


def _execute(source: str) -> tuple[str, str]:
    try:
        code = compile(source, SRC_NAME, "exec")
    except SyntaxError:
        return "CE", traceback.format_exc()
    except ValueError as exc:
        return "CE", "SyntaxError: %s" % exc

    try:
        exec(code, {"__name__": "__main__", "__file__": SRC_NAME})
    except SystemExit as exc:
        # 只有正常退出可以进入答案比对，非整数退出信息按 Python 约定返回 1。
        if exc.code is not None:
            numeric = isinstance(exc.code, int)
            status = int(exc.code) if numeric else 1
            if status:
                if not numeric:
                    print(exc.code, file=sys.stderr)
                return "RE", f"进程以退出码 {status} 结束"
    except OutputLimitError as exc:
        return "OLE", str(exc)
    except BaseException:
        return "RE", traceback.format_exc()
    return "OK", ""


def run_code(source: str, stdin_text: str) -> dict:
    """执行源码并捕获输出。各测试点共享解释器，标准流必须在退出时恢复。"""
    saved = (sys.stdin, sys.stdout, sys.stderr)
    out_buf = CappedStringIO()
    err_buf = CappedStringIO()
    # input()、sys.stdin.readline() 和 sys.stdin.buffer.read() 共用同一份输入。
    stdin = io.TextIOWrapper(io.BytesIO(stdin_text.encode("utf-8")), encoding="utf-8")
    try:
        sys.stdin, sys.stdout, sys.stderr = stdin, out_buf, err_buf
        status, detail = _execute(source)
    finally:
        sys.stdin, sys.stdout, sys.stderr = saved
    return {"status": status, "stdout": out_buf.getvalue(),
            "stderr": err_buf.getvalue(), "detail": detail}


def judge(source: str, stdin_text: str, expected: str,
          checker: str = "standard", eps: float = 1e-6) -> str:
    """判一个用例，返回 JSON 字符串。"""
    t0 = time.perf_counter()
    r = run_code(source, stdin_text)
    ms = (time.perf_counter() - t0) * 1000.0

    verdict = r["status"]
    detail = r["detail"]
    if verdict == "OK":
        res = _cmp.compare(expected, r["stdout"], checker, eps)
        if res.ok:
            verdict = "AC"
        else:
            verdict = "PE" if res.kind == "pe" else "WA"
        detail = res.detail

    return json.dumps({
        "verdict": verdict,
        "ms": round(ms, 2),
        "detail": detail,
        "stdout": r["stdout"],
        "stderr": r["stderr"],
    }, ensure_ascii=False)


def run(source: str, stdin_text: str) -> str:
    """运行自测：只执行代码，不和测试点答案比较。"""
    t0 = time.perf_counter()
    r = run_code(source, stdin_text)
    return json.dumps({
        "verdict": r["status"],
        "ms": round((time.perf_counter() - t0) * 1000, 2),
        "detail": r["detail"],
        "stdout": r["stdout"],
        "stderr": r["stderr"],
    }, ensure_ascii=False)
