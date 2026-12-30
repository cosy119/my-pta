# -*- coding: utf-8 -*-
"""「期末速成复习」题库生成器 —— PTA 六个 Python 实验全量收编。

数据来源：
  - data/pta_raw/set1.json ~ set6.json   客观题（判断/单选/多选/填空）+ 答案
  - data/pta_coding_raw.json             编程类 92 题（编程 / 程序填空 / 函数题）
  - tools/pyfinal_s1.py ~ s6.py          92 道编程题的 alt 实现与补充测试
  - data/_pta_images.py                  10 道含配图题的文字化说明（原图未能抓取）

产出：
  app/problems_bank_py_final.py          PY_FINAL_PROBLEMS（462 题）
  source_section 统一为「期末速成复习」

约定：
  - 标题：客观题按「实验X·题型NN：题干首句」编号（PTA 原标题里混着题干甚至答案，
    不能直接当标题用）；编程题沿用 PTA 标题（全局唯一，已核对不与旧库撞名）
  - 客观题答案来自 PTA last-submissions（用户本人已提交的答案）
  - 编程题参考解 = PTA 上已 AC 的提交；alt = 另写的第二套实现；
    官方样例的期望输出用 PTA 样例原文，补充测试点由 ref/alt 双撞一致后回填
  - 所有题带 tags「期末速成复习」「PTA」「实验X」，verify_bank --only 可按标签筛选

重生成：
  D:/Pythontools/Python/python.exe tools/gen_py_final.py
"""
from __future__ import annotations

import importlib
import json
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from tools.pyfinal_topics import TOPICS                      # noqa: E402
from app import bank_kit                                      # noqa: E402
from app.judge.compare import compare                         # noqa: E402
from app.judge.runner_text import normalize_answer             # noqa: E402

OUT_PATH = ROOT / "app" / "problems_bank_py_final.py"
SECTION = "期末速成复习"
PYTHON = sys.executable

CN = {1: "一", 2: "二", 3: "三", 4: "四", 5: "五", 6: "六", 7: "七", 8: "八"}
SET_SHORT = {
    1: "Python基础",
    2: "程序流程控制",
    3: "字符串",
    4: "Python序列结构",
    5: "函数、模块和包",
    6: "面向对象编程",
    7: "文件",
    8: "异常",
}
# 实验七「文件」整章都是文件操作类题目（PTA 里还有 MULTIPLE_FILE / SUBJECTIVE 上传题，
# 本地判题没法判），按用户要求「文件操作题除外」跳过；实验八「异常」照常收编。
SETS = [1, 2, 3, 4, 5, 6, 8]
TYPE_LABEL = {
    "TRUE_OR_FALSE": ("判断", "true_false"),
    "MULTIPLE_CHOICE": ("单选", "single_choice"),
    "MULTIPLE_CHOICE_MORE_THAN_ONE_ANSWER": ("多选", "multiple_choice"),
    "FILL_IN_THE_BLANK": ("填空", "fill_blank"),
}

