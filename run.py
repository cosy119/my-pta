"""本地 AI 出题 + 批改平台 —— 启动器。

双击 start.bat 会调用本文件，做五件事：

1. 先探测 127.0.0.1:8765 有没有人在监听
   - 有 → 说明服务已经在跑，**直接打开浏览器**，本窗口随即退出（不报错）
   - 没有 → 往下走
2. 检查当前解释器能不能 import fastapi/uvicorn —— 不行就探测整台机器
   （PATH + 常见安装位置），换一个真有依赖的解释器重启自己；
   选中的解释器缓存到 data/logs/python_choice.txt，下次秒选
3. 前台跑 uvicorn（阻塞，关掉窗口 = 停服务，Ctrl+C 也可以）
4. 后台线程轮询 /api/health，服务一就绪就打开默认浏览器
5. 任何启动失败都打印原因并等你按键，**不让窗口一闪而过**

日志同时写一份到 data/logs/server.log，方便出问题时回看。

★ 这套「bat 只找任意 Python、由本文件挑选真正可用的解释器」的做法
  仿照 github教程复现版 的 serve.py —— 解决 py 启动器指向已卸载/损坏
  解释器（如 D:\\Pythonn）时 run.bat 卡死的问题。
"""
from __future__ import annotations

import glob
import os
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import datetime
from pathlib import Path

HOST = "127.0.0.1"
PORT = 8765
URL = "http://%s:%d" % (HOST, PORT)

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

LOG_DIR = ROOT / "data" / "logs"
LOG_FILE = LOG_DIR / "server.log"

# app 真正需要的依赖清单 —— 探测候选解释器时就按这个验
DEPS_SNIPPET = "import fastapi, uvicorn, httpx, pydantic, yaml, dotenv, openai"

# 手动逃生舱：探测全部落空时，把 python.exe 路径写在这里
EXTRA: list[str] = [
    # r"D:\Pythontools\Python\python.exe",
]


# --------------------------------------------------------------------------- #
# 小工具
# --------------------------------------------------------------------------- #
def say(msg: str = "") -> None:
    """同时打印到控制台和日志文件。"""
    print(msg, flush=True)
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), msg))
    except Exception:
        pass


