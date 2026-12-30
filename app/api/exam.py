# -*- coding: utf-8 -*-
"""组卷与考试历史。

前端两个接口族：
    GET  /api/exam/pool        → 按条件试抽，只回「能抽多少题 + 几道样例」
    POST /api/exam             → 真的出一份卷子（落库，返回整卷）
    GET  /api/exam             → 我的考试历史（按账号）
    GET  /api/exam/{rid}       → 一份卷子：题目 + 每题当前状态
    POST /api/exam/{rid}/close → 交卷：把当时的判定**快照**进 exam_items
    DELETE /api/exam/{rid}     → 删掉这次记录

★ 为什么不存「用户答案」：答案本来就在 submissions 里。再存一份等于两处真相，
  交卷后两边一改就对不上。exam_items 只存**选题**，判定到交卷时快照一次 ——
  之后题库里的进度再怎么变，这次考试的分数都不再动（历史就该是死的）。
★ 抽题按考点轮转（见 _pick_balanced）：纯随机抽 20 题很可能 12 题都在同一个
  考点上，卷子看着像一页专项训练。按考点轮流取，一份卷子自然铺开。
"""
from __future__ import annotations

import random
import sqlite3
from collections import defaultdict
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from .. import db, users

router = APIRouter(prefix="/api", tags=["exam"])

SUBJECTS = ("python", "cpp", "ds", "linux")
SUBJECT_ORDER = {"python": 0, "cpp": 1, "ds": 2, "linux": 3}
MAX_COUNT = 50


def current_user(request: Request) -> dict:
    """从 X-User-Token 解析当前用户（首见即注册）。"""
    return users.resolve(request.headers.get("x-user-token")) or {}


def _uid(user: dict) -> int:
    uid = int(user.get("id") or 0)
    if not uid:
        raise HTTPException(status_code=400, detail="组卷需要一个身份标识（X-User-Token）")
    return uid


def _norm_subject(subject: str) -> str:
    s = (subject or "").strip().lower()
    if s and s not in SUBJECTS:
        raise HTTPException(status_code=400, detail=f"未知科目「{subject}」")
    return s


def _norm_count(n: int) -> int:
    return max(1, min(MAX_COUNT, int(n or 10)))


# ── 选题 ──────────────────────────────────────────────────────────────

_POOL_SQL = """
    SELECT p.id, p.title, p.subject, p.difficulty, p.question_type,
           p.total_score, p.tags,
           (SELECT x.kp_id FROM problem_kp x WHERE x.problem_id = p.id
            ORDER BY x.kp_id LIMIT 1) AS kp_id
    FROM problems p
    WHERE p.subject IN ('python', 'cpp', 'ds', 'linux')
      {subj}
      {kp}
      {diff}
      {unsolved}
"""


def _pool(subject: str, kp_id: str, difficulty: int, uid: int, only_unsolved: bool) -> list[dict]:
    params: list[Any] = []
    subj = "AND p.subject = ?" if subject else ""
    if subject:
        params.append(subject)
    kp = ""
    if kp_id:
        kp = "AND EXISTS (SELECT 1 FROM problem_kp k WHERE k.problem_id = p.id AND k.kp_id = ?)"
        params.append(kp_id)
    diff = ""
    if difficulty:
        diff = "AND COALESCE(p.difficulty, 0) = ?"
        params.append(int(difficulty))
    unsolved = ""
    if only_unsolved:
        # 只要「没 AC 过」的：做过的题再考一遍没有诊断价值
        unsolved = ("AND NOT EXISTS (SELECT 1 FROM mastery m WHERE m.user_id = ? "
                    "AND m.problem_id = p.id AND m.solved_at <> '')")
        params.append(uid)
    sql = _POOL_SQL.format(subj=subj, kp=kp, diff=diff, unsolved=unsolved)
    return db.query(sql, tuple(params))


def _pick_balanced(rows: list[dict], count: int) -> list[dict]:
    """按考点轮转抽题，再按「难度 → 科目 → 题号」排成卷面。

    ★ 组别先打乱再轮转：不先打乱的话，每份卷子都从同一个考点开始。
    ★ 没有考点的题归成一组（key=''），否则它们永远抽不到。
    """
    if not rows:
        return []
    groups: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        groups[r["kp_id"] or ""].append(r)
    buckets = list(groups.values())
    random.shuffle(buckets)
    for b in buckets:
        random.shuffle(b)

    picked: list[dict] = []
    while len(picked) < count and buckets:
        rest = []
        for b in buckets:
            if len(picked) >= count:
                break
            picked.append(b.pop())
            if b:
                rest.append(b)
        buckets = rest

    picked.sort(key=lambda r: (int(r["difficulty"] or 0),
                              SUBJECT_ORDER.get(r["subject"], 9),
                              int(r["id"])))
    return picked


# ── 状态计算 ──────────────────────────────────────────────────────────