# 原题配图（未能抓取）的文字化还原 —— 内容来自题干与参考答案
IMAGE_NOTES = {
    "sdut-求平方与倒数序列的近似和":
        "原题配图给出计算公式：S = Σ(i=m..n) (i² + 1/i)。输出 S 向下取整的结果"
        "（不超过 S 的最大整数）。",
    "sdut-sel-10 直角坐标系象限判断":
        "原题配图为平面直角坐标系的象限划分：第一象限 x>0,y>0；第二象限 x<0,y>0；"
        "第三象限 x<0,y<0；第四象限 x>0,y<0。",
    "sdut-sel-2 汽车超速罚款（选择结构）":
        "原题配图为超速罚款表：未超速（speed ≤ limit）不罚款；超速 1~20 km/h 罚 100；"
        "超速 21~30 km/h 罚 270；超速 31 km/h 及以上罚 500。",
    "sdut-运输计费问题":
        "原题配图为里程折扣表：S<250 无折扣；250≤S<500 折扣 2%；500≤S<1000 折扣 5%；"
        "1000≤S<2000 折扣 8%；2000≤S<3000 折扣 10%；S≥3000 折扣 15%。"
        "运费 = 载重 × 里程 × 1（元/吨·公里）× 折扣，结果四舍五入到整数元。",
    "sdut-求π的近似值":
        "原题配图给出公式：π ≈ √(6 × Σ(1/i²))，i 从 1 开始逐项累加；"
        "当求和项 1/i² 小于输入的误差时停止累加。",
    "sdut-求误差小于输入值的e的近似值":
        "原题配图给出停止条件：加入项 1/n! 后，若该项小于输入的误差 error 则停止；"
        "e 从 1 开始依次加入 1/1!、1/2!、……，输出保留 6 位小数。",
    "sdut-九九乘法表":
        "原题配图为九九乘法表样式：第 i 行依次输出 j=1..i 的式子，每个式子按 "
        "`%d*%d=%-2d` 格式化（积不足 2 位右侧补空格），同一行相邻两式之间再加一个空格；"
        "每组数据输出完后额外输出一个空行。",
    "sdut-array2-5 打印“杨辉三角“ 品中国数学史 增民族自豪感（2）":
        "原题配图为杨辉三角示意图及行首空格提示：第 i 行（从 0 计）前有 2×(n-1-i) 个空格，"
        "每个数字占 4 个字符、左对齐（不足 4 位右侧补空格）。",
    "sdut-oop-5 计算长方体和四棱锥的表面积和体积（类的继承）":
        "原题配图为长方体与四棱锥示意图。四棱锥：底面积 S=l×h，高 z；"
        "底边 l 对应的两个侧面三角形斜高为 √(z²+(h/2)²)，底边 h 对应的两个斜高为 "
        "√(z²+(l/2)²)；表面积 = l×h + l×√(z²+(h/2)²) + h×√(z²+(l/2)²)，"
        "体积 = l×h×z/3。长方体：表面积 = 2(lh+lz+hz)，体积 = l×h×z。",
    "sdut-oop-7 答答租车系统（类的继承与多态 面向对象综合练习）":
        "原题配图为租车价目表（编号：车型，座位/载重，日租金）："
        "1 客车A 5座 800；2 客车B 5座 400；3 客车C 5座 800；4 客车D 51座 1300；"
        "5 客车E 55座 1500；6 皮卡F 5座 0.45吨 500；7 皮卡G 5座 2.0吨 450；"
        "8 货车H 3.0吨 200；9 货车I 25.0吨 1500；10 货车J 35.0吨 2000。",
}

# 题面与官方样例自相矛盾 / 需要额外说明的题（只追加说明，不改原题面）
EXTRA_NOTES = {
    "sdut-使用函数统计数字字符在某数字中出现的个数":
        "PTA 题面「输出样例」写成 `Number of digit 2 in -21252: 3`（冒号后多了一个空格），"
        "但裁判程序 `print(\"Number of digit {} in {}:{}\".format(...))` 实际输出是 "
        "`Number of digit 2 in -21252:3`（冒号后无空格）。本平台以裁判程序的实际输出为准，"
        "请按 `...:-21252:3` 的格式输出。",
}


# 原提交答案有误 / 需要订正的题：
#   key = (实验序号, PTA 题型, 题干关键字)  value = (订正后的答案, 订正依据)
# 只收「用 Python 实测 / 语义明确」能定论的，改的时候在解析里留痕。
ANSWER_OVERRIDES = {
    (3, "TRUE_OR_FALSE", "这是字符串输出格式"):
        ("TRUE",
         "原提交选「错」；实测 `\"{:5d}\"`.format(123) 输出 2 个空格 + 123，"
         "题面 □□ 正好 2 个空格，题干表述成立，应判「对」。"),
    (4, "MULTIPLE_CHOICE_MORE_THAN_ONE_ANSWER", "x=[1,2,3]"):
        (["A", "B", "C"],
         "原提交只选 AB；实测 `x=x.__add__(y)` 同样返回新列表 [1,2,3,4,5,6]，"
         "C 也成立（D 的 append 返回 None 才不成立），应选 ABC。"),
}

