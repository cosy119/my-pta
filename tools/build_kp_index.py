"""从笔记单篇 JSON 生成「相关知识点」轻量索引（docs/notes/kp.json）。

为什么单独一份
--------------
search.json 有 3.6 MB，做对了题顺手展示知识点时不能每答一题就拉它
（GitHub Pages 国内 4.4 KB/s，3.6 MB 要等十几分钟）。
kp.json 只留每篇笔记最像「知识点」的几条编号/要点行 + 标题/面包屑，
目标 < 400 KB，判完题按需拉一次、前端缓存。

行内题目 → 知识点的匹配在前端做：拿题目标题 + tags + 来源章节当查询词，
按同一条线的 kp 条目打分，取前几条展示，并给每条挂 #/notes/<slug> 跳转。

既可由 export_notes.build() 末尾直接调用，也可单独跑：
    python tools/build_kp_index.py           # 默认读 docs/notes/p/*.json
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

DEFAULT_NOTES = Path(__file__).resolve().parent.parent / "docs" / "notes"

# 编号/项目符号/★ 开头的断言行，或 **加粗开头** 的要点句
POINT_RE = re.compile(r"^(?:\d+[.、)]|[①-⑩]|[•\-*]|★|⚠|▶|\*\*)")
SKIP_RE = re.compile(
    r"^(?:返回|←|→|下一讲|上一讲|本章习题|习题|目录|分节索引|全讲分节|共\s*\d+\s*节|"
    r"[-=*#]{3,}|:::|```|\||<a\s)", re.I)
MAX_LINES = 6
MAX_CHARS = 380
MIN_LEN, MAX_LEN = 8, 150

LINE_BY_PREFIX = {"linux": "linux", "py": "py", "ds": "ds", "cpp": "cpp"}
INLINE_CODE = re.compile(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)")
FORMAT_TAG = re.compile(r"</?(?:a|br|em|strong|mark|span|kbd|code|sub|sup|u)(?:\s+[^<>]*)?/?>", re.I)


def clean_line(raw: str) -> str:
    # 先收起行内代码，避免把模板参数、比较和乘方当成标记。保留代码内的空格。
    snippets = []

    def protect(match):
        snippets.append(match.group(2))
        return f"\0{len(snippets)-1}\0"

    s = INLINE_CODE.sub(protect, raw.strip().replace("\0", ""))
    s = re.sub(r"^#{1,6}\s*", "", s)
    s = re.sub(r"^(?:>\s*)+", "", s)
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)
    s = FORMAT_TAG.sub("", s)
    s = re.sub(r"\*\*(?=\S)(.+?)(?<!\s)\*\*", r"\1", s)
    s = re.sub(r"(^|[：，。])\*\*(?=\S)", r"\1", s)  # 跨行加粗的起始标记
    s = re.sub(r"(?<![\w=])==(?=\S)([^=]+?)(?<!\s)==(?![\w=])", r"\1", s)
    s = re.sub(r"\s+", " ", s).strip()
    return re.sub(r"\0(\d+)\0", lambda m: snippets[int(m.group(1))], s)


def extract_points(md: str) -> list[str]:
    """从预处理后的 markdown 里挑出简洁的知识点句子。"""
    out: list[str] = []
    total = 0
    in_code = False
    for raw in md.splitlines():
        st = raw.strip()
        if st.startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        s = clean_line(st)
        if not (MIN_LEN <= len(s) <= MAX_LEN):
            continue
        if SKIP_RE.search(s) or not POINT_RE.match(st):
            continue
        if re.match(r"^-\s*\d{2}\s", s):   # 分节索引页里的目录项
            continue
        # 「1. 下载安装……」这类操作流水不算概念知识点
        if re.match(r"^\d+[.、)]\s*(?:打开|点击|下载|安装|运行|执行|输入|双击)", st):
            continue
        if s in out:
            continue
        out.append(s)
        total += len(s)
        if len(out) >= MAX_LINES or total >= MAX_CHARS:
            break
    return out


# 题目专用补充页独立于个人笔记库。只参与专题的精确匹配，避免改变原有检索排序。
SUPPLEMENTS = {"cpp-greedy": ("贪心", "贪心"), "cpp-dp": ("DP", "动态规划")}


def write_supplements(pages_dir: Path) -> None:
    src = Path(__file__).resolve().parents[1] / "notes-src"
    for slug, (_, topic) in SUPPLEMENTS.items():
        md = (src / f"{slug}.md").read_text(encoding="utf-8")
        page = dict(slug=slug, title=f"C++ 编程 · {topic}", line="cpp",
                    kind="algorithm", crumb=["C++", topic], md=md)
        (pages_dir / f"{slug}.json").write_text(
            json.dumps(page, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def algorithm_cards(pg: dict) -> dict:
    slug = pg["slug"]
    prefix, _ = SUPPLEMENTS[slug]
    cards = {}
    for section in re.split(r"^## ", pg["md"], flags=re.M)[1:]:
        title, _, body = section.partition("\n")
        key = f"【{prefix}】{title}"
        points = [clean_line(line[2:]) for line in body.splitlines() if line.startswith("- ")]
        if not title or key in cards or len(points) != 3:
            raise ValueError(f"专题标题重复或要点不完整 {key}")
        cards[key] = dict(s=slug + "#" + title, t=title, l="cpp", p=points)
    return cards


def build_from_pages(pages: list[dict]) -> dict:
    items = []
    algorithms = {}
    # 部分 C++ 编程专题没有对应讲义，单独保留真实讲次目录作回退。
    # 不把目录混入内容卡片，避免干扰其他题目的检索排名。
    directories = {}
    for pg in pages:
        slug = pg.get("slug")
        if pg.get("line") == "cpp" and slug and pg.get("lectureIndex") == slug:
            title = f"C++ 第 {pg['lecture']} 讲 · {pg['lectureTitle']}（分节索引）"
            directories[slug] = dict(s=slug, t=title, l="cpp", p=[])
    for pg in pages:
        slug = pg.get("slug", "")
        if slug in SUPPLEMENTS:
            algorithms.update(algorithm_cards(pg))
            continue
        title = pg.get("title", "")
        directory = directories.get(pg.get("lectureIndex"))
        if directory and slug != directory["s"] and re.match(r"^\d+", title):
            directory["p"].append(title)
        if any(k in title for k in ("分节索引", "习题", "下一讲预告")):
            continue
        line = pg.get("line") or LINE_BY_PREFIX.get(slug.split("-", 1)[0], "")
        pts = extract_points(pg.get("md", ""))
        if not pts:
            continue
        items.append({
            "s": slug,
            "t": pg.get("title", ""),
            "b": " / ".join(pg.get("crumb") or []),
            "l": line,
            "p": pts,
        })
    return {"v": 1, "items": items, "directories": directories, "algorithms": algorithms}


def main() -> int:
    ap = argparse.ArgumentParser(description="生成知识点轻量索引")
    ap.add_argument("--pages", default=str(DEFAULT_NOTES / "p"))
    ap.add_argument("--out", default=str(DEFAULT_NOTES / "kp.json"))
    args = ap.parse_args()
    src = Path(args.pages)
    if not src.is_dir():
        print("找不到", src)
        return 1
    if src.resolve() == (DEFAULT_NOTES / "p").resolve():
        write_supplements(src)
    pages = [json.loads(f.read_text(encoding="utf-8"))
             for f in sorted(src.glob("*.json"))]
    kp = build_from_pages(pages)
    out = Path(args.out)
    out.write_text(json.dumps(kp, ensure_ascii=False, separators=(",", ":")),
                   encoding="utf-8")
    size = out.stat().st_size
    print("kp.json：%d 篇 / %.1f KB → %s" % (len(kp["items"]), size / 1024, out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
