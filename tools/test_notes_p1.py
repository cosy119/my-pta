"""检查知识卡的源码符号，以及发布索引和笔记页面是否一致。"""
from __future__ import annotations

import json
from pathlib import Path

from build_kp_index import DEFAULT_NOTES, build_from_pages, clean_line, extract_points


def read(path: Path):
    return json.loads(path.read_text(encoding="utf8"))


def main():
    samples = [
        ('**入口** `if __name__ == "__main__":`', '入口 if __name__ == "__main__":'),
        ('`vector<pair<int, int>>` 与 `#include <vector>`',
         'vector<pair<int, int>> 与 #include <vector>'),
        ('``x  == y && a < b && b > 2``', 'x  == y && a < b && b > 2'),
        ('`a ** b` / `**kwargs` / `[a](abc)`', 'a ** b / **kwargs / [a](abc)'),
        ('<span>要点</span> [`<div>`](url) ==高亮==', '要点 <div> 高亮'),
        ('a == b，c < d && e > f，vector<int>', 'a == b，c < d && e > f，vector<int>'),
    ]
    for raw, expected in samples:
        assert clean_line(raw) == expected, raw
    assert extract_points('```cpp\n1. 不应收录代码块内的示例\n```') == []
    print('PASS 内联代码、运算符、模板尖括号、格式标记、代码块')

    pages = [read(f) for f in sorted((DEFAULT_NOTES / 'p').glob('*.json'))]
    rebuilt = build_from_pages(pages)
    published = read(DEFAULT_NOTES / 'kp.json')
    assert rebuilt['directories'] == published['directories']
    cpp = read(DEFAULT_NOTES.parent / "bank" / "cpp.json")["items"]
    titles = {p["title"] for p in cpp if p["source_section"].startswith(
        ("C++ 编程 · 贪心", "C++ 编程 · 动态规划"))}
    assert published["algorithms"] == rebuilt["algorithms"]
    assert len(titles) >= 40 and set(published["algorithms"]) == titles
    for pg in pages:
        if pg.get("kind") == "algorithm":
            src = DEFAULT_NOTES.parents[1] / "notes-src" / (pg["slug"] + ".md")
            assert pg["md"] == src.read_text(encoding="utf-8")
    print(f'PASS {len(titles)} 道算法题逐题对应原文')
    items = {item['s']: item for item in published['items']}
    assert items == {item['s']: item for item in rebuilt['items']}
    for slug in ('py-09-04', 'py-09-12'):
        assert any('if __name__ == "__main__":' in line for line in items[slug]['p'][:3])
    assert any('vector<int> v(5)' in line for line in items['cpp-06-05']['p'])
    for slug, directory in published['directories'].items():
        titles = {pg['title'] for pg in pages if pg.get('lectureIndex') == slug}
        assert directory['p'] and set(directory['p']) <= titles, slug
    print(f'PASS {len(pages)} 篇笔记，{len(items)} 张卡片，{len(published["directories"])} 个真实目录')


if __name__ == '__main__':
    main()
