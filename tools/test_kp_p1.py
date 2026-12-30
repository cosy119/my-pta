"""临时库验证考点覆盖、跨考点去重、规则更新及旧记录保留。"""
from __future__ import annotations

import json
import os
from collections import defaultdict
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))


def check(docs=ROOT / "docs"):
    with tempfile.TemporaryDirectory(prefix="pta-kp-") as tmp:
        target = Path(tmp) / "test.db"
        os.environ["PTA_DB"] = str(target)
        from app import db, kp, seed, users, config
        from app.api.kp import list_kp
        from app.problems_bank_py_final import PY_FINAL_PROBLEMS
        from tools.pyfinal_topics import TOPICS
        from tools.export_static import write_split

        assert config.get().db_path == target
        db.init_db()
        seed.ensure()
        assert kp.sync_if_needed()
        assert not kp.sync_if_needed()
        final = {p["title"]: p["tags"] for p in PY_FINAL_PROBLEMS}
        assert final.keys() == TOPICS.keys()
        assert all(set(TOPICS[k]) <= set(tags) for k, tags in final.items())
        by_title = {p["title"]: p for p in db.query("SELECT id, title, tags FROM problems")}

        def mapping():
            result = defaultdict(set)
            for row in db.query("""SELECT title, kp_id FROM problem_kp
                                   JOIN problems ON problems.id=problem_kp.problem_id"""):
                result[row["title"]].add(row["kp_id"])
            return result

        live = mapping()
        assert len(final) == 462 and all(live.get(title) for title in final)
        for title, key in [
            ("sdut-汉明距离", "py-base"), ("sdut-判断回文字符串", "py-str"),
            ("sdut-冒泡排序中数据交换的次数", "py-sort"), ("sdut-字典合并", "py-dictset"),
            ("sdut-列表数字元素加权和(2)", "py-rec"), ("sdut-oop-6 计算各种图形的周长（多态）", "py-oop"),
            ("jmu-python-数据异常处理", "py-exc"),
        ]:
            assert key in live[title], (title, live.get(title))
        print("PASS 462 final-review questions mapped, including representative topics")

        def read(name):
            return json.loads((docs / name).read_text(encoding="utf8"))

        index = read("bank/index.json")
        static = read("bank/kp.json")
        titles = {p["id"]: p["title"] for p in index["items"]}
        offline = defaultdict(set)
        for key, ids in static["map"].items():
            assert len(ids) == len(set(ids))
            for pid in ids:
                offline[titles[pid]].add(key)
        assert live == offline
        assert len(live) == len(titles) == len(by_title) == 1986
        assert len(static["items"]) == len(kp.list_kp()) == 76
        assert static["coverage"] == {"total": len(titles), "unmapped": 0}
        assert kp.unmapped_ratio() == {"total": len(titles), "unmapped": 0, "solved": 0}
        for subject in kp.SUBJECTS:
            assert kp.unmapped_ratio(subject)["unmapped"] == 0
        for title, key in [
            ("子集异或的最大值", "py-base"), ("try 里 return，finally 仍执行", "py-exc"),
            ("约瑟夫环", "ds-list"), ("图的常用存储结构", "ds-graph"),
            ("noexcept 的使用原则", "cpp-exc"), ("STL 常用算法的时间复杂度", "cpp-stl"),
            ("查看文件上的 ACL 规则", "lx-perm"), ("用 curl 只看 HTTP 响应头", "lx-net"),
        ]:
            assert live[title] == {key}, (title, live[title])
        for bank in (index, read("bank/python.json"), read("problems.json")):
            published = {p["title"]: p["tags"] for p in bank["items"] if p["title"] in final}
            assert published == final
        print("PASS all static tags, membership and coverage match backend", len(live), len(titles))

        uid = users.user_id_of(None)
        pid = by_title["负数整除是向下取整"]["id"]
        db.insert("mastery", {"user_id": uid, "problem_id": pid, "attempts": 1, "ac_count": 1,
                              "best_score": 10, "solved_at": "2026-12-15 10:00:00", "note": "keep"})
        result = list_kp(user={"id": uid})
        assert sum(k["solved"] for k in result["items"]) == 2
        assert result["coverage"]["solved"] == 1
        assert list_kp("python", user={"id": uid})["coverage"]["solved"] == 1
        assert list_kp("ds", user={"id": uid})["coverage"]["solved"] == 0
        assert list_kp(user={})["coverage"]["solved"] == 0
        print("PASS one solved across two KP cards, subject and user isolated")

        # 只变规则，题数、题名、题目标签和考点数量完全不变。
        extra = by_title["约瑟夫环"]["id"]
        db.insert("mastery", {"user_id": uid, "problem_id": extra, "attempts": 2, "ac_count": 1,
                              "best_score": 10, "solved_at": "2026-12-15", "is_starred": 1, "note": "旧笔记"})
        old_progress = db.query("SELECT * FROM mastery")
        original = db.query("SELECT * FROM problems ORDER BY id")
        with patch.dict(kp.TITLE_KP, clear=True):
            assert kp.sync_if_needed()
            old_map = mapping()
            assert len(old_map) == 1880 and sum(map(len, old_map.values())) == 2692
            assert kp.unmapped_ratio(uid=uid)["solved"] == 1
        # 模拟未重启的老库直接导出，须使用发布题号，并且不回写题库。
        write_split(index, Path(tmp))
        built = json.loads((Path(tmp) / "bank/kp.json").read_text(encoding="utf8"))
        for key in ("items", "map", "coverage"):
            assert built[key] == static[key]
        assert mapping() == old_map
        assert kp.sync_if_needed() and not kp.sync_if_needed()
        assert mapping() == live
        assert all(live[t] == keys for t, keys in old_map.items())
        assert kp.unmapped_ratio(uid=uid)["solved"] == 2
        assert original == db.query("SELECT * FROM problems ORDER BY id")
        assert old_progress == db.query("SELECT * FROM mastery")
        # 同名跨科或改名均不能自动挂靠。原标签能匹配时始终优先。
        idx = kp.build_index()
        assert kp.match_problem("python", "约瑟夫环", [], idx)[1] == set()
        assert kp.match_problem("ds", "约瑟夫环", ["栈"], idx)[1] == {"ds-stack"}
        db.execute("UPDATE problems SET title=? WHERE id=?", ("约瑟夫环（新题）", extra))
        assert kp.sync_if_needed() and kp.unmapped_ratio()["unmapped"] == 1
        db.execute("UPDATE problems SET title=? WHERE id=?", ("约瑟夫环", extra))
        assert kp.sync_if_needed() and mapping() == live
        print("PASS 106 restored topics, 2692 unchanged links, old-db export and title-only refresh")

        # 模拟旧题库，保留用户额外标签。重复同步不产生写入。
        old = []
        for title, tags in final.items():
            original = [t for t in tags if t not in TOPICS[title]]
            old.append((db.jdumps(original + ["个人分类"]), by_title[title]["id"]))
        db.executemany("UPDATE problems SET tags=? WHERE id=?", old)
        kp.sync_if_needed()
        assert not kp.sync_if_needed()
        for p in db.query("SELECT title,tags FROM problems WHERE source_section='期末速成复习'"):
            assert set(db.jloads(p["tags"])) == set(final[p["title"]]) | {"个人分类"}
        assert mapping() == live
        db.execute("UPDATE problems SET tags=? WHERE id=?", (db.jdumps(["字典"]), pid))
        assert kp.sync_if_needed()
        assert mapping()["负数整除是向下取整"] == {"py-dictset"}
        assert not kp.sync_if_needed()
        assert old_progress == db.query("SELECT * FROM mastery")
        print("PASS additive migration, idempotence, tag-only refresh and unchanged mastery")


if __name__ == "__main__":
    check()
