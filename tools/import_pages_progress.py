#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把 GitHub Pages 版（纯前端 + localStorage）的做题记录导入本机服务端数据库。

Pages 版没有后端，进度全在浏览器 localStorage：
  pta.submissions.local.v1   提交历史（problem_id / verdict / score / lang / code / created_at）
  pta.localProgress          逐题 best_score / attempts / solved_at
  pta.mastery                笔记、收藏等（is_starred / note / reason）

本机进度由服务端 mastery 表决定（/api/progress、/api/stats 都只看它），
所以要让工作台、考点进度、排行榜认出这些历史，必须写进 DB。

用法：
  python tools/import_pages_progress.py --ls pages-ls.json              # 只报告
  python tools/import_pages_progress.py --ls pages-ls.json --apply      # 真写入
  python tools/import_pages_progress.py --ls pages-ls.json --apply --user 1

规则：
  * 按 created_at 转本地时间（ISO 的 Z 是 UTC，+08:00）。
  * 幂等：(problem_id, created_at, verdict) 已在库里的提交跳过，重复跑不会翻倍。
  * mastery 用「逐条重放」重算：attempts、ac_count、best_score、solved_at（首次 AC），
    再与库里已有值合并（attempts 累加、best 取大、solved_at 取更早）。
  * 默认只写 user_id=1（本机 local-default-user）。
