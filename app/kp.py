# -*- coding: utf-8 -*-
"""考点层：把题库的 1807 个自由标签收敛成每科 20 来个「报得出名字」的知识点。

为什么要有这一层
----------------
题库标签是写题时顺手打的，粒度全混在一起：「变量」和「第 12 讲」是同级标签，
「技巧特训」是批次，「实验 5」是课程章节。直接拿标签做筛选项，选项比题目还多。
所以单独建一层：kp（考点）← tag_kp（标签归属）← problem_kp（题目归属），
上层页面只认考点，标签退到二线当检索词。

★ 映射是**规则算出来的**，不是手写死的：改了 KP_DEFS 跑一次 rebuild 就全量重算，
  不需要逐题标注，也不会因为新加题目而漏挂（新题只要带老标签就自动归位）。
  匹配不上的标签进「未映射清单」，那是题库写题时该补标签的地方。

★ 一个标签只挂一个考点：按「具体度」选，完全相等优先，其次最长别名命中
  （`运算符重载` 赢过 `运算符`）。单字别名（`类`/`栈`/`图`）只认全等，
  否则 `类模板` 会被「类」抢走。
"""
from __future__ import annotations

import json
import re
from collections import defaultdict

from . import db

SUBJECTS = ["python", "cpp", "ds", "linux"]
SUBJECT_NAME = {"python": "Python", "cpp": "C/C++", "ds": "数据结构", "linux": "Linux"}

