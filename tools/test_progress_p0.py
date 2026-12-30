"""在临时新库验证 Pages 迁移、选项重排、重复合并及失败回滚。"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
from itertools import combinations
from contextlib import closing

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def verify_cases(conn, mapped, imp):
    """旧静态站和新库允许 ID、选项顺序和选项正文别名不同。"""
    from app.judge.compare import compare
    from app.judge.runner_text import normalize_answer
    static = json.loads((ROOT / "docs/problems.json").read_text(encoding="utf8"))["items"]
    db_cases = {}
    for row in conn.execute("""SELECT problem_id,ord,is_sample,stdin,points,expected_stdout
                             FROM testcases ORDER BY problem_id,ord"""):
        db_cases.setdefault(row[0], []).append(row[1:])
    tested = 0
    for p in static:
        pid, order, _ = mapped[str(p["id"])]
        assert len(db_cases[pid]) == len(p["cases"])
        for case, row in zip(p["cases"], db_cases[pid]):
            assert (case["ord"], int(case["is_sample"]), case["stdin"], case["points"]) == row[:4]
            tested += 1
            if order is None:
                assert case["expected_stdout"] == row[-1], p["id"]
                continue
            letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"[:len(order)]
            sizes = [1] if p["question_type"] == "single_choice" else range(1, len(order) + 1)
            for size in sizes:
                for selected in combinations(letters, size):
                    code = "".join(selected)
                    before = compare(case["expected_stdout"], normalize_answer(code), p["checker"]).ok
                    after = compare(row[-1], normalize_answer(imp.answer(code, order)), p["checker"]).ok
                    assert before == after, (p["id"], code)
    assert tested == sum(map(len, db_cases.values())) == 5176
    print("PASS", tested, "cases matched including enumerated single and multiple choices")


def main():
    with tempfile.TemporaryDirectory(prefix="pta-progress-") as tmp:
        folder = Path(tmp)
        target = folder / "fresh.db"
        os.environ["PTA_DB"] = str(target)
        from app import db, seed
        from tools import import_pages_progress as imp

        db.init_db()
        seed.ensure()
        seed.backfill_choice_alts()
        assert imp.DB == target
        with closing(sqlite3.connect(target)) as conn:
            bank = json.loads((ROOT / "web/progress-v1.json").read_text(encoding="utf8"))["items"]
            mapped = imp.match(conn, bank, bank)
            assert len(set(x[0] for x in mapped.values())) == len(bank) == 1986
            verify_cases(conn, mapped, imp)
            count = 0
            for key, (pid, order, _) in mapped.items():
                if not order:
                    continue
                dest = json.loads(conn.execute("SELECT choices FROM problems WHERE id=?", (pid,)).fetchone()[0])
                for i, opt in enumerate(bank[key][4]):
                    letter = imp.answer(chr(65 + i), order)
                    assert dest[ord(letter) - 65] == opt
                    count += 1
            print("PASS", len(mapped), "questions,", count, "choice positions")
            a, b, c = [mapped[k][0] for k in ("441", "931", "1006")]

            def state():
                return [list(conn.execute("SELECT * FROM " + t + " ORDER BY rowid"))
                        for t in ("submissions", "mastery", "users")]

            src = folder / "legacy.json"
            def call(data, apply=True):
                src.write_text(json.dumps(data), encoding="utf8")
                sys.argv = ["import_pages_progress.py", "--ls", str(src)] + (["--apply"] if apply else [])
                return imp.main()

            record = dict(problem_id=441, created_at="2026-12-01T05:00:00Z", lang="text",
                          code="A", verdict="AC", score=10, max_score=10, passed=1, total=1)
            records = [record, dict(record, problem_id=931, code="B")]
            legacy = {"data": {
                "pta.submissions.local.v1": json.dumps(records),
                "pta.localProgress": json.dumps({"441": dict(attempts=1, best_score=10)}),
                "pta.mastery": json.dumps({"1006": dict(note="star only", is_starred=1, level=2, reason=["x"])})}}
            before = state()
            assert call(legacy, False) == 0 and before == state()
            assert call(legacy) == 0 and next(folder.glob("*.db.bak-*")).stat().st_size
            after = state()
            assert call(legacy) == 0 and after == state()
            assert list(conn.execute("SELECT problem_id,code FROM submissions ORDER BY id")) == [
                (a, imp.answer("A", mapped["441"][1])), (b, imp.answer("B", mapped["931"][1]))]
            assert conn.execute("SELECT note,is_starred,reason,attempts FROM mastery WHERE problem_id=?",
                                (c,)).fetchone() == ("star only", 1, '["x"]', 0)
            print("PASS dry run, repeated import, standalone note, star, reason")
            modern = dict(kind="my-pta-progress", local={}, bank=bank,
                          mastery={"1006": {"note": "conflicting note"}},
                          submissions=[dict(record, code="B", verdict="WA", score=0,
                                            created_at="2026-11-30T12:00:00Z")])
            assert call(modern) == 0
            assert conn.execute("SELECT attempts,best_score,last_verdict,last_at FROM mastery WHERE problem_id=?",
                                (a,)).fetchone() == (2, 10, "AC", "2026-12-01 13:00:00")
            assert conn.execute("SELECT note FROM mastery WHERE problem_id=?", (c,)).fetchone()[0] == "star only"
            print("PASS preserves latest, high score, existing note")
            before = state()
            modern["submissions"] = [dict(record, created_at="2026-12-09T01:25:00Z")]
            assert call(dict(modern, bank={})) == 1 and state() == before
            altered = {"441": [*bank["441"][:4], ["missing"]], "1006": bank["1006"]}
            assert call(dict(modern, bank=altered)) == 1 and state() == before
            conn.execute("""CREATE TRIGGER fail_merge BEFORE UPDATE ON mastery
                            BEGIN SELECT RAISE(ABORT,'test rollback'); END""")
            conn.commit()
            assert call(modern) == 1 and state() == before
            assert conn.execute("PRAGMA integrity_check").fetchone() == ("ok",)
            assert not list(conn.execute("PRAGMA foreign_key_check"))
            print("PASS unknown, incompatible and mid-transaction write failure leave no partial data")


if __name__ == "__main__":
    main()
