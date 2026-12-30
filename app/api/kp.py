# -*- coding: utf-8 -*-
"""考点视图（只读）。

前端「考点页」只走这两个接口：
  GET /api/kp?subject=python     → 考点清单 + 每考点题数 / 本人已过几题
  GET /api/kp/{kp_id}            → 该考点下的题目列表

★ 全部只读，不带写通道：考点是题库标签算出来的，用户改不了，
  也不该在页面上产生「我改了一个考点名」这种没人能追溯的状态。
★ 匿名（没带 X-User-Token）返回 solved 全 0 而不是 401：
  静态站没有后端，页面要能安静降级；跨域 401 只会在控制台刷红。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request

from .. import db, kp as kpmod, users

router = APIRouter(prefix="/api", tags=["kp"])

SUBJECTS = ("python", "cpp", "ds", "linux")


def current_user(request: Request) -> dict:
    """从 X-User-Token 解析当前用户（首见即注册）。"""
    return users.resolve(request.headers.get("x-user-token")) or {}


@router.get("/kp")
def list_kp(subject: str = "", user: dict = Depends(current_user)):
    subject = (subject or "").strip().lower()
    if subject and subject not in SUBJECTS:
        raise HTTPException(status_code=400, detail=f"未知科目「{subject}」")
    uid = int(user.get("id") or 0)
    items = kpmod.list_kp(subject, uid)
    ratio = kpmod.unmapped_ratio(subject, uid)
    return {"items": items, "total": len(items), "coverage": ratio}


@router.get("/kp/{kp_id}")
def get_kp(kp_id: str, user: dict = Depends(current_user)):
    row = db.query_one(
        "SELECT id, subject, name, sort FROM kp WHERE id = ?", (kp_id,))
    if not row:
        raise HTTPException(status_code=404, detail="没有这个考点")
    items = kpmod.problems_of(kp_id)
    return {
        "kp": dict(row),
        "items": [
            {
                "id": int(r["id"]),
                "title": r["title"],
                "subject": r["subject"],
                "difficulty": int(r["difficulty"] or 2),
                "question_type": r["question_type"] or "",
            }
            for r in items
        ],
        "total": len(items),
    }