# ── 考点定义 ────────────────────────────────────────────────────────────
# 元组 = (kp_id, 考点名, 别名列表)。别名写成题库里真实出现过的标签字面。
KP_DEFS: dict[str, list[tuple[str, str, list[str]]]] = {
    "python": [
        ("py-types", "变量与数据类型", ["int", "float", "str", "bool", "类型", "类型转换", "大整数", "浮点", "整除", "补码", "无符号数", "常量", "变量"]),
        ("py-base", "进制与位运算", ["进制转换", "二进制", "八进制", "十六进制", "位运算", "异或", "码点算术", "ord", "chr", "bin", "hex", "补码"]),
        ("py-ops", "运算符与表达式", ["运算符", "运算符优先级", "比较运算符", "逻辑运算", "短路", "算术", "取余", "取模"]),
        ("py-str", "字符串与切片", ["字符串", "切片", "字符", "字符串过滤", "回文", "strip"]),
        ("py-strfmt", "格式化输出", ["格式化", "f-string", "format", "对齐", "填充", "补零"]),
        ("py-strmeth", "字符串方法", ["split", "join", "rfind", "find", "replace", "count", "upper", "lower"]),
        ("py-list", "列表与元组", ["列表", "list", "元组", "tuple", "嵌套列表", "负索引", "解包"]),
        ("py-dictset", "字典与集合", ["dict", "字典", "set", "集合", "聚合", "映射", "get", "默认值"]),
        ("py-loop", "循环与迭代", ["循环", "range", "break", "continue", "zip", "遍历", "enumerate", "迭代"]),
        ("py-func", "函数与作用域", ["函数", "参数", "默认参数", "*args", "**kwargs", "作用域", "闭包", "返回值"]),
        ("py-lambda", "lambda 与高阶函数", ["lambda", "map", "filter", "sorted", "key"]),
        ("py-rec", "递归", ["递归", "递归深度", "回溯", "记忆化"]),
        ("py-mod", "模块与标准库", ["模块", "import", "from", "math", "bisect", "random", "datetime", "标准库", "itertools", "reduce", "堆", "输入输出", "性能"]),
        ("py-exc", "异常处理", ["异常", "异常类型", "异常处理", "try", "except", "raise"]),
        ("py-file", "文件操作", ["文件", "文件模式", "文件读写", "open", "with", "编码", "逐行处理"]),
        ("py-oop", "面向对象", ["类", "对象", "继承", "多态", "封装", "实例", "属性", "方法", "构造", "初始化", "MRO", "__init__"]),
        ("py-sort", "排序与查找", ["排序", "二分", "查找", "冒泡", "选择排序", "插入排序"]),
        ("py-algo", "算法入门", ["动态规划", "贪心", "滑动窗口", "双指针", "前缀和", "模拟"]),
        ("py-trap", "边界与陷阱", ["边界", "陷阱", "★坑", "坑点", "易错"]),
    ],
    "cpp": [
        ("cpp-overload", "运算符重载", ["运算符重载", "友元", "重载", "重载解析"]),
        ("cpp-template", "模板", ["类模板", "函数模板", "模板", "实例化", "泛型"]),
        ("cpp-lambda", "lambda 与函数对象", ["lambda", "捕获", "函数对象", "仿函数"]),
        ("cpp-linked", "链表与树结构", ["链表", "单链表", "二叉树", "二叉搜索树", "树", "结点"]),
        ("cpp-stl", "STL 容器与算法", ["STL", "vector", "map", "set", "priority_queue", "queue", "stack", "迭代器", "迭代器失效", "lower_bound", "upper_bound", "accumulate", "比较器", "谓词", "pair", "栈"]),
        ("cpp-type", "数据类型与取值", ["long long", "类型转换", "无符号数", "溢出", "补码", "浮点", "整除", "取模", "类型兼容", "大整数", "数据类型", "变量"]),
        ("cpp-op", "运算符与优先级", ["运算符优先级", "sizeof 运算", "自增", "运算符", "优先级", "位运算", "异或"]),
        ("cpp-flow", "流程控制", ["if", "if-else", "switch", "循环", "嵌套循环", "break", "continue", "条件判断", "三目"]),
        ("cpp-array", "数组与二维数组", ["数组", "二维数组", "下标", "遍历", "前缀和"]),
        ("cpp-ptr", "指针与引用", ["指针", "引用", "指针运算", "函数指针", "C 串", "空指针", "野指针"]),
        ("cpp-str", "字符串处理", ["字符串", "字符", "getline", "回文", "字典序", "C 串", "string"]),
        ("cpp-func", "函数", ["函数", "值传递", "递归", "函数重载", "默认参数", "内联", "作用域"]),
        ("cpp-struct", "结构体与枚举", ["结构体", "枚举", "结构体数组"]),
        ("cpp-class", "类与对象基础", ["类", "封装", "构造函数", "析构", "初始化列表", "复制构造", "深复制", "移动构造", "常成员函数", "静态数据成员", "静态成员函数", "static 修饰", "构造顺序", "析构顺序", "同名遮蔽", "对象切片", "this"]),
        ("cpp-inherit", "继承与多态", ["继承", "虚函数", "虚析构", "虚基类", "动态绑定", "抽象类", "多态", "派生"]),
        ("cpp-io", "输入输出与格式化", ["格式化输出", "setw", "操纵符", "输入输出", "ofstream", "ifstream", "打开模式", "流状态", "文件"]),
        ("cpp-exc", "异常处理", ["catch", "栈展开", "异常安全", "异常", "throw", "try"]),
        ("cpp-sort", "排序算法", ["排序", "冒泡排序", "插入排序", "选择排序", "归并", "比较次数", "稳定性", "快速排序", "堆排序"]),
        ("cpp-search", "查找与二分", ["二分", "查找", "折半查找", "二分答案"]),
        ("cpp-two", "双指针与区间", ["双指针", "扫描线", "区间", "去重", "滑动窗口"]),
        ("cpp-dp", "动态规划", ["DP", "完全背包", "区间DP", "斐波那契", "递推", "Kadane", "背包", "动态规划"]),
        ("cpp-greedy", "贪心与模拟", ["贪心", "模拟", "股票"]),
        ("cpp-math", "数学与数论", ["数学", "gcd", "素数", "组合数", "阶乘", "杨辉三角", "数位分解", "闰年", "进制转换", "取模"]),
    ],
    "ds": [
        ("ds-list", "线性表", ["顺序表", "单链表", "链表", "双向链表", "循环链表", "数组", "头插法", "尾插法", "有序表"]),
        ("ds-stack", "栈", ["栈", "表达式求值", "括号匹配", "出栈序列", "入栈"]),
        ("ds-queue", "队列", ["队列", "循环队列", "优先队列"]),
        ("ds-string", "串与模式匹配", ["串", "KMP", "next 数组", "模式匹配", "nextval"]),
        ("ds-tree", "树与二叉树", ["二叉树", "完全二叉树", "遍历", "哈夫曼树", "树", "先序", "中序", "后序", "层序", "线索二叉树", "二叉搜索树", "平衡树", "WPL", "卡特兰数", "结点数", "叶子"]),
        ("ds-graph", "图与存储", ["图", "邻接矩阵", "邻接表", "完全图", "连通", "度"]),
        ("ds-graphalgo", "图算法", ["最短路", "Dijkstra", "Floyd", "拓扑排序", "并查集", "DFS", "BFS", "最小生成树", "Kruskal", "Prim"]),
        ("ds-search", "查找", ["折半查找", "upper_bound", "lower_bound", "二分", "查找", "哈希", "散列", "判定树", "ASL"]),
        ("ds-sort", "排序", ["快速排序", "排序", "稳定性", "堆排序", "归并", "插入排序", "选择排序", "冒泡", "堆"]),
        ("ds-complex", "复杂度分析", ["时间复杂度", "空间复杂度", "复杂度"]),
        ("ds-matrix", "矩阵与压缩存储", ["稀疏矩阵", "压缩存储", "矩阵", "三元组", "快速转置", "对称矩阵"]),
        ("ds-two", "双指针与递归", ["双指针", "递归", "滑动窗口", "分治"]),
        ("ds-greedy", "贪心与动态规划", ["贪心", "DP", "动态规划"]),
        ("ds-concept", "基本概念", ["基本概念", "逻辑结构", "存储结构", "线性结构", "抽象数据类型"]),
    ],
    "linux": [
        ("lx-browse", "目录与路径", ["ls", "cd", "pwd", "目录结构", "隐藏文件", "相对路径", "绝对路径"]),
        ("lx-link", "链接与 inode", ["ln", "链接", "符号链接", "硬链接", "inode"]),
        ("lx-file", "文件操作", ["cp", "mv", "rm", "touch", "mkdir", "rmdir", "stat"]),
        ("lx-view", "文件内容查看", ["cat", "head", "tail", "less", "more", "wc", "取行", "sort", "cut", "uniq", "排序", "统计"]),
        ("lx-search", "查找与文本处理", ["find", "grep", "awk", "sed", "通配符", "通配", "glob", "花括号展开", "正则"]),
        ("lx-pipe", "管道与重定向", ["重定向", "管道", "echo", "printf", "tee"]),
        ("lx-perm", "权限管理", ["chmod", "chown", "权限", "SUID", "o+w", "八进制", "大小写", "umask", "粘滞位"]),
        ("lx-user", "用户与组", ["useradd", "usermod", "passwd", "su", "sudo", "root", "group", "GID", "UID"]),
        ("lx-archive", "打包与压缩", ["tar", "gzip", "zip", "unzip", "压缩", "解压", "打包", "rsync"]),
        ("lx-build", "编译与构建", ["gcc", "make", "编译", "多文件", "pkg-config", "gdb"]),
        ("lx-pkg", "软件包管理", ["dnf", "rpm", "包管理", "venv", "yum"]),
        ("lx-proc", "进程与服务", ["ps", "kill", "systemctl", "服务", "端口", "reload", "信号", "守护进程"]),
        ("lx-net", "网络与防火墙", ["ssh", "ip", "firewalld", "scp", "ping", "网络"]),
        ("lx-disk", "磁盘与内存", ["磁盘", "内存", "df", "du", "mount", "分区", "迁移"]),
        ("lx-shell", "Shell 脚本", ["shell", "脚本", "变量", "环境变量", "PATH", "引号", "条件判断", "if", "for", "while", "case", "alias", "函数", "递归", "循环", "数组"]),
        ("lx-safe", "安全与 SELinux", ["SELinux", "安全", "防火墙"]),
        ("lx-debug", "日志与排错", ["日志", "找错", "排错", "课程纠错", "易混"]),
        ("lx-qt", "Qt 开发", ["qt", "Qt6", "qmake", "moc", "信号槽", "Qt Creator"]),
        ("lx-gtk", "GTK 开发", ["gtk", "GTK4", "GTK3"]),
        ("lx-dev", "开发环境", ["eclipse", "python", "内核编译", "内核", "vim", "git"]),
    ],
}

