"""临时库验证 Python 执行、Linux 选项语义及哈夫曼简答旧库升级。"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def run(folder: Path) -> None:
    os.environ["PTA_DB"] = str(folder / "judge.db")
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / "docs/python"))
    from app import db, seed
    from app.judge.compare import compare
    from app.judge.runner_base import Limits
    from app.judge.runner_python import PythonRunner
    from app.judge.runner_text import normalize_answer
    import driver

    for name in ("python/driver.py", "judge_text.js", "python-worker.js", "python-local.js"):
        assert (ROOT / "web" / name).read_text("utf8") == (ROOT / "docs" / name).read_text("utf8")
    assert (ROOT / "app/judge/compare.py").read_text("utf8") == (ROOT / "docs/python/compare.py").read_text("utf8")
    saved = sys.stdin, sys.stdout, sys.stderr
    runner = PythonRunner(sys.executable)
    limits = Limits(time_ms=3000)
    for source, stdin, expected in [
        ("import sys\nprint(sum(map(int,sys.stdin.buffer.read().split())))", "1 -3\n", "OK"),
        ("import sys\nprint(sys.stdin.buffer.readline().decode().strip())", "中文\n", "OK"),
        ("print(input())\nraise SystemExit(0)", "你好\n", "OK"),
        ("print(3)\nraise SystemExit()", "", "OK"),
        ("print(3)\nraise SystemExit(1)", "", "RE"),
        ("print(3)\nraise SystemExit('failed')", "", "RE"),
        ("print(3)\nraise SystemExit(0.0)", "", "RE"),
        ("print(3)\nraise ValueError('test')", "", "RE"),
    ]:
        assert runner.prepare(source, folder)[0]
        result = runner.run_case(folder, stdin.encode(), limits)
        browser = driver.run_code(source, stdin)
        assert result.verdict == browser["status"] == expected, (source, result, browser)
        assert result.stdout.decode().splitlines() == browser["stdout"].splitlines()
        assert saved == (sys.stdin, sys.stdout, sys.stderr)
    assert driver.run_code("x =", "")["status"] == "CE"
    assert driver.run_code("print('中'*400000)", "")["status"] == "OLE"
    print("PASS Python 子进程与网页驱动输入、退出状态、异常、标准流恢复、输出上限")

    db.init_db()
    seed.ensure()
    tar = db.query_one("""SELECT expected_stdout FROM testcases t
        JOIN problems p ON p.id=t.problem_id WHERE p.title='打包并 gzip 压缩'""")["expected_stdout"]
    for flags in ("-czf", "-zcf", "-z -c -f", "czf", "-cfz", "-fzc", "-c -fz", "-cf -z", "-Zcf"):
        valid = flags in ("-czf", "-zcf", "-z -c -f", "czf")
        code = f"tar {flags} project.tar.gz ~/project"
        assert compare(tar, normalize_answer(code), "oneof").ok == valid, code
    for good, equivalent, valid in [
        ("ls -la /etc", "ls -l -a /etc", True),
        ("cd /tmp;ls -la", "cd /tmp; ls -al", True),
        ("grep -rn word .", "grep -n -r word .", True),
        ("find . -name test", "find . -mean test", False),
        ("head -n -10 file", "head -n 10 file", False),
        ("ls -- -al", "ls -- -la", False),
        ("echo 'ls -la'", "echo 'ls -al'", False),
        ("unknown -ab", "unknown -ba", False),
    ]:
        assert compare("|" + good, equivalent, "oneof").ok == valid
    print("PASS tar 参数绑定、已知可交换选项、长参数、引号、未知命令")

    title = "哈夫曼树的构造过程"
    source = next(q for q in seed.DS_THEORY_PROBLEMS if q["title"] == title)
    expected = source["cases"][0]["expected_stdout"]
    for name in ("problems.json", "bank/ds.json"):
        items = json.loads((ROOT / "docs" / name).read_text("utf8"))["items"]
        static = next(q for q in items if q["title"] == title)
        assert static["statement_md"] == source["statement_md"]
        assert static["cases"][0]["expected_stdout"] == expected
    answer = "每次选两个最小的权值合并，新结点权值为二者之和放回森林，直到只剩一棵树"
    assert compare(expected, answer, "oneof").ok
    assert not compare(expected, answer.replace("最小", "最大"), "oneof").ok
    pid = db.query_one("SELECT id FROM problems WHERE title=?", (title,))["id"]
    old = "**简答题**：简述哈夫曼树的构造步骤（用「每次选两个最小的」这句话开头）。"
    db.update("problems", {"statement_md": old}, "id=?", (pid,))
    legacy = "\n".join(expected.splitlines()[:3]) + "\n|本地补充答案\n"
    db.update("testcases", {"expected_stdout": legacy}, "problem_id=?", (pid,))
    uid = db.query_one("SELECT id FROM users LIMIT 1")["id"]
    db.insert("submissions", dict(user_id=uid, problem_id=pid, code=answer, verdict="WA", score=0))
    db.insert("mastery", dict(user_id=uid, problem_id=pid, attempts=1, note="旧笔记", is_starred=1))

    def history():
        return [db.query("SELECT * FROM " + table) for table in ("mastery", "submissions")]

    before = history()
    for _ in range(2):
        assert seed.ensure() == 0
        assert history() == before
        row = db.query_one("SELECT statement_md FROM problems WHERE id=?", (pid,))
        assert row["statement_md"] == source["statement_md"]
        actual = db.query_one("SELECT expected_stdout FROM testcases WHERE problem_id=?", (pid,))
        assert actual["expected_stdout"].startswith(legacy)
        assert set(actual["expected_stdout"].splitlines()) == set(expected.splitlines()) | {"|本地补充答案"}
    print("PASS 哈夫曼题源、静态整包与分片、新旧数据库一致，重复升级保留自定义答案和历史")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="pta-judge-") as tmp:
        run(Path(tmp))
