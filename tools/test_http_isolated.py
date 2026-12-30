"""用独立数据库跑 HTTP、在线排序和理论题跨端对拍。"""
from __future__ import annotations

import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]


def run(tmp: Path) -> None:
    db = tmp / "_bank_test.db"
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = str(sock.getsockname()[1])
    base = f"http://127.0.0.1:{port}"
    env = dict(os.environ, PTA_DB=str(db), PTA_BASE=base, PTA_API_PORT=port,
               PTA_LOGS=str(tmp / "logs"), PTA_TMP_JUDGE=str(tmp / "judge"),
               NO_PROXY="127.0.0.1,localhost", PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    python = sys.executable
    node = os.environ.get("PTA_NODE") or "node"

    def test(*args: str) -> None:
        subprocess.run(args, cwd=ROOT, env=env, check=True, timeout=180)

    server = subprocess.Popen(
        [python, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
         "--port", port, "--log-level", "warning"], cwd=ROOT, env=env)
    try:
        deadline = time.monotonic() + 90
        while server.poll() is None and time.monotonic() < deadline:
            try:
                with urllib.request.urlopen(base + "/api/health", timeout=2) as reply:
                    health = json.load(reply)
            except OSError:
                time.sleep(0.25)
                continue
            if not health.get("ok") or Path(health["db"]).resolve() != db:
                raise RuntimeError("服务连接的不是本次临时数据库，已停止测试")
            break
        else:
            raise RuntimeError("临时服务未能启动")

        # 服务已启动后，让两个提交脚本先尝试一个不相符的测试库路径，必须拒绝。
        for name, args in (("e2e_ui", [port]), ("httptest", [])):
            wrong = dict(env, PTA_DB=str(tmp / "other" / "_bank_test.db"))
            result = subprocess.run([python, f"tools/{name}.py", *args], cwd=ROOT, env=wrong,
                                    capture_output=True, encoding="utf-8", timeout=30)
            if not result.returncode or "服务未连接到指定的" not in result.stderr:
                raise RuntimeError(f"{name} 未能验证数据库路径")
            print(f"PASS {name} 拒绝不匹配的测试库", flush=True)
        test(python, "tools/e2e_ui.py", port)
        test(python, "tools/httptest.py")
        test(node, "tools/ui_test_sort_modes.mjs")
        test(node, "tools/ui_test_sort_order.mjs")
        fixture = str(tmp / "answers.json")
        test(python, "tools/verify_text_judge.py", "--out", fixture)
        test(node, "tools/verify_text_judge.mjs", fixture)
    finally:
        server.terminate()
        server.wait(timeout=15)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="pta-http-") as tmp:
        run(Path(tmp).resolve())
