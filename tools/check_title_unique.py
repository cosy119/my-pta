# -*- coding: utf-8 -*-
"""题库标题全局查重 —— `seed.ensure()` 按 title 判重（跨科目也算），撞名会被**静默跳过**。

用法:
    python tools/check_title_unique.py            # 查题库模块
    python tools/check_title_unique.py --db       # 连本地库一起查
    python tools/check_title_unique.py --new "标题1" "标题2"   # 查待加的新标题

为什么单独做一把工装
--------------------
2026-10-19 踩过：Python 线的「滑动窗口最大值」与 C++ 章节同名，ensure 少进 1 题，
**不报错**，只在题量对不上时才发现。加题时先把新标题过一遍这把尺子最省事。
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.seed import SEED_PROBLEMS


def collect() -> dict[str, list[str]]:
    # 查重范围与实际启动一致。包含链表专题，避免对已经汇总进 BANK_PROBLEMS 的模块重复计数。
    seen: dict[str, list[str]] = {}
    for i, problem in enumerate(SEED_PROBLEMS, 1):
        name = problem.get("subject") or "python"
        seen.setdefault(str(problem["title"]).strip(), []).append(f"{name} (seed #{i})")
    return seen


def main() -> int:
    argv = sys.argv[1:]
    seen = collect()

    dup = {t: ms for t, ms in seen.items() if len(ms) > 1}
    print("题库模块标题总数: %d（去重后）" % len(seen))
    if dup:
        print("★ 重复标题 %d 组：" % len(dup))
        for t, ms in sorted(dup.items()):
            print("    %s  <- %s" % (t, ", ".join(sorted(set(ms)))))
    else:
        print("模块内无重复标题 ✅")

    failed = bool(dup)
    if "--db" in argv:
        import sqlite3
        db = ROOT / "data" / "pta.db"
        if db.exists():
            conn = sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)
            rows = conn.execute("SELECT title, COUNT(*) c FROM problems GROUP BY title HAVING c > 1").fetchall()
            print("库内重复标题: %d 组%s" % (len(rows), "" if rows else " ✅"))
            failed |= bool(rows)
            for t, c in rows[:20]:
                print("    %s ×%d" % (t, c))
            total = conn.execute("SELECT COUNT(*) FROM problems").fetchone()[0]
            print("库内总题数: %d" % total)
            conn.close()

    if "--new" in argv:
        i = argv.index("--new")
        news = argv[i + 1:]
        hit = [t for t in news if t in seen]
        failed |= bool(hit)
        print("待查新标题 %d 条，撞车 %d 条%s" % (len(news), len(hit), " ✅" if not hit else ""))
        for t in hit:
            print("    ★ 已存在: %s (%s)" % (t, ", ".join(sorted(set(seen[t])))))
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
