"""组卷回归。单独启动临时库，执行真实提交和交卷，保留个人题库与进度。"""
from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile
import time


def run(tmp: Path) -> None:
    os.environ["PTA_DB"] = str(tmp / "exam.db")
    os.environ["PTA_TMP_JUDGE"] = str(tmp / "judge")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from fastapi.testclient import TestClient
    from app import config, db, users
    from app.main import app

    assert config.get().db_path == tmp / "exam.db"
    assert config.get().tmp_judge == tmp / "judge"
    with TestClient(app) as client:
        uid = users.user_id_of(None)
        other = {"X-User-Token": users.new_token()}
        # 独立考点让抽题结果可重复。按标题取题，不依赖数据库的自增编号。
        code_id = db.query_one("SELECT id FROM problems WHERE title='A+B 问题'")["id"]
        theory = db.query_one("SELECT id, reference_solution FROM problems "
                              "WHERE title='负数整除是向下取整'")
        text_id = theory["id"]
        db.insert("kp", {"id": "exam-test", "name": "测试", "subject": "python"})
        for pid in (code_id, text_id):
            db.insert("problem_kp", {"problem_id": pid, "kp_id": "exam-test"})

        def create():
            paper = client.post("/api/exam", json={"kp": "exam-test", "count": 2}).json()
            assert {it["id"] for it in paper["items"]} == {code_id, text_id}
            assert paper["score"] == paper["done"] == paper["ac"] == 0
            return paper["id"]

        def submit(pid, answer, run_id=None):
            payload = {"problem_id": pid, "code": answer}
            if run_id is not None:
                payload["exam_run_id"] = run_id
            if pid == text_id:
                payload.update(lang="text", interpreter="text")
            sid = client.post("/api/submissions", json=payload).json()["id"]
            for _ in range(200):
                s = client.get(f"/api/submissions/{sid}").json()
                if s["verdict"] not in ("pending", "judging"):
                    return s["verdict"], s["score"]
                time.sleep(0.05)
            raise AssertionError("等待判题超时")

        correct = "print(sum(map(int,input().split())))"
        assert submit(code_id, correct) == ("AC", 10)
        empty = create()
        empty_paper = client.post(f"/api/exam/{empty}/close").json()
        assert empty_paper["closed"] and empty_paper["score"] == empty_paper["done"] == 0
        print("PASS 旧满分不计入空白卷")

        first, second = create(), create()
        assert submit(text_id, theory["reference_solution"]) == ("AC", 10)
        assert submit(text_id, theory["reference_solution"], first) == ("AC", 10)
        assert submit(text_id, "wrong", first) == ("WA", 0)
        assert submit(code_id, "print(3)", first) == ("WA", 2)
        assert submit(code_id, correct, second) == ("AC", 10)
        hist = {p["id"]: p["score"] for p in client.get("/api/exam").json()["items"]}
        assert hist[first] == 12 and hist[second] == 10
        print("PASS 同题双卷、普通练习、重复作答和部分分相互独立")

        sid = db.insert("submissions", {"user_id": uid, "problem_id": code_id,
                                        "verdict": "judging"})
        db.insert("exam_submissions", {"submission_id": sid, "run_id": first})
        assert client.post(f"/api/exam/{first}/close").status_code == 409
        assert not client.get(f"/api/exam/{first}").json()["closed"]
        db.update("submissions", {"verdict": "IE"}, "id=?", (sid,))
        closed = client.post(f"/api/exam/{first}/close").json()
        assert closed["closed"] and closed["score"] == 12 and closed["ac"] == 1
        assert submit(code_id, correct) == ("AC", 10)
        db.init_db()
        assert client.post(f"/api/exam/{first}/close").json() == closed
        assert client.get(f"/api/exam/{empty}").json() == empty_paper
        print("PASS 判题等待、交卷快照、重复交卷与旧快照保留")

        before = db.query("SELECT * FROM submissions ORDER BY id")
        outside = db.query_one("SELECT id FROM problems WHERE subject='linux' LIMIT 1")["id"]
        for rid, pid, headers in ((first, code_id, {}), (second, outside, {}),
                                  (second, code_id, other)):
            res = client.post("/api/submissions", headers=headers, json={
                "problem_id": pid, "exam_run_id": rid, "code": correct})
            assert res.status_code == 409
        assert client.delete(f"/api/exam/{second}", headers=other).status_code == 404
        intact = client.get(f"/api/exam/{second}").json()
        assert intact["total"] == 2 and intact["score"] == 10
        assert client.delete(f"/api/exam/{second}").json()["ok"]
        for table in ("exam_items", "exam_submissions"):
            assert not db.query(f"SELECT * FROM {table} WHERE run_id=?", (second,))
        assert db.query("SELECT * FROM submissions ORDER BY id") == before
        assert db.query_one("SELECT best_score FROM mastery WHERE user_id=? AND problem_id=?",
                            (uid, code_id))["best_score"] == 10
        print("PASS 无效绑定回滚、删除原子性、提交和个人进度保留")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="pta-exam-") as folder:
        run(Path(folder))
