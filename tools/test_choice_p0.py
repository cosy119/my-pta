"""枚举新库和静态题库的单选项，并模拟补全多次后出现歧义的老库。"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="pta-choice-") as tmp:
        os.environ["PTA_DB"] = str(Path(tmp) / "choice.db")
        from app import db, seed
        from app.judge.compare import compare
        from app.judge.runner_text import normalize_answer
        from app.question_types import infer

        source = {}
        for p in seed.SEED_PROBLEMS:
            if infer(p) == "single_choice":
                source[p["title"]] = p["choices"][ord(p["reference_solution"]) - ord("A")]

        def verify(title, choices, expected):
            labels = "ABCDEFGH"[:len(choices)]
            passed = [choices[i] for i, letter in enumerate(labels)
                      if compare(expected, normalize_answer(letter) + "\n", "oneof").ok]
            assert passed == [source[title]], (title, passed, expected)

        db.init_db()
        seed.ensure()
        seed.backfill_choice_alts()
        assert seed.backfill_choice_alts() == 0
        rows = db.query("""
            SELECT p.title, p.choices, t.expected_stdout FROM problems p
            JOIN testcases t ON t.problem_id=p.id WHERE p.question_type='single_choice'
        """)
        assert len(rows) == len(source) > 0
        for r in rows:
            verify(r["title"], json.loads(r["choices"]), r["expected_stdout"])

        docs = ROOT / "docs"
        subjects = json.loads((docs / "bank/index.json").read_text("utf-8"))["subjects"]
        for files in (["problems.json"], ["bank/" + s + ".json" for s in subjects]):
            seen = set()
            for name in files:
                for p in json.loads((docs / name).read_text("utf-8"))["items"]:
                    if p["question_type"] == "single_choice":
                        verify(p["title"], p["choices"], p["cases"][0]["expected_stdout"])
                        seen.add(p["title"])
            assert seen == source.keys()

        pid = db.insert("problems", dict(
            title="旧库单选", line="text", question_type="single_choice",
            choices=db.jdumps(["B", "D", "BD", "编译错误"])))
        db.insert("testcases", dict(problem_id=pid, expected_stdout="|A\n|B\n|D\n|编译错误\n|保留别名\n"))
        uid = db.query_one("SELECT id FROM users LIMIT 1")["id"]
        db.insert("submissions", dict(user_id=uid, problem_id=pid, code="D", verdict="AC", score=10))
        db.insert("mastery", dict(user_id=uid, problem_id=pid, best_score=10, note="旧笔记", is_starred=1))

        def history():
            return [db.query("SELECT * FROM " + table) for table in ("mastery", "submissions")]

        before = history()
        assert seed.backfill_choice_alts() == 1
        assert seed.backfill_choice_alts() == 0
        assert history() == before
        expected = db.query_one("SELECT expected_stdout FROM testcases WHERE problem_id=?", (pid,))
        assert expected["expected_stdout"] == "|A\n|保留别名\n"
        assert seed._choice_expected("|A\n", ["苹果", "桃子"]) == "|A\n|苹果\n"
        assert seed._choice_expected("|A\n|B\n|C++\n", ["B", "C++"]) == "|A\n"
        code_block = "```\nprint(1)\n```"
        fixed = seed._choice_expected("|A\n|" + code_block + "\n", [code_block, "print(2)"])
        assert "\n|```\n" not in fixed
        assert compare(fixed, code_block, "oneof").ok
        print(f"新库、静态整包和分片各 {len(rows)} 道单选均只有指定选项通过，旧库幂等与历史保护通过。")


if __name__ == "__main__":
    main()