# 课程章节标签不是知识点，单独归到「未映射」并打标，避免被当成漏考点
CHAPTER_PAT = re.compile(r"^(实验\s*\d+|第\s*\d+\s*讲(·.+)?)$")

# 题型 / 批次标签同理：它们描述的是「这套题怎么来的」，不是「考什么」
SERIES = {
    "技巧特训", "编程精练", "C++基础", "PTA 原题", "PTA原题",
    "简答", "多选", "竞赛", "课程纠错", "编程题", "理论题",
}


def norm(t: str) -> str:
    return re.sub(r"\s+", "", (t or "")).lower()


def build_index():
    """科目 → (规范化别名 → [(kp_id, 别名长度)])。

    ★ 必须按科目隔开：`排序` 同时出现在 Python/C++/数据结构三科的定义里，
    共用一张索引时「堆排序」会被先声明的 C++ 抢走，数据结构那边直接归零。
    """
    idx: dict[str, dict[str, list[tuple[str, int]]]] = {}
    for subj in SUBJECTS:
        m: dict[str, list[tuple[str, int]]] = defaultdict(list)
        for kp_id, _name, aliases in KP_DEFS[subj]:
            for a in aliases:
                na = norm(a)
                if na:
                    m[na].append((kp_id, len(na)))
        idx[subj] = m
    return idx