def _status_map(conn: sqlite3.Connection, rid: int, uid: int) -> dict[int, tuple[str, int]]:
    """只取本场已评测的最高分。普通练习、其他试卷和内部错误均不计入。"""
    rows = conn.execute("""
        SELECT s.problem_id, MAX(s.score) AS best, MAX(s.verdict='AC') AS solved
        FROM exam_submissions es JOIN submissions s ON s.id=es.submission_id
        WHERE es.run_id=? AND s.user_id=? AND s.verdict NOT IN ('pending','judging','IE')
        GROUP BY s.problem_id
    """, (rid, uid))
    return {r["problem_id"]: ("AC" if r["solved"] else "WA", int(r["best"] or 0))
            for r in rows}


def _item_view(row: dict, st: tuple[str, int] | None, closed: bool) -> dict:
    """已交卷只读快照，进行中的试卷只看本场提交。"""
    total = int(row["total_score"] or 0)
    if closed:
        verdict = row["verdict"] or "--"
        score = int(row["score"] or 0)
    else:
        verdict, score = st or ("--", 0)
    return {
        "seq": int(row["seq"]),
        "id": int(row["problem_id"]),
        "title": row["title"],
        "subject": row["subject"],
        "difficulty": int(row["difficulty"] or 0),
        "question_type": row["question_type"] or "",
        "total_score": total,
        "choices": db.jloads(row["choices"], []) or [],
        "statement_md": row["statement_md"] or "",
        "kp": row["kp_name"],
        "verdict": verdict,
        "score": score,
    }


def _load_run(rid: int, uid: int) -> dict:
    run = db.query_one(
        "SELECT * FROM exam_runs WHERE id = ? AND user_id = ?", (rid, uid))
    if not run:
        raise HTTPException(status_code=404, detail="没有这份卷子")
    rows = db.query("""
        SELECT ei.seq, ei.problem_id, ei.verdict, ei.score,
               p.title, p.subject, p.difficulty, p.question_type, p.total_score,
               p.choices, p.statement_md,
               (SELECT k.name FROM problem_kp pk JOIN kp k ON k.id = pk.kp_id
                WHERE pk.problem_id = p.id ORDER BY k.sort LIMIT 1) AS kp_name
        FROM exam_items ei
        JOIN problems p ON p.id = ei.problem_id
        WHERE ei.run_id = ?
        ORDER BY ei.seq
    """, (rid,))
    closed = bool(run["closed_at"])
    st = {}
    if not closed:
        with db.connect_ctx() as conn:
            st = _status_map(conn, rid, uid)
    items = [_item_view(r, st.get(int(r["problem_id"])), closed) for r in rows]
    # 按考点出的卷子，卷面上统一显示那个考点的名字：
    # 一道题可能挂好几个考点，库里取的是排在最前的那个，按「树与二叉树」抽的题
    # 却标成「栈」，看着像抽错了。
    if run["kp_id"]:
        k = db.query_one("SELECT name FROM kp WHERE id = ?", (run["kp_id"],))
        if k:
            for x in items:
                x["kp"] = k["name"]
    total_score = sum(x["score"] for x in items)
    max_score = sum(x["total_score"] for x in items)
    return {
        "id": int(run["id"]),
        "title": run["title"],
        "subject": run["subject"],
        "kp_id": run["kp_id"],
        "difficulty": int(run["difficulty"] or 0),
        "only_unsolved": bool(run["only_unsolved"]),
        "created_at": run["created_at"],
        "closed_at": run["closed_at"],
        "closed": closed,
        "items": items,
        "total": len(items),
        "done": sum(1 for x in items if x["verdict"] != "--"),
        "ac": sum(1 for x in items if x["verdict"] == "AC"),
        "score": total_score,
        "max_score": max_score,
    }


# ── 接口 ──────────────────────────────────────────────────────────────

@router.get("/exam/pool")
def pool(subject: str = "", kp: str = "", difficulty: int = 0,
         only_unsolved: bool = False, user: dict = Depends(current_user)):
    """试抽：前端改条件时立刻显示「这一组能抽 N 题」，不满就直接生成一份空卷。"""
    uid = _uid(user)
    subject = _norm_subject(subject)
    rows = _pool(subject, (kp or "").strip(), int(difficulty or 0), uid, only_unsolved)
    sample = [{"id": int(r["id"]), "title": r["title"],
               "subject": r["subject"], "difficulty": int(r["difficulty"] or 0)}
              for r in rows[:6]]
    return {"count": len(rows), "sample": sample}


class CreateIn(BaseModel):
    subject: str = ""
    kp: str = ""
    difficulty: int = 0
    count: int = 10
    only_unsolved: bool = False
    title: str = ""