"""
from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "pta.db"
TZ = timezone(timedelta(hours=8))

SUB_KEY = "pta.submissions.local.v1"
PROG_KEY = "pta.localProgress"
MASTERY_KEY = "pta.mastery"


def iso_to_local(s: str) -> str:
    """2026-11-29T03:29:55.380Z -> 2026-11-29 11:29:55（+08:00）"""
    if not s:
        return ""
    s = s.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return s[:19].replace("T", " ")
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(TZ).strftime("%Y-%m-%d %H:%M:%S")


def load(ls_path: Path) -> dict:
    raw = json.loads(ls_path.read_text(encoding="utf-8"))
    data = raw.get("data", raw)
    out = {}
    out["subs"] = json.loads(data.get(SUB_KEY) or "[]")
    out["prog"] = json.loads(data.get(PROG_KEY) or "{}")
    out["mastery"] = json.loads(data.get(MASTERY_KEY) or "{}")
    out["raw"] = data
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ls", required=True, help="导出的 localStorage JSON（pages-ls.json）")
    ap.add_argument("--apply", action="store_true", help="真写入数据库（默认只报告）")
    ap.add_argument("--user", type=int, default=1, help="写入哪个 user_id（默认 1）")
    args = ap.parse_args()

    payload = load(Path(args.ls))
    subs, prog, mastery = payload["subs"], payload["prog"], payload["mastery"]
    if not subs:
        print("[!] 没有提交记录，退出")
        return 1

    conn = sqlite3.connect(str(DB))
    conn.row_factory = sqlite3.Row
    uid = args.user
    u = conn.execute("SELECT id, token, nickname FROM users WHERE id=?", (uid,)).fetchone()
    if not u:
        print(f"[!] user_id={uid} 不存在")
        return 1
    print(f"目标用户: id={u['id']} token={u['token']} 昵称={u['nickname']}")

    known_pids = {r[0] for r in conn.execute("SELECT id FROM problems")}
    known_langs = {r[1] for r in conn.execute("PRAGMA table_info(submissions)")}

    # ---- 幂等键：库里已有 (problem_id, created_at, verdict) ----
    existing = set()
    for r in conn.execute(
            "SELECT problem_id, created_at, verdict FROM submissions WHERE user_id=?", (uid,)):
        existing.add((int(r["problem_id"] or 0), str(r["created_at"] or ""), str(r["verdict"] or "")))

    rows, skipped_dup, skipped_missing, retime = [], 0, [], 0
    for s in subs:
        pid = int(s.get("problem_id") or 0)
        if pid not in known_pids:
            skipped_missing.append(pid)
            continue
        created = iso_to_local(str(s.get("created_at") or ""))
        if created != str(s.get("created_at") or "")[:19].replace("T", " "):
            retime += 1
        verdict = str(s.get("verdict") or "pending")
        key = (pid, created, verdict)
        if key in existing:
            skipped_dup += 1
            continue
        existing.add(key)
        lang = str(s.get("lang") or "python")
        rows.append({
            "problem_id": pid,
            "lang": lang,
            # 跟前端 doSubmit 的约定一致：text 题、python、cpp
            "interpreter": {"text": "text", "cpp": "gpp", "c": "gcc"}.get(lang, "py313"),
            "code": str(s.get("code") or ""),
            "verdict": verdict,
            "score": int(s.get("score") or 0),
            "max_score": int(s.get("max_score") or s.get("score") or 0),
            "passed": int(s.get("passed") or 0),
            "total": int(s.get("total") or 0),
            "created_at": created,
            "judged_at": created,
            "message": "",
            "source": str(s.get("source") or ""),
        })

    rows.sort(key=lambda r: r["created_at"])
    print(f"\n待导入提交: {len(rows)} 条"
          f"（跳过重复 {skipped_dup}，题目缺失 {len(skipped_missing)}，时间已转本地 {retime}）")
    if skipped_missing:
        print("  题目缺失 pid:", sorted(set(skipped_missing))[:10])
    if rows:
        print(f"  时间范围: {rows[0]['created_at']} -> {rows[-1]['created_at']}")

    # ---- 预演 mastery 结果（逐条重放 + 与现有合并） ----
    cur = {}
    for r in conn.execute("SELECT * FROM mastery WHERE user_id=?", (uid,)):
        cur[int(r["problem_id"])] = dict(r)

    plan = {pid: dict(v) for pid, v in cur.items()}
    for r in rows:
        pid = r["problem_id"]
        m = plan.setdefault(pid, {
            "problem_id": pid, "attempts": 0, "ac_count": 0, "best_score": 0,
            "best_submission_id": None, "last_submission_id": None,
            "last_verdict": "", "last_at": "", "solved_at": "",
            "is_starred": 0, "level": 0, "note": "", "reason": "",
        })
        m["attempts"] = int(m.get("attempts") or 0) + 1
        m["last_verdict"] = r["verdict"]
        m["last_at"] = r["created_at"]
        if r["verdict"] == "AC":
            m["ac_count"] = int(m.get("ac_count") or 0) + 1
            if not m.get("solved_at") or r["created_at"] < m["solved_at"]:
                m["solved_at"] = r["created_at"]
        if r["score"] > int(m.get("best_score") or 0):
            m["best_score"] = r["score"]

    # 笔记/收藏来自 localStorage mastery（服务端字段名对齐）
    for k, v in mastery.items():
        try:
            pid = int(k)
        except (TypeError, ValueError):
            continue
        if pid not in known_pids:
            continue
        m = plan.setdefault(pid, {
            "problem_id": pid, "attempts": 0, "ac_count": 0, "best_score": 0,
            "best_submission_id": None, "last_submission_id": None,
            "last_verdict": "", "last_at": "", "solved_at": "",
            "is_starred": 0, "level": 0, "note": "", "reason": "",
        })
        if v.get("note"):
            m["note"] = v["note"]
        if v.get("reason"):
            m["reason"] = v["reason"]
        if v.get("is_starred"):
            m["is_starred"] = 1

    # localProgress 兜底：有些题只在本地记了 best/solved_at（比如更早的记录没提交体）
    for k, v in prog.items():
        try:
            pid = int(k)
        except (TypeError, ValueError):
            continue
        if pid not in known_pids:
            continue
        m = plan.setdefault(pid, {
            "problem_id": pid, "attempts": 0, "ac_count": 0, "best_score": 0,
            "best_submission_id": None, "last_submission_id": None,
            "last_verdict": "", "last_at": "", "solved_at": "",
            "is_starred": 0, "level": 0, "note": "", "reason": "",
        })
        m["best_score"] = max(int(m.get("best_score") or 0), int(v.get("best_score") or 0))
        if v.get("solved_at") and not m.get("solved_at"):
            m["solved_at"] = str(v["solved_at"])[:19].replace("T", " ")
        m["attempts"] = max(int(m.get("attempts") or 0), int(v.get("attempts") or 0))

    touched = {pid: m for pid, m in plan.items() if pid in cur or m.get("attempts")}
    solved_now = sum(1 for m in touched.values() if m.get("solved_at"))
    score_now = sum(int(m.get("best_score") or 0) for m in touched.values())
    solved_before = sum(1 for m in cur.values() if m.get("solved_at"))
    score_before = sum(int(m.get("best_score") or 0) for m in cur.values())
    print(f"\nmastery：{len(cur)} 条 -> {len(touched)} 条")
    print(f"  已解决 {solved_before} -> {solved_now}")
    print(f"  总分   {score_before} -> {score_now}")
    langs = {}
    for r in rows:
        langs[r["lang"]] = langs.get(r["lang"], 0) + 1
    print(f"  语言分布: {langs}")

    if not args.apply:
        print("\n[dry-run] 没有写库。确认无误后加 --apply 执行。")
        return 0

    backup = DB.with_suffix(f".db.bak-{datetime.now():%Y%m%d%H%M%S}")
    shutil.copy2(DB, backup)
    print(f"\n已备份数据库 -> {backup}")

    with conn:
        for r in rows:
            cur_id = conn.execute(
                """INSERT INTO submissions
                   (problem_id, lang, interpreter, code, verdict, score, passed, total,
                    time_ms, mem_kb, dual_mismatch, message, created_at, judged_at,
                    judge_ms, max_score, user_id)
                   VALUES (?,?,?,?,?,?,?,?,0,0,0,?,?,?,0,?,?)""",
                (r["problem_id"], r["lang"], r["interpreter"], r["code"], r["verdict"],
                 r["score"], r["passed"], r["total"], r["message"], r["created_at"],
                 r["judged_at"], r["max_score"], uid)).lastrowid
            conn.execute(
                """UPDATE mastery SET
                     best_submission_id = CASE WHEN ? > COALESCE(best_score,0)
                                               THEN COALESCE(best_submission_id, ?) ELSE best_submission_id END,
                     last_submission_id = ?
                   WHERE user_id=? AND problem_id=?""",
                (r["score"], cur_id, cur_id, uid, r["problem_id"]))

        for pid, m in touched.items():
            conn.execute(
                """INSERT INTO mastery
                     (user_id, problem_id, attempts, ac_count, best_score, last_verdict, last_at,
                      solved_at, is_starred, level, note, reason)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(user_id, problem_id) DO UPDATE SET
                     attempts   = excluded.attempts,
                     ac_count   = excluded.ac_count,
                     best_score = excluded.best_score,
                     last_verdict = excluded.last_verdict,
                     last_at    = excluded.last_at,
                     solved_at  = excluded.solved_at,
                     is_starred = MAX(mastery.is_starred, excluded.is_starred),
                     note       = CASE WHEN excluded.note <> '' THEN excluded.note ELSE mastery.note END,
                     reason     = CASE WHEN excluded.reason <> '' THEN excluded.reason ELSE mastery.reason END""",
                (uid, pid, int(m.get("attempts") or 0), int(m.get("ac_count") or 0),
                 int(m.get("best_score") or 0), m.get("last_verdict") or "",
                 m.get("last_at") or "", m.get("solved_at") or "",
                 int(m.get("is_starred") or 0), int(m.get("level") or 0),
                 m.get("note") or "", m.get("reason") or ""))

        conn.execute("UPDATE users SET last_seen=? WHERE id=?",
                     (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), uid))

    after_subs = conn.execute("SELECT COUNT(*) FROM submissions WHERE user_id=?", (uid,)).fetchone()[0]
    after_solved = conn.execute(
        "SELECT COUNT(*) FROM mastery WHERE user_id=? AND COALESCE(solved_at,'')<>''", (uid,)).fetchone()[0]
    after_score = conn.execute(
        "SELECT SUM(COALESCE(best_score,0)) FROM mastery WHERE user_id=?", (uid,)).fetchone()[0] or 0
    print(f"写入完成：提交 {after_subs} 条 / 已解决 {after_solved} 题 / 总分 {after_score}")
    conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