def pick_kp(tag: str, subj: str, idx: dict[str, dict[str, list[tuple[str, int]]]]) -> str | None:
    nt = norm(tag)
    if not nt:
        return None
    m = idx.get(subj or "", {})
    exact = m.get(nt)
    if exact:
        return exact[0][0]
    # 子串：别名长度 >= 2 才有资格（单字别名只认全等），取最长
    best: tuple[str, int] | None = None
    for na, hits in m.items():
        if len(na) < 2 or na not in nt:
            continue
        for kp_id, alen in hits:
            if best is None or alen > best[1]:
                best = (kp_id, alen)
    return best[0] if best else None

# ── 落库 ──────────────────────────────────────────────────────────────


def rebuild(with_conn=None) -> dict:
    """全量重建 kp / tag_kp / problem_kp。题库或 KP_DEFS 变了就跑一次。

    ★ 三张表一起清、一起写，一个事务内完成：中途挂掉不会留下「考点表是新的、
      题目映射还是旧的」这种半截状态，页面不会出现 0 题的考点。
    """
    idx = build_index()
    kp_rows: list[tuple] = []
    for subj in SUBJECTS:
        for i, (kp_id, name, _aliases) in enumerate(KP_DEFS[subj], 1):
            kp_rows.append((kp_id, subj, name, i))

    def _fill(conn):
        rows = conn.execute("SELECT id, subject, tags FROM problems").fetchall()
        tag_rows: list[tuple] = []
        prob_rows: list[tuple] = []
        seen_tag: set[tuple[str, str]] = set()
        for r in rows:
            try:
                tags = json.loads(r["tags"] or "[]")
            except Exception:
                tags = []
            for t in tags:
                k = pick_kp(t, r["subject"], idx)
                if not k:
                    continue
                key = (r["subject"], t)
                if key not in seen_tag:
                    seen_tag.add(key)
                    tag_rows.append((r["subject"], t, k))
                prob_rows.append((int(r["id"]), k))

        conn.execute("DELETE FROM problem_kp")
        conn.execute("DELETE FROM tag_kp")
        conn.execute("DELETE FROM kp")
        conn.executemany("INSERT INTO kp (id, subject, name, sort) VALUES (?, ?, ?, ?)", kp_rows)
        conn.executemany("INSERT INTO tag_kp (subject, tag, kp_id) VALUES (?, ?, ?)", tag_rows)
        conn.executemany("INSERT OR IGNORE INTO problem_kp (problem_id, kp_id) VALUES (?, ?)", prob_rows)
        return {"kp": len(kp_rows), "tag_kp": len(tag_rows), "problem_kp": len(prob_rows)}

    if with_conn is not None:
        return _fill(with_conn)
    with db.bulk() as conn:
        return _fill(conn)


# 重建判据存在 settings 里：题数 + 规则指纹。
# ★ 只比「考点个数」不够 —— 加了 50 道题、或者改了一个别名，个数都没变，
#   但那 50 道新题会一条映射都没有，页面上看着像考点变少了。
_FP_KEY = "kp.fingerprint"
_PROB_KEY = "kp.problem_count"


def _fingerprint() -> str:
    import hashlib
    raw = json.dumps(KP_DEFS, ensure_ascii=False, sort_keys=True)
    return hashlib.md5(raw.encode("utf-8")).hexdigest()[:16]


def _saved_setting(conn, key: str) -> str:
    row = conn.execute("SELECT v FROM settings WHERE k = ?", (key,)).fetchone()
    return (row[0] or "") if row else ""