@router.post("/exam")
def create(body: CreateIn, user: dict = Depends(current_user)):
    uid = _uid(user)
    subject = _norm_subject(body.subject)
    kp_id = (body.kp or "").strip()
    if kp_id:
        k = db.query_one("SELECT id, subject, name FROM kp WHERE id = ?", (kp_id,))
        if not k:
            raise HTTPException(status_code=400, detail=f"没有考点「{kp_id}」")
        if subject and k["subject"] != subject:
            raise HTTPException(status_code=400, detail="考点与科目对不上")
        subject = k["subject"]
    count = _norm_count(body.count)
    difficulty = max(0, min(5, int(body.difficulty or 0)))

    rows = _pool(subject, kp_id, difficulty, uid, body.only_unsolved)
    if not rows:
        raise HTTPException(status_code=400, detail="这个条件下没有可抽的题，换个筛选试试")
    picked = _pick_balanced(rows, count)

    title = (body.title or "").strip()
    if not title:
        bits = []
        if kp_id:
            bits.append(db.query_one("SELECT name FROM kp WHERE id = ?", (kp_id,))["name"])
        elif subject:
            bits.append({"python": "Python", "cpp": "C/C++", "ds": "数据结构", "linux": "Linux"}[subject])
        else:
            bits.append("混合")
        if difficulty:
            bits.append(f"{difficulty} 星")
        if body.only_unsolved:
            bits.append("仅未通过")
        title = " · ".join(bits) + f" · {len(picked)} 题"

    rid = db.insert("exam_runs", {
        "user_id": uid,
        "title": title,
        "subject": subject,
        "kp_id": kp_id,
        "difficulty": difficulty,
        "only_unsolved": 1 if body.only_unsolved else 0,
        "created_at": db.now_iso(),
        "closed_at": "",
    })
    db.executemany(
        "INSERT INTO exam_items (run_id, seq, problem_id, verdict, score) VALUES (?, ?, ?, '', 0)",
        [(rid, i, int(r["id"])) for i, r in enumerate(picked, 1)])
    return _load_run(rid, uid)


@router.get("/exam")
def list_runs(limit: int = 30, user: dict = Depends(current_user)):
    uid = _uid(user)
    limit = max(1, min(100, int(limit or 30)))
    runs = db.query(
        "SELECT * FROM exam_runs WHERE user_id = ? ORDER BY id DESC LIMIT ?", (uid, limit))
    out = []
    for r in runs:
        agg = db.query_one("""
            SELECT COUNT(*) AS n, SUM(score) AS got,
                   SUM(CASE WHEN verdict = 'AC' THEN 1 ELSE 0 END) AS ac
            FROM exam_items WHERE run_id = ?
        """, (int(r["id"]),))
        # 开着的卷子没有快照，分数现算（关了就是死的）
        if r["closed_at"]:
            score = int(agg["got"] or 0)
            ac = int(agg["ac"] or 0)
        else:
            d = _load_run(int(r["id"]), uid)
            score, ac = d["score"], d["ac"]
        out.append({
            "id": int(r["id"]),
            "title": r["title"],
            "subject": r["subject"],
            "kp_id": r["kp_id"],
            "difficulty": int(r["difficulty"] or 0),
            "created_at": r["created_at"],
            "closed_at": r["closed_at"],
            "closed": bool(r["closed_at"]),
            "total": int(agg["n"] or 0),
            "ac": ac,
            "score": score,
        })
    return {"items": out, "total": len(out)}


@router.get("/exam/{rid}")
def get_run(rid: int, user: dict = Depends(current_user)):
    return _load_run(rid, _uid(user))


@router.post("/exam/{rid}/close")
def close_run(rid: int, user: dict = Depends(current_user)):
    uid = _uid(user)
    # 交卷与本场提交串行；若判题还在进行，回滚关闭操作，避免把未完成的题冻结成零分。
    with db.bulk() as conn:
        changed = conn.execute(
            "UPDATE exam_runs SET closed_at=? WHERE id=? AND user_id=? AND closed_at=''",
            (db.now_iso(), rid, uid))
        if changed.rowcount:
            pending = conn.execute("""
                SELECT 1 FROM exam_submissions es JOIN submissions s ON s.id=es.submission_id
                WHERE es.run_id=? AND s.user_id=? AND s.verdict IN ('pending','judging') LIMIT 1
            """, (rid, uid)).fetchone()
            if pending:
                raise HTTPException(status_code=409, detail="本场还有题目正在评测，请稍后再交卷")
            status = _status_map(conn, rid, uid)
            items = conn.execute("SELECT seq, problem_id FROM exam_items WHERE run_id=?",
                                 (rid,)).fetchall()
            conn.executemany(
                "UPDATE exam_items SET verdict=?, score=? WHERE run_id=? AND seq=?",
                [(*status.get(r["problem_id"], ("--", 0)), rid, r["seq"]) for r in items])
    return _load_run(rid, uid)


@router.delete("/exam/{rid}")
def delete_run(rid: int, user: dict = Depends(current_user)):
    uid = _uid(user)
    with db.bulk() as conn:
        removed = conn.execute("DELETE FROM exam_runs WHERE id=? AND user_id=?", (rid, uid))
        if not removed.rowcount:
            raise HTTPException(status_code=404, detail="没有这份卷子")
        conn.execute("DELETE FROM exam_items WHERE run_id=?", (rid,))
    return {"ok": True}
