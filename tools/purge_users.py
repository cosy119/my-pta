# -*- coding: utf-8 -*-
"""清理「空壳用户」—— 一条记录都没有的那种。

为什么会长出来
--------------
`users` 是**首见即注册**的：浏览器生成一个 token、带着它请求一次，
库里就多一个人。e2e 每次开新 profile 就新造一个，跑一轮十几个。
设计上没错（免登录的代价），但测试跑多了 `users` 表会变成纯噪音，
选人、看进度都得多翻好几屏。

判定口径（四条全空才算空壳）
--------------------------
  submissions / mastery / exam_runs / review_states 里都没有这个 user_id

★ 「本机用户」（local-default-user）永不删 —— 不带 token 的调试请求
  和 tools/ 里的自检脚本全归到它名下，删了会把老记录变孤儿。

用法（仓库根目录）：
    python tools/purge_users.py              # 只报告，不动库
    python tools/purge_users.py --apply      # 真删
    python tools/purge_users.py --apply --keep-token <token>   # 额外保留某个 token
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import db                      # noqa: E402
from app.users import DEFAULT_TOKEN     # noqa: E402

# 判断「有痕迹」的表：任意一张有行就不算空壳
CHILD_TABLES = ("submissions", "mastery", "exam_runs", "review_states")


def collect(conn, keep_tokens: set[str]) -> tuple[list[dict], list[dict]]:
    """返回 (要删的, 要留的)。留的那批带一句原因，方便肉眼核对没删错。"""
    rows = list(conn.execute("SELECT id, token, nickname, created_at FROM users ORDER BY id"))
    doomed, kept = [], []
    for r in rows:
        tok = (r["token"] or "")
        if tok == DEFAULT_TOKEN or tok in keep_tokens:
            kept.append({"row": r, "why": "本机用户" if tok == DEFAULT_TOKEN else "--keep-token"})
            continue
        n = {t: conn.execute(
            "SELECT COUNT(*) FROM %s WHERE user_id=?" % t, (r["id"],)).fetchone()[0]
            for t in CHILD_TABLES}
        if any(n.values()):
            kept.append({"row": r, "why": "+".join("%s=%d" % (k, v) for k, v in n.items() if v)})
        else:
            doomed.append({"row": r, "n": n})
    return doomed, kept


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="真删；不加只报告")
    ap.add_argument("--keep-token", action="append", default=[],
                    help="额外保留的 token，可重复")
    args = ap.parse_args()

    db.init_db()
    conn = db.connect()
    try:
        doomed, kept = collect(conn, set(args.keep_token))

        print("=" * 60)
        print("用户表共 %d 条：空壳 %d 条，有痕迹 %d 条"
              % (len(doomed) + len(kept), len(doomed), len(kept)))
        print("=" * 60)
        for x in doomed[:40]:
            r = x["row"]
            print("  删  id=%-4s %-12s %-14s %s"
                  % (r["id"], (r["token"] or "")[:12], (r["nickname"] or "")[:14],
                     (r["created_at"] or "")[:16]))
        if len(doomed) > 40:
            print("  …… 还有 %d 条" % (len(doomed) - 40))
        print("-" * 60)
        for x in kept:
            r = x["row"]
            print("  留  id=%-4s %-12s %-14s %s"
                  % (r["id"], (r["token"] or "")[:12], (r["nickname"] or "")[:14], x["why"]))

        if not doomed:
            print("\n没有空壳用户，不用清理。")
            return 0
        if not args.apply:
            print("\n这是报告模式，什么都没改。确认无误后加 --apply 再跑一次。")
            return 0

        # 空壳用户按定义在子表里没有行，直接删 users 即可；
        # 仍然显式走一遍子表，防止判定与删除之间冒出新行导致外键报错。
        ids = [x["row"]["id"] for x in doomed]
        mark = ",".join("?" * len(ids))
        conn.execute("BEGIN")
        for t in CHILD_TABLES:
            conn.execute("DELETE FROM %s WHERE user_id IN (%s)" % (t, mark), ids)
        conn.execute("DELETE FROM users WHERE id IN (%s)" % mark, ids)
        conn.commit()
        left = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        print("\n已删除 %d 条空壳用户，users 剩 %d 条。" % (len(ids), left))
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
