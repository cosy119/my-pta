#!/usr/bin/env python
"""将 Pages 的 localStorage 快照或进度备份导入本机数据库。
python tools/import_pages_progress.py --ls pages-ls.json [--user 1] [--apply]
默认只读。老的 Pages 快照使用随项目冻结的题目表，其他版本可用
--source-bank 指定导出时的完整 problems.json。禁止按目标库题号猜测。
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from collections import defaultdict
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = Path(os.getenv("PTA_DB") or ROOT / "data" / "pta.db")
TZ = timezone(timedelta(hours=8))
CHOICE = {"single_choice", "multiple_choice"}


def iso_to_local(s: str) -> str:
    if not s:
        return ""
    dt = datetime.fromisoformat(s.strip())
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc if "T" in s else TZ)
    return dt.astimezone(TZ).strftime("%Y-%m-%d %H:%M:%S")


def load(path: Path, source_bank=None):
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    if raw.get("kind") == "my-pta-progress":
        data = raw
        if not source_bank and "bank" not in data and not data.get("bank_version") and ".github.io" not in str(data.get("apiBase", "")):
            raise ValueError("旧版备份无法确认来源，请用 --source-bank 指定原题库")
    else:
        ls = raw.get("data", raw)
        data = dict(submissions=json.loads(ls.get("pta.submissions.local.v1") or "[]"),
                    local=json.loads(ls.get("pta.localProgress") or "{}"),
                    mastery=json.loads(ls.get("pta.mastery") or "{}"))
    if source_bank:
        items = json.loads(Path(source_bank).read_text(encoding="utf-8-sig"))["items"]
        data["bank"] = {str(p["id"]): [p["subject"], p["title"], p["question_type"],
                                       p["total_score"], p.get("choices")] for p in items}
        if len(items) != len(data["bank"]):
            raise ValueError("原题库题号重复")
    elif "bank" not in data:
        legacy = json.loads((ROOT / "web/progress-v1.json").read_text(encoding="utf8"))
        if data.get("bank_version", legacy["version"]) != legacy["version"]:
            raise ValueError("来源版本不匹配，请指定 --source-bank")
        data["bank"] = legacy["items"]
    return data


def match(conn, bank, ids):
    """校验全部引用之后才允许合并，选项随文本匹配，保留历史判分。"""
    target = defaultdict(list)
    for p in conn.execute("SELECT id,subject,title,question_type,total_score,choices FROM problems"):
        target[p[1], p[2]].append(p)
    matched, used = {}, set()
    for pid in ids:
        desc = bank.get(pid)
        if not isinstance(desc, list) or len(desc) < 4:
            raise ValueError(f"原题库缺少 #{pid}")
        candidates = target[desc[0], desc[1]]
        if len(candidates) != 1:
            raise ValueError(f"#{pid} 无法唯一匹配")
        dest, _, _, kind, total, choices = candidates[0]
        if dest in used or [kind, total] != desc[2:4]:
            raise ValueError(f"#{pid} 重复或题型、分值不符")
        used.add(dest)
        order = None
        if kind in CHOICE:
            opts = json.loads(choices)
            if len(desc) < 5 or not opts or sorted(desc[4]) != sorted(opts) or len(set(opts)) != len(opts):
                raise ValueError(f"#{pid} 选项不能一一对应")
            order = [opts.index(x) for x in desc[4]]
        matched[pid] = dest, order, total
    return matched


def answer(code, order):
    if not order or order == list(range(len(order))) or not code:
        return code
    indices = [ord(c) - 65 for c in code.strip().upper()]
    if any(i < 0 or i >= len(order) for i in indices):
        raise ValueError("选择题答案不能按选项转换")
    return "".join(sorted(chr(65 + order[i]) for i in indices))


def merge(conn, uid, data, apply):
    if not conn.execute("SELECT 1 FROM users WHERE id=?", (uid,)).fetchone():
        raise ValueError(f"user_id={uid} 不存在")
    subs = data.get("submissions", [])
    progress, notes = data.get("local", {}), data.get("mastery", {})
    ids = set(progress) | set(notes) | {str(s["problem_id"]) for s in subs}
    if not ids:
        raise ValueError("没有可导入的记录")
    mapping = match(conn, data["bank"], ids)
    print(f"已匹配 {len(ids)} 题，题号调整 {sum(str(v[0]) != k for k,v in mapping.items())} 题")
    seen = set(conn.execute(
        "SELECT problem_id,created_at,verdict,lang,code FROM submissions WHERE user_id=?", (uid,)))
    rows = []
    for s in subs:
        pid, order, total = mapping[str(s["problem_id"])]
        created = iso_to_local(s["created_at"])
        verdict, lang = s["verdict"], s["lang"]
        code = answer(str(s.get("code") or ""), order)
        key = pid, created, verdict, lang, code
        if key in seen:
            continue
        seen.add(key)
        interpreter = {"text": "text", "cpp": "gpp", "c": "gcc"}.get(lang, "py313")
        rows.append(dict(problem_id=pid, lang=lang, interpreter=s.get("interpreter") or interpreter,
                         code=code, verdict=verdict, score=int(s.get("score") or 0),
                         passed=int(s.get("passed") or 0), total=int(s.get("total") or 0),
                         created_at=created, max_score=int(s.get("max_score") or total), user_id=uid))

    cur = conn.execute("SELECT * FROM mastery WHERE user_id=?", (uid,))
    fields = [col[0] for col in cur.description]
    existing = {m["problem_id"]: m for m in (dict(zip(fields, row)) for row in cur)}
    plan = {}
    for key, (pid, _, _) in mapping.items():
        plan[pid] = existing.get(pid, dict(
            user_id=uid, problem_id=pid, attempts=0, ac_count=0, best_score=0,
            best_submission_id=None, last_submission_id=None, last_verdict="", last_at="",
            solved_at="", is_starred=0, level=0, note="", reason="")).copy()

    if apply:
        # BEGIN IMMEDIATE 已锁定写入。独立只读连接备份时也包含已提交的 WAL。
        backup = DB.with_suffix(f".db.bak-{datetime.now():%Y%m%d%H%M%S%f}")
        with closing(sqlite3.connect(DB.resolve().as_uri() + "?mode=ro", uri=True)) as src, \
                closing(sqlite3.connect(backup)) as dst:
            src.backup(dst)
        print("已备份数据库", backup)

    for r in sorted(rows, key=lambda x: x["created_at"]):
        sid = None
        if apply:
            sid = conn.execute("""INSERT INTO submissions
                (problem_id,lang,interpreter,code,verdict,score,passed,total,created_at,judged_at,max_score,user_id)
                VALUES (:problem_id,:lang,:interpreter,:code,:verdict,:score,:passed,:total,
                        :created_at,:created_at,:max_score,:user_id)""", r).lastrowid
        m = plan[r["problem_id"]]
        m["attempts"] += 1
        if r["created_at"] >= (m["last_at"] or ""):
            m.update(last_at=r["created_at"], last_verdict=r["verdict"], last_submission_id=sid)
        if r["verdict"] == "AC":
            m["ac_count"] += 1
            if not m["solved_at"] or r["created_at"] < m["solved_at"]:
                m["solved_at"] = r["created_at"]
        if r["score"] > m["best_score"] or (r["score"] == m["best_score"] and not m["best_submission_id"]):
            m.update(best_score=r["score"], best_submission_id=sid)

    for key, (pid, _, _) in mapping.items():
        m, n, p = plan[pid], notes.get(key, {}), progress.get(key, {})
        m["is_starred"] = int(bool(m["is_starred"] or n.get("is_starred")))
        if not m["note"] and n.get("note"):
            m["note"] = n["note"]
        if not m["reason"] and n.get("reason"):
            reason = n["reason"]
            m["reason"] = json.dumps(reason, ensure_ascii=False) if isinstance(reason, list) else reason
        if pid not in existing and n.get("level") in (0, 1, 2):
            m["level"] = n["level"]
        m["attempts"] = max(m["attempts"], int(p.get("attempts") or 0))
        if int(p.get("best_score") or 0) > m["best_score"]:
            m.update(best_score=int(p["best_score"]), best_submission_id=None)
        solved = iso_to_local(p.get("solved_at"))
        if solved and (not m["solved_at"] or solved < m["solved_at"]):
            m["solved_at"] = solved

    changed = [m for pid, m in plan.items() if m != existing.get(pid)]
    print(f"新增提交 {len(rows)} 条，跳过重复 {len(subs)-len(rows)} 条，更新掌握记录 {len(changed)} 条")
    if apply:
        conn.executemany("""INSERT INTO mastery
          (user_id,problem_id,attempts,ac_count,best_score,best_submission_id,last_submission_id,
           last_verdict,last_at,solved_at,is_starred,level,note,reason)
          VALUES (:user_id,:problem_id,:attempts,:ac_count,:best_score,:best_submission_id,:last_submission_id,
                  :last_verdict,:last_at,:solved_at,:is_starred,:level,:note,:reason)
          ON CONFLICT(user_id,problem_id) DO UPDATE SET
            attempts=excluded.attempts, ac_count=excluded.ac_count, best_score=excluded.best_score,
            best_submission_id=excluded.best_submission_id, last_submission_id=excluded.last_submission_id,
            last_verdict=excluded.last_verdict, last_at=excluded.last_at, solved_at=excluded.solved_at,
            is_starred=excluded.is_starred, note=excluded.note, reason=excluded.reason""", changed)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--ls", required=True)
    ap.add_argument("--source-bank", help="快照对应的完整 problems.json")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--user", type=int, default=1)
    args = ap.parse_args()
    try:
        data = load(Path(args.ls), args.source_bank)
        mode = "rw" if args.apply else "ro"
        with closing(sqlite3.connect(DB.resolve().as_uri() + "?mode=" + mode, uri=True)) as conn, conn:
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("BEGIN IMMEDIATE" if args.apply else "BEGIN")
            merge(conn, args.user, data, args.apply)
        print("写入完成" if args.apply else "[dry-run] 没有写库。确认无误后加 --apply 执行。")
        return 0
    except (ValueError, KeyError, TypeError, AttributeError, sqlite3.Error, OSError) as exc:
        print(f"未导入，数据库未更改。{exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
