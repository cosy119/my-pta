"""把题库导出成静态 JSON + 生成 GitHub Pages 站点。

为什么需要这个
--------------
前端要放到 GitHub Pages（纯静态，没有 Python）。所以：

1. **题目列表**必须能在没有后端时也显示出来 → 导出成 `docs/problems.json`
2. 理论题、Python 和 C/C++ 题在浏览器本地判
3. 后端连不上时，前端仍能浏览题目、运行 Python、保存本地进度

产出（都在 docs/ 下）
--------------------
- `index.html`   ← 从 web/index.html 拷过来
- `problems.json` ← 题库快照（含题面、样例、分值；**不含**参考解）
- `.nojekyll`     ← 别让 GitHub Pages 用 Jekyll 处理

用法
----
    python tools/export_static.py            # 导出到 docs/
    python tools/export_static.py --out dist # 换个目录
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import _console                                                   # noqa: E402
from app import db, scoring, seed                             # noqa: E402
from app.question_types import LABELS as QUESTION_TYPE_LABELS   # noqa: E402
from app.section_order import SUBJECT_ORDER, ranks_from_db        # noqa: E402

WEB = ROOT / "web"
DEFAULT_OUT = ROOT / "docs"

# 这些字段是「内部资料」，绝不外传
_STRIP_FIELDS = ("reference_solution", "ref_interpreter", "ai_meta", "ai_model")

# 轻索引里留哪些字段（`bank/index.json`）。
# 判据只有一条：**列表页要不要用**。题面、样例、测试点、输入输出格式都在进题时才用，
# 一律不放 —— 它们占了整包的 87%，放进来就等于没拆。
# `choices` 不放：列表只显示「单选题」这个标签，选项在进题时才渲染。
_LIGHT_FIELDS = (
    "id", "subject", "line", "title", "question_type", "difficulty", "total_score",
    "tags", "source_section", "testcase_count", "hidden_count", "points_sum",
    "status", "is_choice",
)

# 单题测试点超过这个体积就单独成文件（见 write_split 的说明）。
# 50 KB 的由来：实测全库只有 10 道题超线，拆走后 DS 包 5.76 MB → 0.65 MB；
# 而阈值再往下调（比如 20 KB）受益很小，反而多出几十个小文件、多几十次请求。
CASE_SPLIT_LIMIT = 50 * 1024


def build_bank(with_cases: bool = False) -> dict:
    """把库里的题目拼成前端能直接吃的结构。

    with_cases=True 时**额外把隐藏测试点也下发**（前端本地判题需要 stdin + 期望输出）。
    默认 False，与历史行为完全一致：隐藏点只给个数，内容不出库。

    ★ 实测（204 题）：342 个隐藏点全量下发只占 **8.4 KB**
      —— problems.json 从 267 KB → 275 KB，只涨 3%。所以「下发隐藏点」在体积上
      根本不是问题，唯一需要权衡的是「学生能看到期望输出」这件事本身。
    """
    # ★ subject / choices 必须一起导：前端要靠它们做「科目分类」和渲染选择题选项。
    #   选择题的正确答案在 expected_stdout 里（且这些题 is_sample=0），所以给 options 不泄题。
    rows = db.query("""
        SELECT id, subject, line, question_type, title, difficulty, total_score, tags, choices,
               statement_md, input_format, output_format, constraints_md,
               time_limit_ms, memory_limit_mb, checker, float_eps,
               source_section, source_anchor, origin, status
        FROM problems
        WHERE status = 'published'
        ORDER BY id ASC
    """)

    items: list[dict] = []
    for p in rows:
        for f in _STRIP_FIELDS:
            p.pop(f, None)
        p["tags"] = db.jloads(p["tags"], [])
        p["choices"] = db.jloads(p["choices"], [])
        p["is_choice"] = bool(p["choices"])
        p["subject"] = p.get("subject") or "python"

        # 测试点：样例全给（题面要用），隐藏点**只给个数和分值**，内容绝不出库
        cases = db.query(
            "SELECT id, ord, stdin, expected_stdout, is_sample, points, explanation, kind "
            "FROM testcases WHERE problem_id=? ORDER BY ord, id", (p["id"],))
        p["testcase_count"] = len(cases)
        p["samples"] = [
            {"id": c["id"], "ord": c["ord"], "stdin": c["stdin"],
             "expected_stdout": c["expected_stdout"], "explanation": c["explanation"]}
            for c in cases if c["is_sample"]
        ]
        p["hidden_count"] = sum(1 for c in cases if not c["is_sample"])
        # 前端本地判题需要**完整的**测试点（含期望输出与分值）→ 只有显式开启才带出来。
        # 不开时**不加这个键**，保证默认导出与历史产物字节级一致（只有时间戳在变）。
        #
        # ★ 给的是全量（样例 + 隐藏）而不是只有隐藏点：判题要按 ord 把所有点都过一遍，
        #   分值也才能和后端 scoring.grade 对上。
        if with_cases:
            p["cases"] = [
                {"ord": c["ord"], "is_sample": bool(c["is_sample"]),
                 "stdin": c["stdin"], "expected_stdout": c["expected_stdout"],
                 "points": int(c["points"] or 0)}
                for c in cases
            ]

        # 测试点分值（前端展示用；判题时后端会再算一遍）
        raw = [c["points"] for c in cases]
        p["case_points"] = scoring.normalize_points(raw, int(p["total_score"] or 100))
        p["points_sum"] = sum(p["case_points"])

        items.append(p)

    # ★ 导出时就按「科目 → 分节教学路径 → 难度 → 录入序」排好：
    #   静态站没有后端，前端要自己排一遍才一致 —— 快照里直接排好，
    #   前端拿到的顺序就与后端 /api/problems **逐条一致**（省掉前端那次重排）。
    #   序号与后端用的是同一份表（app/section_order.py）。
    section_ranks = ranks_from_db()

    def _sort_key(p: dict) -> tuple:
        subject = str(p.get("subject") or "python")
        section = str(p.get("source_section") or "")
        rank = (section_ranks.get(subject) or {}).get(section)
        if rank is None:
            rank = 100000
        try:
            diff = int(p.get("difficulty") or 1)
        except (TypeError, ValueError):
            diff = 1
        return (SUBJECT_ORDER.get(subject, 9), int(rank), diff, int(p.get("id") or 0))

    items.sort(key=_sort_key)

    return {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "count": len(items),
        "total_score": sum(int(p["total_score"] or 0) for p in items),
        "total_testcases": sum(p["testcase_count"] for p in items),
        # ★ 分节教学路径序号：静态站没有后端，前端要靠它排分组顺序
        #   （与 /api/meta 返回的是同一份，源在 app/section_order.py）
        "section_ranks": ranks_from_db(),
        # ★ 题型展示顺序（由易到难）：静态站没有 /api/meta 也得知道顺序
        "question_types": [{"key": k, "label": v} for k, v in QUESTION_TYPE_LABELS.items()],
        "items": items,
    }


def write_split(bank: dict, out_dir: Path) -> dict:
    """把题库拆成「轻索引 + 按科目整包」，解决首屏要下 8.7 MB 的问题。

    为什么要拆
    ----------
    全量快照里 `cases`（测试点）占 81%，而其中**数据结构一科就占 5.5 MB**。
    静态站用 GitHub Pages，国内直连只有 20~30 KB/s —— 首屏等一个 8.7 MB
    的 JSON 要两三分钟，中途一断（fetch 没有重试）页面就只剩空白。
    列表页真正需要的只有 id/标题/分节/题型/难度/分值这些轻字段。

    ★ 二次拆分：单题测试点超 50 KB 的，自己单独成 `bank/cases/<id>.json`
    ----------------------------------------------------------------------
    第一次拆分之后仍然是「进一科下一整包」，而重活全压在某几道压测题上：
    DS 一科 5.76 MB 里，9 道题就占 88.7%，其中 #409「差分：区间加与单点查」
    **单题 3.44 MB**（4 个测试点，每个 800 KB 输入）。按国内 4.4 KB/s 算，
    点进数据结构要等 22 分钟 —— 而这些数据只有真去做那 9 道题时才用得上。

    所以：超阈值的题，科目包里只留 `cases: []` + `cases_split: true`
    （外加 `cases_bytes` 好让前端报进度），内容进题时再单独拉。
    实测 DS 包 5.76 MB → 0.65 MB。

    产物
    ----
    - `bank/index.json`  轻索引：列表、统计、进度、错题本、收藏全靠它（约 0.5 MB）
    - `bank/<科目>.json` 该科目的条目（题面 + 样例 + **小**测试点），进题时才拉。
      带 `?v=<asset_version>` 可以长期缓存 —— 题库不变就不用重下。
    - `bank/cases/<id>.json` 超大测试点，只在真做那道题时拉。

    兼容
    ----
    `problems.json` 照旧导出（老前端 / 兜底，**不拆**），新前端优先读 `bank/index.json`。
    """
    ver = datetime.now().strftime("%Y%m%d%H%M%S")
    subjects = sorted({str(p.get("subject") or "python") for p in bank["items"]})

    # separators 用最紧凑的写法：这些文件是给机器读的，缩进纯粹浪费流量
    dump = lambda obj: json.dumps(obj, ensure_ascii=False, separators=(",", ":"))  # noqa: E731

    # 先量一遍谁超重（量完就不用再量第二次）
    heavy: dict[int, int] = {}
    for p in bank["items"]:
        cs = p.get("cases")
        if not cs:
            continue
        n = len(dump(cs).encode("utf-8"))
        if n > CASE_SPLIT_LIMIT:
            heavy[p["id"]] = n

    index = {k: v for k, v in bank.items() if k != "items"}
    index["asset_version"] = ver
    index["split"] = True
    index["subjects"] = subjects
    index["cases_split"] = sorted(heavy)
    index["items"] = []
    for p in bank["items"]:
        q = {k: p[k] for k in _LIGHT_FIELDS if k in p}
        # 前端要知道「这题有没有测试点」（决定能不能本地判题），但不该为此
        # 把测试点本身也拉下来 —— 给个布尔就行。
        # ★ 这里必须按**拆之前**的 p 算：拆过的题 cases 已经是空的。
        q["has_cases"] = bool(p.get("cases"))
        index["items"].append(q)

    bank_dir = out_dir / "bank"
    bank_dir.mkdir(parents=True, exist_ok=True)
    (bank_dir / "index.json").write_text(dump(index), encoding="utf-8")

    case_dir = bank_dir / "cases"
    # 上一版拆出来的文件先清掉，否则重新导出后题库变了会留下孤儿文件
    if case_dir.is_dir():
        shutil.rmtree(case_dir)
    if heavy:
        case_dir.mkdir(parents=True, exist_ok=True)

    small_cases = 0
    for sub in subjects:
        items = []
        for p in bank["items"]:
            if str(p.get("subject") or "python") != sub:
                continue
            pid = p["id"]
            if pid in heavy:
                (case_dir / ("%s.json" % pid)).write_text(
                    dump({"id": pid, "asset_version": ver,
                          "cases": p.get("cases") or []}), encoding="utf-8")
                q = dict(p)
                q["cases"] = []
                q["cases_split"] = True
                q["cases_bytes"] = heavy[pid]
                items.append(q)
                continue
            small_cases += len(p.get("cases") or [])
            items.append(p)
        part = {"subject": sub, "asset_version": ver, "items": items}
        (bank_dir / ("%s.json" % sub)).write_text(dump(part), encoding="utf-8")

    # 考点层：离线页面（#/kp）要的映射。只有「考点名 + 题目 id」，约 40 KB。
    # 放进 index.json 会让每次首屏都多背一份用不上的数据，只在点进考点页时才拉，
    # 所以单独成文件。★ 库里还没有考点（老库、没跑过 rebuild）时写空表，
    # 前端会走「暂无考点」分支，而不是拿一个 404 让它去猜。
    kp_rows = list(db.query("SELECT id, subject, name, sort FROM kp ORDER BY subject, sort"))
    kp_map: dict[str, list[int]] = {}
    for r in db.query("SELECT kp_id, problem_id FROM problem_kp ORDER BY kp_id, problem_id"):
        kp_map.setdefault(r["kp_id"], []).append(int(r["problem_id"]))
    # 覆盖率也带上：在线由 /api/kp 的 coverage 给出，离线原来没有这一项，
    # 于是页脚那句「另有 N 道题没归到考点」只有连后端才看得到 —— 两边不一致。
    kp_all = db.query_one("SELECT COUNT(*) AS c FROM problems")["c"]
    kp_unmapped = db.query_one(
        "SELECT COUNT(*) AS c FROM problems p "
        "WHERE NOT EXISTS (SELECT 1 FROM problem_kp k WHERE k.problem_id = p.id)")["c"]
    (bank_dir / "kp.json").write_text(dump({
        "asset_version": ver,
        "items": [{"id": r["id"], "subject": r["subject"], "name": r["name"], "sort": r["sort"]}
                  for r in kp_rows],
        "map": kp_map,
        "coverage": {"total": int(kp_all), "unmapped": int(kp_unmapped)},
    }), encoding="utf-8")

    return {"version": ver, "subjects": subjects,
            "kp": len(kp_rows),
            "kp_bytes": (bank_dir / "kp.json").stat().st_size,
            "index_bytes": (bank_dir / "index.json").stat().st_size,
            "cases_split": len(heavy),
            "cases_bytes": sum(heavy.values()),
            "parts": {sub: (bank_dir / ("%s.json" % sub)).stat().st_size for sub in subjects}}


def export(out_dir: Path, with_cases: bool = False) -> None:
    db.init_db()
    seed.sync_question_types()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1) 题库
    bank = build_bank(with_cases=with_cases)
    (out_dir / "problems.json").write_text(
        json.dumps(bank, ensure_ascii=False, indent=1), encoding="utf-8")
    n_hidden = sum(1 for p in bank["items"]
                   for c in (p.get("cases") or []) if not c["is_sample"])
    extra = "（含 %d 个隐藏测试点）" % n_hidden if with_cases else "（隐藏点未下发）"
    print("题目 %d 道 / %d 分 / %d 个测试点 %s → %s"
          % (bank["count"], bank["total_score"], bank["total_testcases"], extra,
             out_dir / "problems.json"))

    # 1.5) 分片：轻索引 + 按科目整包（首屏不再需要下 8.7 MB）
    sp = write_split(bank, out_dir)
    print("分片 → %s  （索引 %.0f KB / %s）"
          % (out_dir / "bank", sp["index_bytes"] / 1024,
             "  ".join("%s %.0f KB" % (k, v / 1024) for k, v in sp["parts"].items())))
    if sp["cases_split"]:
        print("      超大测试点单独拆出 %d 道 / %.1f MB → %s/cases/"
              % (sp["cases_split"], sp["cases_bytes"] / 1048576, out_dir / "bank"))

    # 2) 前端
    if WEB.exists():
        for f in WEB.iterdir():
            if f.is_file():
                shutil.copy2(f, out_dir / f.name)
        for name in ("python", "pyodide", "clang", "editor", "notes"):
            src = WEB / name
            if src.is_dir():
                shutil.copytree(src, out_dir / name, dirs_exist_ok=True)
        # Keep the browser comparator identical to the server comparator.
        shutil.copy2(ROOT / "app" / "judge" / "compare.py",
                     out_dir / "python" / "compare.py")
        print("前端已拷到", out_dir)

    # 2.5) 笔记（Obsidian）
    # ★ vault 在别人的 Obsidian 目录里，CI 上没有 → 扫不到就跳过。
    #   注意**不要**去清空 docs/notes：那份产物是提交进仓库、由 Pages 直接发布的。
    sys.path.insert(0, str(ROOT / "tools"))
    try:
        import export_notes                                            # noqa: E402
        vault = export_notes.default_vault()
        if vault.is_dir():
            res = export_notes.build(vault, out_dir / "notes")
            print("笔记 %d 篇 / %.1f 万字 → %s"
                  % (res["index"]["count"], res["index"]["total_chars"] / 10000,
                     out_dir / "notes"))
        else:
            print("跳过笔记导出（vault 不存在：%s）" % vault)
    except Exception as e:                                             # noqa: BLE001
        print("⚠ 笔记导出失败：%s（docs/notes 里已有的产物保持不动）" % e)

    # 3) 别让 Jekyll 处理（否则 _ 开头的文件会被吃掉）
    (out_dir / ".nojekyll").write_text("", encoding="utf-8")

    # 4) 一个最小的 CORS 说明，免得以后忘了
    (out_dir / "backend.txt").write_text(
        "理论题、Python 和 C/C++ 题可直接在浏览器中判题，无需安装后端。\n"
        "浏览器 C/C++ 使用 Clang/WASI，首次加载约 29 MB；与 GCC 后端可能略有差异。\n",
        encoding="utf-8")

    print("\n产物清单：")
    for f in sorted(out_dir.rglob("*")):
        if f.is_file():
            print("  %-32s %8d 字节" % (f.relative_to(out_dir), f.stat().st_size))


def main() -> int:
    ap = argparse.ArgumentParser(description="导出静态题库 + 生成 Pages 站点")
    ap.add_argument("--out", default=str(DEFAULT_OUT), help="输出目录（默认 docs/）")
    ap.add_argument("--with-cases", action="store_true",
                    help="把隐藏测试点也导出（前端本地判题用；实测仅 +8.4 KB）")
    args = ap.parse_args()
    export(Path(args.out), with_cases=args.with_cases)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