IMG_RE = re.compile(r"!\[[^\]]*\]\([^)]*\)")


def _norm_text(s: str) -> str:
    return (s or "").replace("\r\n", "\n").replace("\r", "\n")


def _norm_output(s: str) -> str:
    s = _norm_text(s)
    if s and not s.endswith("\n"):
        s += "\n"
    return s


def _norm_input(s: str) -> str:
    s = _norm_text(s)
    if s and not s.endswith("\n"):
        s += "\n"
    return s


def _clean_ws(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").replace("`", "")).strip()


def _short_stem(content: str, fallback: str = "程序阅读") -> str:
    """从正文里抽一句短题眼（避开代码块）。"""
    text = _norm_text(content)
    lines = text.split("\n")
    in_code = False
    for ln in lines:
        t = ln.strip()
        if t.startswith("```"):
            in_code = not in_code
            continue
        if in_code or not t:
            continue
        t = re.sub(r"^#{1,4}\s*", "", t)
        t = re.sub(r"^[*>\-\s]+", "", t)
        t = _clean_ws(t)
        if len(t) >= 4:
            return t[:26] + ("…" if len(t) > 26 else "")
    return fallback


# --------------------------------------------------------------------------- #
# 客观题
# --------------------------------------------------------------------------- #

def _answer_map(ptype: str, v: dict) -> dict:
    amap: dict[str, object] = {}
    for _k, sub in (v.get("lastSubmissions") or {}).items():
        det = (sub.get("submission") or {}).get("submissionDetails") or []
        for x in det:
            pid = x.get("problemSetProblemId")
            if ptype == "TRUE_OR_FALSE":
                amap[pid] = x.get("trueOrFalseSubmissionDetail", {}).get("answer")
            elif ptype == "MULTIPLE_CHOICE":
                amap[pid] = x.get("multipleChoiceSubmissionDetail", {}).get("answer")
            elif ptype == "MULTIPLE_CHOICE_MORE_THAN_ONE_ANSWER":
                amap[pid] = x.get("multipleChoiceMoreThanOneAnswerSubmissionDetail", {}).get("answers")
            elif ptype == "FILL_IN_THE_BLANK":
                amap[pid] = x.get("fillInTheBlankSubmissionDetail", {}).get("answers")
    return amap


def _fill_answers(raw_answers: list[str]) -> list[str]:
    """填空题可接受答案（多空用空格连接，另给逗号写法）。"""
    ans = [str(x).strip() for x in raw_answers]
    if len(ans) == 1:
        a = ans[0]
        out = [a]
        if a in ("True", "False"):
            out += [a.lower(), a.upper()]
            # ★ TextRunner.normalize_answer 会把单独的 True/False 收成「对/错」，
            #   期望值里必须同时保留这两个词，否则学生写 False 会被归一成「错」判不过
            out.append("对" if a == "True" else "错")
        na = normalize_answer(a)
        if na not in out:
            out.append(na)
        return out
    out = [" ".join(ans), ",".join(ans), "，".join(ans), "".join(ans)]
    # 去重保序；并补上 TextRunner 归一化后的形态（如单字母 o → O、True → 对）
    seen, uniq = set(), []
    for x in list(out):
        for y in (x, normalize_answer(x)):
            if y not in seen:
                seen.add(y)
                uniq.append(y)
    return uniq


def build_objective() -> list[dict]:
    probs: list[dict] = []
    seen_sig: dict[tuple, dict] = {}
    for set_no in SETS:
        raw = json.load(open(ROOT / "data" / "pta_raw" / f"set{set_no}.json", encoding="utf-8"))
        exp_tag = f"实验{CN[set_no]}"
        for ptype, (tl, _qt) in TYPE_LABEL.items():
            v = raw["types"].get(ptype)
            if not v:
                continue
            amap = _answer_map(ptype, v)
            base_tags = [SECTION, "PTA", exp_tag, tl]
            seq = 0
            for p in v["problems"]:
                tags = list(base_tags)   # ★ 每题独立一份，别共用同一个 list
                ans = amap.get(p["id"])
                if ans is None:
                    raise ValueError(f"缺答案: 实验{set_no} {ptype} {p['title'][:40]}")
                fixed_note = ""
                for (_sn, _pt, _kw), (_val, _why) in ANSWER_OVERRIDES.items():
                    if _sn == set_no and _pt == ptype and _kw in (p.get("content") or ""):
                        ans = _val
                        fixed_note = f"【订正】{_why}"
                        break
                content = _norm_text(p.get("content") or "").strip()
                cfg = p.get("problemConfig") or {}
                options: list[str] = []
                if ptype == "MULTIPLE_CHOICE":
                    options = [str(x).strip() for x in
                               (cfg.get("multipleChoiceProblemConfig") or {}).get("choices", [])]
                elif ptype == "MULTIPLE_CHOICE_MORE_THAN_ONE_ANSWER":
                    options = [str(x).strip() for x in
                               (cfg.get("multipleChoiceMoreThanOneAnswerProblemConfig") or {}).get("choices", [])]
                # 完全重复的题（跨实验一字不差）：只收一次，但把重出的实验补进 tag
                sig = (ptype, content, tuple(options), json.dumps(ans, ensure_ascii=False))
                if sig in seen_sig:
                    old_tags = seen_sig[sig]["tags"]
                    if exp_tag not in old_tags:
                        old_tags.append(exp_tag)
                    continue
                seq += 1
                stem = _short_stem(content, fallback="程序阅读")
                title = f"{exp_tag}·{tl}{seq:02d}：{stem}"
                statement = content or p["title"]
                explanation = (f"PTA《数据25-Python{exp_tag} {SET_SHORT[set_no]}》原题。")
                if fixed_note:
                    explanation += fixed_note
                common = dict(subject="python", section=SECTION, tags=tags)
                if ptype == "TRUE_OR_FALSE":
                    val = str(ans).upper() == "TRUE"
                    prob = bank_kit.tf(title, statement, val,
                                       explanation=explanation + f"标准答案：{'对' if val else '错'}。",
                                       difficulty=1, **common)
                elif ptype == "MULTIPLE_CHOICE":
                    letter = str(ans).strip().upper()
                    if not (2 <= len(options) <= 8):
                        raise ValueError(f"单选选项数异常 {len(options)}: {title}")
                    text = options[ord(letter) - 65] if len(letter) == 1 and letter.isalpha() else ""
                    prob = bank_kit.mc(title, statement, options, letter,
                                       explanation=explanation + f"标准答案：{letter}（{text}）。",
                                       difficulty=1, **common)
                elif ptype == "MULTIPLE_CHOICE_MORE_THAN_ONE_ANSWER":
                    letters = sorted(str(x).strip().upper() for x in ans)
                    key = "".join(letters)
                    texts = "；".join(f"{L}. {options[ord(L) - 65]}" for L in letters)
                    explanation += f"标准答案：{key}（{texts}）。"
                    if len(options) <= 8:
                        prob = bank_kit.multi(title, statement, options, letters,
                                              explanation=explanation, difficulty=2, **common)
                    else:
                        # 9 选项题：bank_kit.multi 硬限 8 项，直接走 _theory 构造
                        alts = [key] + ([key[::-1]] if len(key) <= 3 else [])
                        prob = bank_kit._theory(
                            title=title, subject="python", section=SECTION,
                            statement_md=statement, answers=alts,
                            explanation=explanation, tags=tags, difficulty=2,
                            total_score=bank_kit.SCORE_MULTI, choices=options,
                            question_type="multiple_choice",
                            output_format="若干个选项字母，按字母升序连写（如 `AC`）",
                            tip="**多选题**：正确选项不止一个，点选切换，再次点击可取消。")
                else:  # FILL_IN_THE_BLANK
                    raw_answers = ans if isinstance(ans, list) else [ans]
                    answers = _fill_answers(raw_answers)
                    explanation += ("标准答案：" + "；".join(raw_answers) + "。"
                                    if len(raw_answers) > 1 else f"标准答案：{raw_answers[0]}。")
                    hint = ""
                    if len(raw_answers) > 1:
                        hint = (f"**本题有 {len(raw_answers)} 个空**：按顺序把各空答案写在同一行，"
                                "用空格分隔（例如 `A B`）。")
                    prob = bank_kit.fill(title, statement, answers,
                                         explanation=explanation, tags=tags,
                                         difficulty=1, hint=hint, **{k: v for k, v in common.items() if k != "tags"})
                seen_sig[sig] = prob
                probs.append(prob)
    return probs


# --------------------------------------------------------------------------- #
# 编程类（编程 / 程序填空 / 函数题）
# --------------------------------------------------------------------------- #

def _load_specs() -> dict[str, dict]:
    specs: dict[str, dict] = {}
    for i in SETS:
        m = importlib.import_module(f"pyfinal_s{i}")
        for k, v in m.SPECS.items():
            key = k.strip()
            if key in specs:
                raise ValueError(f"SPEC 重复：{key}")
            specs[key] = v
    return specs


def _split_programming(content: str, title: str) -> tuple[str, str, str]:
    """把 PTA 的 PROGRAMMING 题面拆成 (正文, 输入格式, 输出格式)。"""
    text = _norm_text(content).strip()
    heads = list(re.finditer(r"^#{2,4}\s*(.+?)\s*$", text, re.M))
    in_h = out_h = None
    for h in heads:
        name = h.group(1)
        if in_h is None and "输入格式" in name:
            in_h = h
        elif out_h is None and "输出格式" in name:
            out_h = h
    if in_h is None:
        return text, "见题面（标准输入）", "见题面（标准输出）"

    def section(start, end):
        return text[start.end():end].strip()

    first = heads[0]
    statement = text[:first.start()].strip()
    # 输入格式一段：从 in_h 到下一个标题（输出格式/输入样例……）
    idx = heads.index(in_h)
    nxt = heads[idx + 1] if idx + 1 < len(heads) else None
    input_fmt = section(in_h, nxt.start() if nxt else len(text))
    out_fmt = "见题面（标准输出）"
    if out_h is not None:
        idx2 = heads.index(out_h)
        nxt2 = heads[idx2 + 1] if idx2 + 1 < len(heads) else None
        out_fmt = section(out_h, nxt2.start() if nxt2 else len(text))
    return statement, input_fmt or "见题面（标准输入）", out_fmt or "见题面（标准输出）"


def _completion_statement(content: str, ptype: str) -> str:
    text = _norm_text(content).strip()
    lines = text.split("\n")
    if lines and lines[0].lstrip().startswith("### "):
        lines = lines[1:]
    text = "\n".join(lines).strip()
    if ptype == "FILL_IN_THE_BLANK_FOR_PROGRAMMING":
        note = ("> **说明**：本题在 PTA 原为「程序填空题」，这里收编为完整编程题——"
                "请读懂原题代码与注释，补全空缺后提交一份**完整可运行**的 Python 程序"
                "（从标准输入读取数据、向标准输出打印结果）。")
    else:
        note = ("> **说明**：本题在 PTA 原为「函数题」，这里收编为完整编程题——"
                "请按题目要求实现函数并补充主程序，提交一份**完整可运行**的 Python 程序"
                "（读取标准输入、输出与样例一致；不必照搬原裁判程序的写法）。")
    return text + "\n\n" + note


def _official_samples(raw: dict, spec: dict) -> list[tuple[str, str]]:
    if spec.get("samples"):
        return [(a, b) for a, b in spec["samples"]]
    for cfg in (raw.get("config") or {}).values():
        if isinstance(cfg, dict) and cfg.get("exampleTestDatas"):
            seen, out = set(), []
            for e in cfg["exampleTestDatas"]:
                pair = (e.get("input", ""), e.get("output", ""))
                if pair not in seen:
                    seen.add(pair)
                    out.append(pair)
            return out
    return []


def _run(code: str, inp: str, path: Path, td: str) -> str:
    path.write_text(code, encoding="utf-8")
    p = subprocess.run([PYTHON, str(path)], input=inp.encode("utf-8"),
                       capture_output=True, timeout=15, cwd=td)
    if p.returncode != 0:
        raise RuntimeError("运行失败 rc=%s: %s" % (p.returncode,
                                                  p.stderr.decode("utf-8", "replace")[-400:]))
    return _norm_text(p.stdout.decode("utf-8", "replace"))


def build_coding() -> list[dict]:
    raws = json.load(open(ROOT / "data" / "pta_coding_raw.json", encoding="utf-8"))
    specs = _load_specs()
    raw_by_title = {x["title"].strip(): x for x in raws}
    missing = [t for t in raw_by_title if t not in specs]
    extra = [k for k in specs if k not in raw_by_title]
    if missing or extra:
        raise ValueError(f"SPEC 与抓取数据不齐：missing={missing} extra={extra}")

    def one(item):
        title_raw, x = item
        spec = specs[title_raw]
        set_no = int(x["set"])
        exp_tag = f"实验{CN[set_no]}"
        title = _clean_ws(x["title"])
        if title in IMAGE_NOTES:
            pass
        ptype = x["type"]
        ref = spec.get("ref") or (x.get("code") or "")
        alt = spec["alt"]
        if not ref.strip() or not alt.strip():
            raise ValueError(f"缺 ref/alt: {title}")
        content = _norm_text(x.get("content") or "")
        # 配图行剔除（统一在文字化说明中补回）
        content = IMG_RE.sub("", content)
        if ptype == "PROGRAMMING":
            statement, input_fmt, output_fmt = _split_programming(content, title)
        else:
            statement = _completion_statement(content, ptype)
            input_fmt = "见题面（从标准输入读取数据）"
            output_fmt = "见题面（向标准输出打印结果）"
        if title in IMAGE_NOTES:
            statement = (statement.rstrip() + "\n\n> **配图说明（原题图片未能抓取）**："
                         + IMAGE_NOTES[title])
        if title in EXTRA_NOTES:
            statement = (statement.rstrip() + "\n\n> **判题提示**："
                         + EXTRA_NOTES[title])
        if not statement:
            statement = title

        samples = _official_samples(x, spec)
        if not samples:
            raise ValueError(f"没有官方样例：{title}")
        extra_inputs = []
        seen_in = set()
        for inp, _out in samples:
            ni = _norm_input(inp)
            seen_in.add(ni)
        for inp in spec.get("tests", []):
            ni = _norm_input(inp)
            if ni and ni not in seen_in:
                seen_in.add(ni)
                extra_inputs.append(ni)

        errs = []
        with tempfile.TemporaryDirectory(prefix="pyfinal_") as td:
            rp, ap = Path(td) / "ref.py", Path(td) / "alt.py"
            cases = []
            for inp, out in samples:
                ni = _norm_input(inp)
                exp = _norm_output(out)
                try:
                    rout = _run(ref, ni, rp, td)
                    aout = _run(alt, ni, ap, td)
                except Exception as exc:
                    raise RuntimeError(f"{title} 样例运行失败: {exc}")
                if not compare(_norm_output(exp), rout, "standard", 1e-6):
                    errs.append(f"ref≠样例 input={ni!r} exp={exp!r} got={rout!r}")
                if not compare(_norm_output(exp), aout, "standard", 1e-6):
                    errs.append(f"alt≠样例 input={ni!r} exp={exp!r} got={aout!r}")
                cases.append({"stdin": ni, "expected_stdout": exp,
                              "is_sample": 1, "kind": "sample", "explanation": ""})
            for ni in extra_inputs:
                try:
                    rout = _run(ref, ni, rp, td)
                    aout = _run(alt, ni, ap, td)
                except Exception as exc:
                    raise RuntimeError(f"{title} 补充测试运行失败: {exc}")
                if not rout.strip():
                    # 输出为空的边界输入（如 n=0）不适合当测试点：期望输出空串
                    # 会被校验器判为「期望输出为空」，直接跳过
                    print(f"  [skip] {title} 补充测试输出为空，跳过 input={ni!r}")
                    continue
                if not compare(rout, aout, "standard", 1e-6):
                    errs.append(f"补充测试 ref≠alt input={ni!r}\n ref={rout!r}\n alt={aout!r}")
                cases.append({"stdin": ni, "expected_stdout": _norm_output(rout),
                              "is_sample": 0, "kind": "manual", "explanation": ""})
            if errs:
                raise RuntimeError(title + " 校验失败：\n  " + "\n  ".join(errs[:6]))

        tags = [SECTION, "PTA", exp_tag,
                {"PROGRAMMING": "编程", "CODE_COMPLETION": "函数题",
                 "FILL_IN_THE_BLANK_FOR_PROGRAMMING": "程序填空"}[ptype]]
        return {
            "title": title,
            "subject": "python",
            "line": "python",
            "question_type": "programming",
            "difficulty": 2,
            "total_score": 10,
            "tags": tags,
            "source_section": SECTION,
            "statement_md": statement,
            "input_format": input_fmt,
            "output_format": output_fmt,
            "constraints_md": "时间限制 1000 ms；内存限制 256 MB。",
            "time_limit_ms": 1000,
            "memory_limit_mb": 256,
            "checker": "standard",
            "origin": "pta",
            "status": "published",
            "reference_solution": ref if ref.endswith("\n") else ref + "\n",
            "alt_solution": alt if alt.endswith("\n") else alt + "\n",
            "cases": cases,
        }

    items = list(raw_by_title.items())
    with ThreadPoolExecutor(max_workers=8) as ex:
        out = list(ex.map(one, items))
    # 保持实验顺序：按 set 再按 raw 中顺序
    order = {x["title"].strip(): i for i, x in enumerate(raws)}
    out.sort(key=lambda p: order[p["title"]])
    return out


# --------------------------------------------------------------------------- #
# 输出
# --------------------------------------------------------------------------- #

HEADER = '''# -*- coding: utf-8 -*-
"""「期末速成复习」题库 —— 自动生成，**不要手改本文件**。

来源：PTA（拼题A）《数据25-Python》实验一 ~ 实验六 全量题目
      （判断 / 单选 / 多选 / 填空 / 程序填空 / 函数题 / 编程）
生成器：tools/gen_py_final.py
分节：期末速成复习

重生成：
    D:/Pythontools/Python/python.exe tools/gen_py_final.py
"""

PY_FINAL_PROBLEMS: list[dict] = '''

TAIL = "\n"


def _dump(probs: list[dict]) -> str:
    # 已有题库也可直接调用 _dump 补教学标签，不需重新下载题目或生成用例。
    for p in probs:
        topics = TOPICS.get(p["title"])
        if not topics:
            raise ValueError(f"请在 tools/pyfinal_topics.py 补充标签：{p['title']}")
        p["tags"] = list(dict.fromkeys([*p["tags"], *topics]))
    body = json.dumps(probs, ensure_ascii=False, indent=4)
    body = (body.replace(": null", ": None")
                .replace(": true", ": True")
                .replace(": false", ": False"))
    return HEADER + body + TAIL


def _sanity(probs: list[dict], existing_titles: set[str]) -> list[str]:
    errs: list[str] = []
    seen: set[str] = set()
    for i, p in enumerate(probs, 1):
        t = p["title"]
        if t in seen:
            errs.append(f"[{i}] 标题重复：{t}")
        if t in existing_titles:
            errs.append(f"[{i}] 与旧库标题撞名：{t}")
        seen.add(t)
        for k in ("statement_md", "reference_solution", "source_section"):
            if not str(p.get(k) or "").strip():
                errs.append(f"[{i}] {t} 缺字段 {k}")
        if p.get("line") == "python":
            for k in ("input_format", "output_format", "alt_solution"):
                if not str(p.get(k) or "").strip():
                    errs.append(f"[{i}] {t} 缺字段 {k}")
        if not p["cases"]:
            errs.append(f"[{i}] {t} 没有测试用例")
        if p["total_score"] <= 0:
            errs.append(f"[{i}] {t} 满分非法")
        for j, c in enumerate(p["cases"], 1):
            if not c["expected_stdout"]:
                errs.append(f"[{i}] {t} 第 {j} 个用例期望输出为空")
    return errs


def main() -> int:
    obj = build_objective()
    print(f"客观题：{len(obj)} 题（判断/单选/多选/填空）")
    cod = build_coding()
    print(f"编程类：{len(cod)} 题")
    probs = obj + cod
    total_cases = sum(len(p["cases"]) for p in probs)
    print(f"合计 {len(probs)} 题，{total_cases} 个测试点")

    # 旧库标题（仅用于撞名校验；动态 import 各模块）
    existing: set[str] = set()
    mods = [
        ("app.seed", "CORE_PROBLEMS"), ("app.problems_bank", "BANK_PROBLEMS"),
        ("app.problems_bank_py_theory", "PY_THEORY_PROBLEMS"),
        ("app.problems_bank_py_theory2", "PY_THEORY2_PROBLEMS"),
        ("app.problems_bank_py_prog", "PY_PROG_PROBLEMS"),
        ("app.problems_bank_py_tricks", "PY_TRICKS_PROBLEMS"),
        ("app.problems_bank_py_bits", "PY_BITS_PROBLEMS"),
    ]
    for i in range(1, 9):
        mods.append((f"app.problems_bank_cpp_basic{i}", f"CPP_BASIC{i}_PROBLEMS"))
    mods += [
        ("app.problems_bank_cpp_prog", "CPP_PROG_PROBLEMS"),
        ("app.problems_bank_cpp_theory", "CPP_THEORY_PROBLEMS"),
        ("app.problems_bank_cpp_theory2", "CPP_THEORY2_PROBLEMS"),
        ("app.problems_bank_cpp_tricks", "CPP_TRICKS_PROBLEMS"),
        ("app.problems_bank_ds", "DS_PROBLEMS"),
        ("app.problems_bank_ds_list", "DS_LIST_PROBLEMS"),
        ("app.problems_bank_ds_prog", "DS_PROG_PROBLEMS"),
        ("app.problems_bank_ds_theory", "DS_THEORY_PROBLEMS"),
        ("app.problems_bank_ds_tricks", "DS_TRICKS_PROBLEMS"),
        ("app.problems_bank_linux", "LINUX_PROBLEMS"),
    ]
    for mod, attr in mods:
        try:
            m = importlib.import_module(mod)
            existing |= {str(p.get("title", "")).strip() for p in getattr(m, attr, [])}
        except Exception as exc:
            print(f"[skip] {mod}: {exc}")

    bad = _sanity(probs, existing)
    if bad:
        print("★ 自检不通过：")
        for b in bad:
            print("   " + b)
        return 1
    print("自检通过 ✅")
    OUT_PATH.write_text(_dump(probs), encoding="utf-8", newline="\n")
    print(f"已写入 {OUT_PATH}（{OUT_PATH.stat().st_size} 字节）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