def port_in_use(host: str = HOST, port: int = PORT, timeout: float = 0.6) -> bool:
    """能不能连上这个端口 —— 能连上就说明有服务在监听。"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(timeout)
        return s.connect_ex((host, port)) == 0


def wait_healthy(deadline_s: float = 40.0) -> bool:
    """/api/health 返回 200 就算就绪。"""
    import urllib.request

    t0 = time.time()
    while time.time() - t0 < deadline_s:
        try:
            with urllib.request.urlopen(URL + "/api/health", timeout=1.5) as r:
                if getattr(r, "status", 200) == 200:
                    return True
        except Exception:
            pass
        time.sleep(0.3)
    return False


def open_browser_when_ready() -> None:
    if wait_healthy():
        say("[i] Server is healthy -> opening browser: %s" % URL)
        try:
            opened = webbrowser.open(URL)
            if not opened:
                say("[!] Could not auto-open a browser. Please open manually: %s" % URL)
        except Exception as e:  # noqa: BLE001
            say("[!] Auto-open failed (%s). Please open manually: %s" % (e, URL))
    else:
        say("[!] Server did not become healthy in time. Check the log above.")


def pause_if_interactive() -> None:
    """双击运行时窗口不会立刻消失。"""
    try:
        if sys.stdin and sys.stdin.isatty():
            input("Press Enter to close this window ...")
    except Exception:
        pass


# --------------------------------------------------------------------------- #
# 解释器探测（仿 github教程复现版 serve.py）
# --------------------------------------------------------------------------- #
def _add(seen: set[str], out: list[str], path: str | None) -> None:
    """归一化一个候选 python.exe：存在、去重才收。"""
    if not path:
        return
    p = os.path.expanduser(str(path))
    if not p.lower().endswith(".exe"):
        p += ".exe"
    if not os.path.isfile(p):
        return
    key = os.path.normcase(os.path.abspath(p))
    if key in seen:
        return
    seen.add(key)
    out.append(os.path.abspath(p))


def candidates() -> list[str]:
    """这台机器上值得试的 python.exe，按可能性排序。"""
    seen: set[str] = set()
    out: list[str] = []

    # 1. 当前正在跑的解释器
    _add(seen, out, sys.executable)

    # 2. PATH 上的每一个 python.exe
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        if folder:
            _add(seen, out, os.path.join(folder, "python.exe"))

    # 3. 常见安装位置（PATH 经常漏掉它们）
    home = Path.home()
    patterns = [
        r"C:\Python3*\python.exe",
        r"C:\Program Files\Python3*\python.exe",
        r"C:\Program Files (x86)\Python3*\python.exe",
        r"D:\Python3*\python.exe",
        r"D:\*\Python\python.exe",
        r"D:\python\python.exe",
        r"E:\Python3*\python.exe",
        r"E:\python\python.exe",
        str(home / "AppData" / "Local" / "Programs" / "Python" / "Python3*" / "python.exe"),
        str(home / "anaconda3" / "python.exe"),
        str(home / "miniconda3" / "python.exe"),
    ]
    for pattern in patterns:
        for found in sorted(glob.glob(pattern)):
            _add(seen, out, found)

    # 4. 手动逃生舱
    for p in EXTRA:
        _add(seen, out, p)

    return out


def has_deps(exe: str) -> bool:
    """这个解释器能不能 import 全套依赖。"""
    try:
        r = subprocess.run(
            [exe, "-c", DEPS_SNIPPET],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=60,
        )
        return r.returncode == 0
    except Exception:
        return False


def pick() -> tuple[str | None, list[str]]:
    """挑一个真有依赖的解释器；结果缓存，下次直接用。"""
    tried = candidates()

    cache = LOG_DIR / "python_choice.txt"
    if cache.is_file():
        try:
            cached = cache.read_text(encoding="utf-8").strip()
        except Exception:
            cached = ""
        if cached and os.path.isfile(cached) and has_deps(cached):
            say("[i] Using cached interpreter: %s" % cached)
            return cached, tried

    for exe in tried:
        usable = has_deps(exe)
        say("[probe] %s  %s" % ("has-deps " if usable else "no-deps  ", exe))
        if usable:
            try:
                LOG_DIR.mkdir(parents=True, exist_ok=True)
                cache.write_text(exe, encoding="utf-8")
            except Exception:
                pass
            return exe, tried
    return None, tried


def relaunch_with(exe: str) -> int:
    """用选中的解释器重启自己；本窗口继续拥有这个服务（关窗口即停）。"""
    cmd = [exe, "-X", "utf8", str(Path(__file__).resolve())]
    say("[i] Relaunching: %s" % " ".join(cmd))
    say("")
    try:
        proc = subprocess.Popen(cmd, cwd=str(ROOT))
    except Exception as e:  # noqa: BLE001
        say("[ERROR] Could not start %s: %s" % (exe, e))
        pause_if_interactive()
        return 1
    try:
        return proc.wait()
    except KeyboardInterrupt:
        say("")
        say("[i] Stopping ...")
        try:
            proc.terminate()
            proc.wait(timeout=8)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
        say("[i] Stopped.")
        return 0


# --------------------------------------------------------------------------- #
# 主流程
# --------------------------------------------------------------------------- #
def main() -> int:
    say("=" * 60)
    say("  Local AI problem-generating + judging platform")
    say("  %s" % URL)
    say("=" * 60)

    # ---- 1. 端口已被占用？分两种情况，别一律当成「服务在跑」 ----
    if port_in_use():
        if wait_healthy(deadline_s=3.0):
            say("[i] Port %d is already serving this platform -> opening browser." % PORT)
            say("[i] Nothing else to do; the running server keeps serving.")
            try:
                opened = webbrowser.open(URL)
            except Exception as e:  # noqa: BLE001
                opened = False
                say("[!] Auto-open failed: %s" % e)
            if not opened:
                say("[!] Could not auto-open a browser. Open manually: %s" % URL)
                pause_if_interactive()   # 别把唯一的线索一起关掉
                return 0
            say("[i] This window will close in 3 seconds.")
            time.sleep(3)
            return 0

        # 端口被别的程序占了 —— 这时不能装作没事，否则浏览器打开也是白页
        say("[ERROR] Port %d is occupied by ANOTHER program." % PORT)
        say("        It is NOT this platform (%s/api/health does not answer)." % URL)
        say("")
        say("        Options:")
        say("          a) Find and close whatever is using the port:")
        say("             netstat -ano | findstr :%d" % PORT)
        say("             taskkill /F /PID <the pid from above>")
        say("          b) Or change PORT at the top of run.py to e.g. 8766,")
        say("             and use http://127.0.0.1:8766 afterwards.")
        pause_if_interactive()
        return 1

    # ---- 2. 前台跑 uvicorn（当前解释器缺依赖就换一个再跑） ----
    # 浏览器要等「真正拥有服务的那个进程」来开：如果现在就挂线程，
    # 换解释器重启后父子两个进程都会各开一个标签页。
    try:
        import uvicorn
        from app.main import app as fastapi_app
    except ImportError:
        # 当前解释器没有依赖 —— 挑一个真有的，用它重启自己
        say("[!] This interpreter cannot import the app (%s)." % sys.executable)
        exe, tried = pick()
        if exe is None:
            say("")
            say("[ERROR] No Python on this machine can import the dependencies.")
            say("        Checked:")
            for p in tried:
                say("          " + p)
            say("")
            say("        Fix: install them once, then run start.bat again")
            say('          <python.exe> -m pip install -r requirements.txt')
            say("        Or add your python.exe path to EXTRA in run.py.")
            pause_if_interactive()
            return 2
        rc = relaunch_with(exe)
        if rc == 0:
            say("[i] Server stopped normally.")
        return rc
    except Exception as e:  # noqa: BLE001
        say("[ERROR] Failed to import the application: %s: %s" % (type(e).__name__, e))
        import traceback
        say(traceback.format_exc())
        say("")
        say("Hint: make sure dependencies are installed, e.g.")
        say('      "%s" -m pip install -r requirements.txt' % sys.executable)
        pause_if_interactive()
        return 1

    say("[i] Starting uvicorn on %s ..." % URL)
    say("[i] Keep this window open while you use the platform.")
    say("[i] Press Ctrl+C (or close the window) to stop.")
    say("")

    # 服务就绪后自动开浏览器（后台线程，不阻塞）。放在这里：
    # 走到这一步的进程才是真正拥有服务的进程。
    threading.Thread(target=open_browser_when_ready, daemon=True).start()

    try:
        uvicorn.run(fastapi_app, host=HOST, port=PORT, log_level="info")
    except KeyboardInterrupt:
        say("")
        say("[i] Stopped by user. Bye.")
        return 0
    except Exception as e:  # noqa: BLE001
        say("")
        say("[ERROR] Server crashed: %s: %s" % (type(e).__name__, e))
        import traceback
        say(traceback.format_exc())
        pause_if_interactive()
        return 1

    say("")
    say("[i] Server stopped normally.")
    pause_if_interactive()
    return 0


if __name__ == "__main__":
    # 云端（Render/Railway/Fly）会注入 $PORT 并要求绑 0.0.0.0：
    # 这时跳过「打开浏览器」「端口冲突提示」这些本地交互，直接起服务。
    if os.environ.get("PORT") or os.environ.get("PTA_CLOUD"):
        import traceback

        try:
            from app import config as _config
            from app.main import app as _app
            import uvicorn as _uv
        except Exception as e:  # noqa: BLE001
            say("[ERROR] Cloud start failed during import: %s: %s" % (type(e).__name__, e))
            say(traceback.format_exc())
            raise SystemExit(1)

        _cfg = _config.get()
        say("[i] Cloud mode: binding %s:%d (PTA_DB=%s)"
            % (_cfg.host_env, _cfg.port_env, _cfg.db_path))
        try:
            _uv.run(_app, host=_cfg.host_env, port=_cfg.port_env, log_level="info")
        except Exception as e:  # noqa: BLE001
            say("[ERROR] Cloud server crashed: %s: %s" % (type(e).__name__, e))
            say(traceback.format_exc())
            raise SystemExit(1)
        raise SystemExit(0)

    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except BaseException as e:  # noqa: BLE001
        say("[ERROR] Unhandled: %s: %s" % (type(e).__name__, e))
        import traceback
        say(traceback.format_exc())
        pause_if_interactive()
        raise SystemExit(1)