def sync_if_needed() -> str:
    """启动时调用：题库题数 / 考点定义一变，就全量重建映射。

    为什么要判「变了」而不是每次都重建：1524 题逐条解析标签 + 两千多条写入，
    在杀软实时扫描的机器上要好几秒，冷启动没必要每次都付这个代价。
    返回空串表示没动，否则返回一句给日志用的话。
    """
    with db.connect_ctx() as conn:
        n_prob = conn.execute("SELECT COUNT(*) FROM problems").fetchone()[0]
        n_kp = conn.execute("SELECT COUNT(*) FROM kp").fetchone()[0]
        saved_prob = _saved_setting(conn, _PROB_KEY)
        saved_fp = _saved_setting(conn, _FP_KEY)

    want_kp = sum(len(v) for v in KP_DEFS.values())
    fresh = (n_kp == want_kp and n_prob > 0
             and saved_prob == str(n_prob) and saved_fp == _fingerprint())
    if fresh:
        return ""

    stat = rebuild()
    db.execute("INSERT INTO settings(k, v) VALUES(?, ?) "
               "ON CONFLICT(k) DO UPDATE SET v = excluded.v", (_PROB_KEY, str(n_prob)))
    db.execute("INSERT INTO settings(k, v) VALUES(?, ?) "
               "ON CONFLICT(k) DO UPDATE SET v = excluded.v", (_FP_KEY, _fingerprint()))
    return f"重建考点映射：{stat['kp']} 个考点 / {stat['tag_kp']} 条标签 / {stat['problem_kp']} 条题目归位"


def list_kp(subject: str = "", uid: int = 0) -> list[dict]:
    """考点列表 + 题数 + 该用户已通过题数。uid=0（匿名）时 solved 恒为 0。"""
    where = "WHERE k.subject = ?" if subject else ""
    params: tuple = (subject,) if subject else ()
    rows = db.query(f"""
        SELECT k.id, k.subject, k.name, k.sort,
               COUNT(pk.problem_id) AS total
        FROM kp k
        LEFT JOIN problem_kp pk ON pk.kp_id = k.id
        {where}
        GROUP BY k.id
        ORDER BY k.subject, k.sort
    """, params)
    solved: dict[str, int] = {}
    wrong: dict[str, int] = {}
    if uid:
        for r in db.query("""
            SELECT pk.kp_id,
                   COUNT(DISTINCT CASE WHEN m.solved_at <> '' THEN pk.problem_id END) AS s,
                   COUNT(DISTINCT m.problem_id) AS w
            FROM problem_kp pk
            JOIN mastery m ON m.problem_id = pk.problem_id AND m.user_id = ?
            GROUP BY pk.kp_id
        """, (uid,)):
            solved[r["kp_id"]] = int(r["s"] or 0)
            wrong[r["kp_id"]] = int(r["w"] or 0)
    out = []
    for r in rows:
        total = int(r["total"] or 0)
        s = solved.get(r["id"], 0)
        out.append({
            "id": r["id"],
            "subject": r["subject"],
            "name": r["name"],
            "total": total,
            "solved": s,
            "wrong": wrong.get(r["id"], 0),
            "pct": round(s * 100.0 / total) if total else 0,
        })
    return out


_RANKS: dict | None = None


def _ranks() -> dict:
    """分节教学顺序（进程内缓存一次）。

    ★ 不缓存会很难看：76 个考点页各查两次库算一遍，本地要好几秒。
      题库在进程生命周期里是只读的（加题要重启服务），所以缓存不失效。
    """
    global _RANKS
    if _RANKS is None:
        from .section_order import ranks_from_db
        _RANKS = ranks_from_db()
    return _RANKS


def problems_of(kp_id: str) -> list[dict]:
    """某考点下的题目，顺序与题集页一致：分节教学路径 → 难度 → 录入序。

    ★ 不能按 id 排：题号是各科自己的序号（DS-09 / DS-17），id 升序会让题号
      看起来乱跳（09 排在 166 后面），用户以为漏了题。
    """
    from .section_order import rank_of

    rows = db.query("""
        SELECT p.id, p.title, p.subject, p.difficulty, p.tags, p.question_type,
               p.source_section
        FROM problem_kp pk
        JOIN problems p ON p.id = pk.problem_id
        WHERE pk.kp_id = ?
    """, (kp_id,))
    if not rows:
        return []
    ranks = _ranks()
    rows.sort(key=lambda r: (rank_of(ranks, r["subject"], r["source_section"]),
                             int(r["difficulty"] or 2), int(r["id"])))
    return rows


def unmapped_ratio(subject: str = "") -> dict:
    """未挂上考点的题：考点覆盖率是判断题库标签质量的指标。"""
    where = "AND p.subject = ?" if subject else ""
    params: tuple = (subject,) if subject else ()
    n_all = db.query_one(
        f"SELECT COUNT(*) AS c FROM problems p WHERE 1=1 {where}", params)["c"]
    n_no = db.query_one(f"""
        SELECT COUNT(*) AS c FROM problems p
        WHERE NOT EXISTS (SELECT 1 FROM problem_kp k WHERE k.problem_id = p.id) {where}
    """, params)["c"]
    return {"total": int(n_all), "unmapped": int(n_no)}
