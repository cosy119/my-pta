"""复习排期（间隔复习）—— review_states 表。

★ 为什么落库：前端原来把排期只放在 localStorage 的 state.review 里，
  换浏览器 / 清缓存就整份归零，「今天该复习哪几题」「复习日历」直接失效。
  表结构照前端那份对象 1:1 搬（due/days/wrong/streak/last/res），不多加字段
  —— 两边形状一致，同步时不需要翻译层。

★ 到期日 due 存 `YYYY-MM-DD` 本地日期，**不存毫秒时间戳**：
  按自然日比较才不会出现「23:50 做完，第二天就判到期」这种跨天误差，
  也不会因为设备时区不同而错位（旧数据在启动时由前端一次性迁移）。

★ 匿名（没带 X-User-Token）也返回 200 空集合，不返回 401：
  静态站（GitHub Pages）没有后端，前端要能安静地失败回落本地，
  401 会在浏览器控制台里刷一片红，没有意义。
"""
from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException, Request

from .. import db, users

router = APIRouter(prefix="/api", tags=["reviews"])

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DAYS_MAX = 3650          # 间隔上限（10 年）—— 兜住前端算错的脏数据
BATCH_MAX = 2000         # 一次 PUT 最多几条，防止整库刷
RES_MAX = 16


def current_user(request: Request) -> dict:
    """从 X-User-Token 解析当前用户（首见即注册）。"""
    return users.resolve(request.headers.get("x-user-token")) or {}


def _norm_due(v) -> str:
    """到期日只收 YYYY-MM-DD 或空串（空 = 还没排期）。"""
    s = ("" if v is None else str(v)).strip()
    if not s:
        return ""
    if not DATE_RE.match(s):
        raise HTTPException(status_code=400, detail=f"due 必须是 YYYY-MM-DD（收到「{s}」）")
    return s


def _norm_int(v, name: str, lo: int, hi: int) -> int:
    try:
        n = int(v)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail=f"{name} 必须是整数")
    if n < lo or n > hi:
        raise HTTPException(status_code=400, detail=f"{name} 必须在 {lo}~{hi} 之间")
    return n


def _shape(r: dict) -> dict:
    """与前端 state.review[id] 同形：wrong/days/due/at/streak。"""
    return {
        "problem_id": int(r["problem_id"]),
        "due": r.get("due") or "",
        "days": int(r.get("days") or 1),
        "wrong": int(r.get("wrong") or 0),
        "streak": int(r.get("streak") or 0),
        "last": r.get("last") or "",
        "res": r.get("res") or "",
    }


@router.get("/reviews")
def list_reviews(user: dict = Depends(current_user)):
    """当前用户的全部复习排期。前端首屏拉一次，整块替换本地缓存。"""
    uid = int(user.get("id") or 0)
    if not uid:
        return {"items": [], "total": 0}
    rows = db.query("""
        SELECT problem_id, due, days, wrong, streak, last, res
        FROM review_states
        WHERE user_id = ?
        ORDER BY due ASC, problem_id ASC
    """, (uid,))
    return {"items": [_shape(r) for r in rows], "total": len(rows)}


@router.put("/reviews")
def put_reviews(body: dict, user: dict = Depends(current_user)):
    """批量写入排期（幂等 upsert）。

    ★ 批量而不是逐题 PATCH：做完一轮练习会同时产生十几条排期，
      一条一个请求既慢又容易半途断掉，留下「一半新一半旧」的排期。
      整批一个事务写完，要么全成要么全不成。
    """
    uid = int(user.get("id") or 0)
    if not uid:
        return {"ok": True, "saved": 0, "skipped": "no-user"}

    items = body.get("items")
    if not isinstance(items, list):
        raise HTTPException(status_code=400, detail="items 必须是数组")
    if len(items) > BATCH_MAX:
        raise HTTPException(status_code=400, detail=f"一次最多同步 {BATCH_MAX} 条")

    rows: list[tuple] = []
    for it in items:
        if not isinstance(it, dict):
            raise HTTPException(status_code=400, detail="items 里每项都要是对象")
        try:
            pid = int(it.get("problem_id"))
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="problem_id 必须是整数")
        rows.append((
            uid, pid,
            _norm_due(it.get("due")),
            _norm_int(it.get("days", 1), "days", 1, DAYS_MAX),
            _norm_int(it.get("wrong", 0), "wrong", 0, 1),
            _norm_int(it.get("streak", 0), "streak", 0, 100000),
            ("" if it.get("last") is None else str(it.get("last")))[:32],
            ("" if it.get("res") is None else str(it.get("res")))[:RES_MAX],
        ))

    if rows:
        db.executemany("""
            INSERT INTO review_states
                   (user_id, problem_id, due, days, wrong, streak, last, res)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id, problem_id) DO UPDATE SET
                   due    = excluded.due,
                   days   = excluded.days,
                   wrong  = excluded.wrong,
                   streak = excluded.streak,
                   last   = excluded.last,
                   res    = excluded.res
        """, rows)
    return {"ok": True, "saved": len(rows)}


@router.delete("/reviews/{pid}")
def drop_review(pid: int, user: dict = Depends(current_user)):
    """撤销一道题的排期（前端「清空复习记录」时用）。"""
    uid = int(user.get("id") or 0)
    if not uid:
        return {"ok": True, "deleted": 0}
    n = db.execute("DELETE FROM review_states WHERE user_id=? AND problem_id=?", (uid, pid))
    return {"ok": True, "deleted": n}
