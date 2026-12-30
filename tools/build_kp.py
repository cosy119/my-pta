# -*- coding: utf-8 -*-
"""考点映射的「体检 + 落库」工装。

定义本体在 app/kp.py（KP_DEFS 与 TITLE_KP），这里只做两件事：
  1. --report：算覆盖率、打印每科考点命中数、列出没挂上考点的标签
  2. --apply：调用 app.kp.rebuild() 把三张表全量重算一遍

用法
----
    python tools/build_kp.py                              # 只看
    python tools/build_kp.py --dump unmapped.csv          # 顺手导出未映射清单
    python tools/build_kp.py --apply                      # 落库
    python tools/build_kp.py --min-cov 85                 # 覆盖率不够就非零退出

什么时候该跑
------------
加了一批题、或者改了 KP_DEFS 的别名之后。服务启动时会自动判「映射数量和题库
对不上」并重建（见 app/kp.py:sync_if_needed），所以 --apply 只是本地想立刻看结果时用。
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.kp import (  # noqa: E402
    CHAPTER_PAT, KP_DEFS, SERIES, SUBJECTS, SUBJECT_NAME, build_index, match_problem,
)


def load_rows():
    from app import db
    return [dict(r) for r in db.query("SELECT id, subject, title, tags FROM problems")]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", action="store_true", help="只打报告（默认行为）")
    ap.add_argument("--apply", action="store_true", help="写库")
    ap.add_argument("--dump", default="", help="未映射清单 CSV 路径")
    ap.add_argument("--min-cov", type=float, default=0.0, help="覆盖率低于此值则以 1 退出")
    args = ap.parse_args()

    idx = build_index()
    rows = load_rows()

    per_subj_total = Counter()
    per_subj_hit = Counter()
    per_subj_kp = defaultdict(Counter)
    unmapped = defaultdict(Counter)
    no_tag = Counter()

    for r in rows:
        subj = r["subject"]
        per_subj_total[subj] += 1
        try:
            tags = json.loads(r["tags"] or "[]")
        except Exception:
            tags = []
        if not tags:
            no_tag[subj] += 1
        links, hits = match_problem(subj, r["title"], tags, idx)
        for k in hits:
            per_subj_kp[subj][k] += 1
        for t in tags:
            if t not in links:
                unmapped[subj][t] += 1
        if hits:
            per_subj_hit[subj] += 1

    unknown_by = {s: Counter({t: c for t, c in unmapped[s].items()
                              if not CHAPTER_PAT.match(t) and t not in SERIES})
                  for s in SUBJECTS}

    print("=" * 66)
    for subj in SUBJECTS:
        tot, hit = per_subj_total[subj], per_subj_hit[subj]
        pct = hit * 100.0 / tot if tot else 0
        print(f"{SUBJECT_NAME[subj]:<8} 题 {tot:4d} | 有考点 {hit:4d} ({pct:5.1f}%) | "
              f"无标签 {no_tag[subj]:3d} | 考点 {len(KP_DEFS[subj]):2d} 个 | "
              f"未映射知识点 {len(unknown_by[subj]):3d} 种")
    print("=" * 66)

    for subj in SUBJECTS:
        print(f"\n── {SUBJECT_NAME[subj]} 考点命中 ──")
        for kp_id, name, _ in KP_DEFS[subj]:
            c = per_subj_kp[subj][kp_id]
            bar = "█" * min(28, int(c / max(1, per_subj_total[subj] / 40)))
            print(f"  {c:4d}  {name:<12} {bar}")
        dead = [n for k, n, _ in KP_DEFS[subj] if per_subj_kp[subj][k] == 0]
        if dead:
            print(f"  ⚠ 零命中考点：{'、'.join(dead)}")

    for subj in SUBJECTS:
        unknown = unknown_by[subj]
        chap = [t for t in unmapped[subj] if CHAPTER_PAT.match(t)]
        ser = [t for t in unmapped[subj] if t in SERIES]
        print(f"\n── {SUBJECT_NAME[subj]} 未映射知识点标签：{len(unknown)} 种 / 命中 {sum(unknown.values())} 次")
        print("  " + "、".join(f"{t}({c})" for t, c in unknown.most_common(25)))
        print(f"  另：课程章节类 {len(chap)} 种、批次/题型类 {len(ser)} 种 —— 不计入考点")

    if args.dump:
        with open(args.dump, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["subject", "tag", "count", "kind"])
            for subj in SUBJECTS:
                for t, c in unmapped[subj].most_common():
                    if CHAPTER_PAT.match(t):
                        kind = "chapter"
                    elif t in SERIES:
                        kind = "series"
                    else:
                        kind = "unknown"
                    w.writerow([subj, t, c, kind])
        print(f"\n未映射清单已写入 {args.dump}")

    if args.apply:
        from app import db, kp as kpmod
        db.init_db()          # 新表在这里建；老库也会顺手补列
        n = kpmod.rebuild()
        print(f"\n已落库：kp {n['kp']} 条 / tag_kp {n['tag_kp']} 条 / problem_kp {n['problem_kp']} 条")

    worst = min((per_subj_hit[s] * 100.0 / per_subj_total[s]) for s in SUBJECTS if per_subj_total[s])
    if args.min_cov and worst < args.min_cov:
        print(f"\n✗ 最低覆盖率 {worst:.1f}% < {args.min_cov:.0f}%")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
