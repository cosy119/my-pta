# -*- coding: utf-8 -*-
"""考点层：把题库的 1807 个自由标签收敛成每科 20 来个「报得出名字」的知识点。

为什么要有这一层
----------------
题库标签是写题时顺手打的，粒度全混在一起：「变量」和「第 12 讲」是同级标签，
「技巧特训」是批次，「实验 5」是课程章节。直接拿标签做筛选项，选项比题目还多。
所以单独建一层：kp（考点）← tag_kp（标签归属）← problem_kp（题目归属），
上层页面只认考点，标签退到二线当检索词。

★ 先按 KP_DEFS 匹配标签。若整道题的标签均未命中，再按科目和完整题名查 TITLE_KP。
  标签本身仍可出现在「未映射清单」中，题目覆盖率单独按归属统计。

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
        ("py-ops", "运算符与表达式", ["运算符", "运算符优先级", "比较运算符", "逻辑运算", "短路", "算术", "取余", "取模", "分支条件"]),
        ("py-str", "字符串与切片", ["字符串", "切片", "字符", "字符串过滤", "回文", "strip"]),
        ("py-strfmt", "格式化输出", ["格式化", "f-string", "format", "对齐", "填充", "补零"]),
        ("py-strmeth", "字符串方法", ["split", "字符串内置方法", "join", "rfind", "find", "replace", "count", "upper", "lower"]),
        ("py-list", "列表与元组", ["列表", "list", "元组", "tuple", "嵌套列表", "负索引", "解包"]),
        ("py-dictset", "字典与集合", ["dict", "字典", "set", "集合", "聚合", "映射", "get", "默认值"]),
        ("py-loop", "循环与迭代", ["循环", "range", "break", "continue", "zip", "遍历", "enumerate", "迭代"]),
        ("py-func", "函数与作用域", ["函数", "参数", "默认参数", "*args", "**kwargs", "作用域", "闭包", "返回值"]),
        ("py-lambda", "lambda 与高阶函数", ["lambda", "map", "filter", "sorted", "key"]),
        ("py-rec", "递归", ["递归", "递归深度", "回溯", "记忆化"]),
        ("py-mod", "模块与标准库", ["模块", "import", "from", "math", "bisect", "random", "datetime", "标准库", "itertools", "reduce", "堆", "输入输出", "性能", "Python运行环境"]),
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

# 仅补充题干已核对的题目。不依赖数据库题号，也不扩大「统计」「编译」等标签的含义。
# 例如 map 计数题讲的是红黑树，快速幂对应分治，存储层职责题问的是文件读写。
TITLE_KP = {
    "python": {
        "Python 属于哪一类语言": "py-mod",
        "运行脚本文件的命令": "py-mod",
        "查看 Python 版本的命令": "py-mod",
        "IDLE 是 Python 自带的": "py-mod",
        "包的标志文件": "py-mod",
        "json 保留中文的参数": "py-mod",
        "json 往返一致性": "py-mod",
        "Python 3 里 print 必须带括号": "py-func",
        "@deco 的等价写法": "py-func",
        "input() 的返回值总是字符串": "py-types",
        "空列表的布尔值": "py-types",
        "sort 返回 None 而不是新列表": "py-sort",
        "浅拷贝与深拷贝的区别": "py-list",
        "Windows 下 \\n 的落盘与读回": "py-file",
        "存储层的职责": "py-file",
        "try 里 return，finally 仍执行": "py-exc",
        "求平均分的表达式": "py-ops",
        "素数筛法": "py-algo",
        "括号匹配的栈实现": "py-algo",
        "子集异或的最大值": "py-base",
    },
    "cpp": {
        "汇编语言属于高级语言吗": "cpp-type",
        "1 TB 等于多少字节": "cpp-type",
        "程序设计语言四个发展阶段的先后": "cpp-type",
        "2 TB 硬盘的字节数": "cpp-type",
        "C++11/14 对初学者的四个改进": "cpp-type",
        "整数除法与取余的符号": "cpp-type",
        "编译方式与解释方式的区别": "cpp-flow",
        "源程序到可执行文件的三个环节": "cpp-flow",
        "条件编译开关的作用": "cpp-flow",
        "【运算】绝对值与符号（禁用 abs）": "cpp-flow",
        "UTF-8 下一个汉字占用的字节数": "cpp-str",
        "OOA 与 OOD 在开发过程中的位置": "cpp-class",
        "静态局部对象在何时才构造": "cpp-class",
        "全局对象的构造与析构相对 main 的位置": "cpp-class",
        "C++ 表达式陷阱的多项辨析": "cpp-op",
        "逻辑与短路求值的副作用次数": "cpp-op",
        "默认形参在声明与定义处重复指定": "cpp-func",
        "联合体的字节序读取": "cpp-struct",
        "【共用体】用 union 存整数或小数并求和": "cpp-struct",
        "【共用体】union 成员写入互相覆盖": "cpp-struct",
        "new[] 与 delete[] 的计数配对": "cpp-ptr",
        "STL 常用算法的时间复杂度": "cpp-stl",
        "Windows 文本模式与二进制模式的字节数": "cpp-io",
        "同一个 int 用文本与二进制写盘的字节数": "cpp-io",
        "定长记录结构体的大小与文件体积": "cpp-io",
        "seekp 定位后覆写与 tellp 的文件尾位置": "cpp-io",
        "noexcept 违约后会不会去找 catch": "cpp-exc",
        "noexcept 的使用原则": "cpp-exc",
    },
    "ds": {
        "单词逆置": "ds-string",
        "按单词反转整行（getline + reverse 区间）": "ds-string",
        "string 查找与删除": "ds-string",
        "stringstream 拆词": "ds-string",
        "按分隔符逐段反转（i <= n 的收尾）": "ds-string",
        "高精度加法": "ds-string",
        "每 k 个字符分组反转（min 收尾防越界）": "ds-string",
        "约瑟夫环": "ds-list",
        "vector 动态收集": "ds-list",
        "前缀和与累计乘积": "ds-list",
        "差分：区间加与单点查": "ds-list",
        "bitset 做按位统计": "ds-list",
        "顺序存储与链式存储的优缺点": "ds-concept",
        "无向图的边数与度数关系": "ds-graph",
        "图的常用存储结构": "ds-graph",
        "sort 自定义比较成绩单": "ds-sort",
        "pair 排序坐标": "ds-sort",
        "成绩表稳定排序": "ds-sort",
        "前 k 大的数": "ds-sort",
        "下一个排列推 k 次": "ds-sort",
        "map 计数与有序输出": "ds-tree",
        "快速幂（C++）": "ds-two",
        "只反转字母（非字母原位不动）": "ds-two",
    },
    "linux": {
        "man 手册的章节号": "lx-dev",
        "X Window 是什么角色": "lx-dev",
        "LibreOffice 的三个主力组件": "lx-dev",
        "实验 6-1b 这个脚本输入 5 打印什么": "lx-shell",
        "实验 6-7 菜单脚本里读用户选择的那一行": "lx-shell",
        "实验 7-4 命令行参数三个数的和": "lx-shell",
        "查命令的类型（别名 / 内建 / 外部）": "lx-shell",
        "前一条命令成功才执行后一条": "lx-shell",
        "查一条命令在历史里执行过几次": "lx-shell",
        "Linux 的文件系统是几棵树": "lx-browse",
        "自建的应用菜单项放哪里": "lx-browse",
        "装完显卡驱动能不能立刻重启": "lx-pkg",
        "改主机名的正确方式": "lx-net",
        "用 curl 只看 HTTP 响应头": "lx-net",
        "下载一个文件并保存成指定名字": "lx-net",
        "看主机名（临时改名，不重启）": "lx-net",
        "查本机的 DNS 配置与解析结果": "lx-net",
        "pam_tally2 在新系统上还能用吗": "lx-safe",
        "判断一个文件到底是什么类型": "lx-file",
        "看自己属于哪些组": "lx-user",
        "删除用户，连家目录一起删掉": "lx-user",
        "看当前谁登录着、在干什么": "lx-user",
        "查某个用户最近登录过没有": "lx-debug",
        "把制表符换成 4 个空格": "lx-search",
        "只保留文件里的数字": "lx-search",
        "把多行合并成一行（用逗号分隔）": "lx-search",
        "看系统整体负载与运行时长": "lx-proc",
        "看当前 shell 里有哪些后台作业": "lx-proc",
        "把挂起的作业放到后台继续跑": "lx-proc",
        "让命令在退出终端后继续跑": "lx-proc",
        "以低优先级跑一个大编译（不抢占前台）": "lx-proc",
        "改一个正在运行的进程的优先级": "lx-proc",
        "把新硬盘分区并格式化成 ext4": "lx-disk",
        "查看文件上的 ACL 规则": "lx-perm",
        "给单个用户单独授权（不改变文件属主）": "lx-perm",
    },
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


def match_problem(subject: str, title: str, tags: list[str], idx) -> tuple[dict[str, str], set[str]]:
    """返回标签对应关系和题目归属，供写库及覆盖率报告共用。"""
    links = {t: k for t in tags if (k := pick_kp(t, subject, idx))}
    topics = set(links.values())
    if not topics:
        extra = TITLE_KP.get(subject, {}).get(title)
        if extra:
            topics.add(extra)
    return links, topics


def topic_rows() -> list[tuple[str, str, str, int]]:
    """数据库和静态导出使用相同的考点定义和科目内顺序。"""
    return [(kp_id, subj, name, pos)
            for subj in SUBJECTS
            for pos, (kp_id, name, _) in enumerate(KP_DEFS[subj], 1)]


def final_tags_by_title() -> dict[str, list[str]]:
    from .problems_bank_py_final import PY_FINAL_PROBLEMS
    return {p["title"]: p["tags"] for p in PY_FINAL_PROBLEMS}


# ── 落库 ──────────────────────────────────────────────────────────────


def rebuild(with_conn=None) -> dict:
    """全量重建 kp / tag_kp / problem_kp。题库或 KP_DEFS 变了就跑一次。

    ★ 三张表一起清、一起写，一个事务内完成：中途挂掉不会留下「考点表是新的、
      题目映射还是旧的」这种半截状态，页面不会出现 0 题的考点。
    """
    idx = build_index()
    kp_rows = topic_rows()

    def _fill(conn):
        rows = conn.execute("SELECT id, subject, title, tags FROM problems").fetchall()
        tag_rows: list[tuple] = []
        prob_rows: set[tuple] = set()
        seen_tag: set[tuple[str, str]] = set()
        for r in rows:
            try:
                tags = json.loads(r["tags"] or "[]")
            except Exception:
                tags = []
            links, topics = match_problem(r["subject"], r["title"], tags, idx)
            for t, k in links.items():
                key = (r["subject"], t)
                if key not in seen_tag:
                    seen_tag.add(key)
                    tag_rows.append((r["subject"], t, k))
            prob_rows.update((int(r["id"]), k) for k in topics)

        conn.execute("DELETE FROM problem_kp")
        conn.execute("DELETE FROM tag_kp")
        conn.execute("DELETE FROM kp")
        conn.executemany("INSERT INTO kp (id, subject, name, sort) VALUES (?, ?, ?, ?)", kp_rows)
        conn.executemany("INSERT INTO tag_kp (subject, tag, kp_id) VALUES (?, ?, ?)", tag_rows)
        conn.executemany("INSERT INTO problem_kp (problem_id, kp_id) VALUES (?, ?)", sorted(prob_rows))
        return {"kp": len(kp_rows), "tag_kp": len(tag_rows), "problem_kp": len(prob_rows)}

    if with_conn is not None:
        return _fill(with_conn)
    with db.bulk() as conn:
        return _fill(conn)


# settings 中保存题数，以及规则、题号、科目、题名和标签的联合指纹。
# ★ 只比「考点个数」不够 —— 加了 50 道题、或者改了一个别名，个数都没变，
#   但那 50 道新题会一条映射都没有，页面上看着像考点变少了。
_FP_KEY = "kp.fingerprint"
_PROB_KEY = "kp.problem_count"


def _fingerprint(conn) -> str:
    import hashlib
    digest = hashlib.sha256()
    digest.update(json.dumps([KP_DEFS, TITLE_KP], ensure_ascii=False, sort_keys=True).encode("utf-8"))
    for row in conn.execute("SELECT id, subject, title, tags FROM problems ORDER BY id"):
        digest.update(json.dumps(tuple(row), ensure_ascii=False).encode("utf-8"))
    return digest.hexdigest()


def _sync_final_tags(conn) -> None:
    """仅为期末原题增补标签，保留本机已有标签和全部用户数据。"""
    by_title = final_tags_by_title()
    updates = []
    for row in conn.execute("""
        SELECT id, title, tags FROM problems
        WHERE subject='python' AND source_section='期末速成复习'
    """):
        tags = by_title.get(row["title"])
        if not tags:
            continue
        old = db.jloads(row["tags"], [])
        if not isinstance(old, list):
            continue
        extra = [t for t in tags if t not in old]
        if extra:
            updates.append((db.jdumps(old + extra), row["id"]))
    if updates:
        conn.executemany("UPDATE problems SET tags=? WHERE id=?", updates)


def _saved_setting(conn, key: str) -> str:
    row = conn.execute("SELECT v FROM settings WHERE k = ?", (key,)).fetchone()
    return (row[0] or "") if row else ""


def sync_if_needed() -> str:
    """补旧标签、检查规则和标签变化、重建映射与记录指纹在同一事务中完成。"""
    with db.bulk() as conn:
        _sync_final_tags(conn)
        n_prob = conn.execute("SELECT COUNT(*) FROM problems").fetchone()[0]
        n_kp = conn.execute("SELECT COUNT(*) FROM kp").fetchone()[0]
        fingerprint = _fingerprint(conn)
        if (n_kp == sum(len(v) for v in KP_DEFS.values()) and n_prob > 0
                and _saved_setting(conn, _PROB_KEY) == str(n_prob)
                and _saved_setting(conn, _FP_KEY) == fingerprint):
            return ""
        stat = rebuild(with_conn=conn)
        conn.executemany(
            "INSERT INTO settings(k, v) VALUES(?, ?) "
            "ON CONFLICT(k) DO UPDATE SET v = excluded.v",
            [(_PROB_KEY, str(n_prob)), (_FP_KEY, fingerprint)])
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


def unmapped_ratio(subject: str = "", uid: int = 0) -> dict:
    """未挂上考点的题：考点覆盖率是判断题库标签质量的指标。"""
    where = "AND p.subject = ?" if subject else ""
    params: tuple = (subject,) if subject else ()
    n_all = db.query_one(
        f"SELECT COUNT(*) AS c FROM problems p WHERE 1=1 {where}", params)["c"]
    n_no = db.query_one(f"""
        SELECT COUNT(*) AS c FROM problems p
        WHERE NOT EXISTS (SELECT 1 FROM problem_kp k WHERE k.problem_id = p.id) {where}
    """, params)["c"]
    # mastery 每名用户每道题至多一条，EXISTS 不会因同一题属于多个考点而重复统计。
    solved = 0
    if uid:
        solved = db.query_one(f"""
            SELECT COUNT(*) AS c FROM mastery m
            JOIN problems p ON p.id = m.problem_id
            WHERE m.user_id = ? AND m.solved_at <> ''
              AND EXISTS (SELECT 1 FROM problem_kp pk WHERE pk.problem_id = m.problem_id)
              {where}
        """, (uid, *params))["c"]
    return {"total": int(n_all), "unmapped": int(n_no), "solved": int(solved)}
