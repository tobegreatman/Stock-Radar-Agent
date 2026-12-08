#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""检查评分口径在 SKILL / rubric / prompt / verify_report 之间是否一致。

用法：
    python tools/check_consistency.py
"""

import hashlib
import os
import re
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL_DIR = os.path.join(ROOT, ".trae", "skills", "a-stock-radar")
RUBRIC = os.path.join(SKILL_DIR, "references", "scoring-rubric.md")
SKILL = os.path.join(SKILL_DIR, "SKILL.md")
TRADING = os.path.join(SKILL_DIR, "references", "trading-rules.md")
PROMPT = os.path.join(ROOT, "prompt.md")
VERIFY = os.path.join(SKILL_DIR, "scripts", "verify_report.py")
RENDER = os.path.join(SKILL_DIR, "scripts", "render_report.py")
FETCH = os.path.join(SKILL_DIR, "scripts", "fetch_data.py")
ZIP = os.path.join(ROOT, "a-stock-radar.zip")

results = []


def record(ok, name, detail=""):
    results.append((ok, name, detail))


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def weights_from_markdown(text):
    found = re.findall(r"^\|\s*D(\d+)\s*\|[^|]*\|\s*(\d+)%\s*\|", text, re.M)
    return {"D%s" % k: float(v) / 100 for k, v in found}


def weights_from_verify(text):
    found = re.findall(r'\("D(\d+)",\s*([0-9.]+)\)', text)
    return {"D%s" % k: float(v) for k, v in found}


def thresholds_from_verify(text):
    return [float(x) for x in re.findall(r"total >= ([0-9.]+)", text)]


def thresholds_from_skill(text):
    found = set()
    for v in re.findall(r"\|\s*≥\s*([0-9.]+)\s*\|\s*\*\*[A-D]\+?\*\*", text):
        found.add(round(float(v), 2))
    for v in re.findall(r"\|\s*([0-9.]+)\s*[–-]\s*[0-9.]+\s*\|\s*\*\*[A-D]\+?\*\*", text):
        found.add(round(float(v), 2))
    return sorted(found)


def md5(path):
    with open(path, "rb") as fh:
        return hashlib.md5(fh.read()).hexdigest()


def main():
    for path in (RUBRIC, SKILL, PROMPT, VERIFY, RENDER, FETCH, TRADING):
        if not os.path.isfile(path):
            record(False, "必需文件", "缺失：%s" % os.path.relpath(path, ROOT))
    if not all(r[0] for r in results if r[1] == "必需文件"):
        return report()

    w_rubric = weights_from_markdown(read(RUBRIC))
    w_prompt = weights_from_markdown(read(PROMPT))
    w_verify = weights_from_verify(read(VERIFY))
    record(w_rubric == w_prompt == w_verify, "十维权重",
           "rubric=%s prompt=%s verify=%s" % (
               "一致" if w_rubric == w_verify else w_rubric,
               "一致" if w_prompt == w_verify else w_prompt,
               "一致" if w_verify == w_rubric else w_verify))
    record(abs(sum(w_verify.values()) - 1.0) < 1e-9, "权重合计", "%.2f" % sum(w_verify.values()))

    t_verify = sorted(thresholds_from_verify(read(VERIFY)))
    t_skill = thresholds_from_skill(read(SKILL))
    record(t_verify == t_skill, "评级阈值", "verify=%s skill=%s" % (t_verify, t_skill))

    # ---- 口径同源：D5 只能有一套判定、D1 只能有一套取点阶梯（v1.9 起） ----
    rubric_t, trading_t, prompt_t = read(RUBRIC), read(TRADING), read(PROMPT)

    record(
        all("regime shift" in t for t in (rubric_t, prompt_t)) and "scoring-rubric" in trading_t,
        "D5 口径同源",
        "rubric=%s prompt=%s | trading 引用 rubric=%s" % (
            "有" if "regime shift" in rubric_t else "缺",
            "有" if "regime shift" in prompt_t else "缺",
            "是" if "scoring-rubric" in trading_t else "否",
        ),
    )
    record(
        "`TTM-PE` / `FWD-PE` / `PB`" not in trading_t,
        "D5 标签唯一",
        "trading-rules 不得再把 FWD-PE 当评分标签",
    )
    record(
        "完整年度归母净利同比 > 100%" in rubric_t and ">100%" in prompt_t,
        "regime shift 三条件",
        "第 3 条（完整年度 >100%%）须同时在 rubric 与 prompt：rubric=%s prompt=%s" % (
            "有" if "完整年度归母净利同比 > 100%" in rubric_t else "缺",
            "有" if ">100%" in prompt_t else "缺",
        ),
    )
    record(
        all("不足 2 项" in t and "9.5" in t for t in (rubric_t, prompt_t)),
        "D1 取点阶梯",
        "rubric/prompt 均须含 4-3-2 条计数表：%s / %s" % (
            "有" if ("不足 2 项" in rubric_t and "9.5" in rubric_t) else "缺",
            "有" if ("不足 2 项" in prompt_t and "9.5" in prompt_t) else "缺",
        ),
    )
    record(
        "仅 D8" in rubric_t and "不适用 §2.2" in rubric_t,
        "§2.2 范围收窄",
        "主导指标法只作用于 D8，D1/D2 已排除",
    )

    skill_t = read(SKILL)
    # 旧口径三类：缺≥2项判软维度 / 软维度≥3个降档 / 非 D5 场景锁 5.0。
    # 变更记录里的「取消…」「不再…」是对照说明，不算违规。
    # 「锁 5.0」只在 SKILL/prompt 查：rubric 的 D5 小节与变更记录里它是正当表述。
    base_rules = [("缺 ≥2 项即", ("取消", "不再有", "改为")),
                  ("软维度 ≥3 个", ("取消", "不再", "冲突"))]
    lock_rule = [("锁 5.0", ("D5", "唯一例外", "取代", "不再有"))]
    stale = []
    for name, t, rules in (("rubric", rubric_t, base_rules),
                           ("skill", skill_t, base_rules + lock_rule),
                           ("prompt", prompt_t, base_rules + lock_rule)):
        for line in t.splitlines():
            for rule, allow in rules:
                if rule in line and not any(a in line for a in allow):
                    stale.append("%s:%s「%s」" % (name, rule, line.strip()[:28]))
    record(
        not stale,
        "旧口径残留已清除",
        "仍是判定规则的位置：%s" % ("；".join(stale) if stale else "无（仅存于变更记录/对照说明）"),
    )
    record(
        all(("缺口" in t and "25%" in t and "G" in t) for t in (rubric_t, skill_t, prompt_t)),
        "缺口权重口径",
        "三处均须按 G≥25%% 降档：rubric=%s skill=%s prompt=%s" % tuple(
            "有" if ("缺口" in t and "25%" in t) else "缺" for t in (rubric_t, skill_t, prompt_t)
        ),
    )
    record(
        all("0.25" in read(p) for p in (VERIFY, RENDER)),
        "脚本按权重降档",
        "verify/render 的降档阈值必须是 0.25（不是 soft>=3）",
    )

    # ---- 工程护栏（本轮 P1：模板 token、渲染边界、SKILL 文本、取数路径） ----
    tpl = read(os.path.join(SKILL_DIR, "assets", "report-template.html"))
    render_t = read(RENDER)
    need_blocks = [
        "matrix-rows", "dims", "gap", "fin-rows", "val-rows", "sens-year", "sens-rows",
        "exec-map", "trade-rows", "scenario-rows", "risk", "source-rows", "vfacts", "footer", "data",
    ]
    missing = [b for b in need_blocks if ("<!-- BLOCK:%s -->" % b) not in tpl
               and ("/* BLOCK:%s */" % b) not in tpl]
    record(
        not missing and render_t.count("put_block(html,") >= len(need_blocks) - 1,
        "模板区块标记",
        "缺失=%s；render 使用 put_block %d 处（应 ≥%d），已不再用 str.index 定位"
        % ("、".join(missing) if missing else "无", render_t.count("put_block(html,"), len(need_blocks) - 1),
    )
    record(
        "html.index('<div class=\"dims\">')" not in render_t and "html.index('<!-- FILL: 价格阶梯图" not in render_t,
        "渲染器不再字符串定位",
        "不应再用 html.index(模板片段) 做区块替换",
    )
    guards = {
        "情景行长度校验": "len(row) != 5" in render_t,
        "概率带去重%": 'rstrip("%％")' in render_t,
        "百分比区间不画带": "skip" in render_t and "百分比" in render_t,
        "版本号单一来源": "VERSION =" in render_t and "A股雷达 v[0-9]" in render_t,
    }
    record(all(guards.values()), "渲染器边界护栏",
           "；".join("%s=%s" % (k, "有" if v else "缺") for k, v in guards.items()))

    dup_lines = [ln for ln in set(skill_t.splitlines()) if len(ln.strip()) > 30 and skill_t.count(ln) > 1]
    record(not dup_lines, "SKILL 无重复行",
           "重复=%s" % (" | ".join(x.strip()[:24] for x in dup_lines) if dup_lines else "无"))
    refs = ("scripts/fetch_data.py" in skill_t, "scripts/render_report.py" in skill_t)
    record(all(refs), "SKILL 参考清单完整",
           "fetch_data=%s render_report=%s" % ("有" if refs[0] else "缺", "有" if refs[1] else "缺"))

    acq = read(os.path.join(SKILL_DIR, "references", "data-acquisition.md"))
    record(
        ".trae/skills/a-stock-radar/scripts" not in acq,
        "取数手册路径可移植",
        "不得写死 .trae 前缀（安装到 ~/.workbuddy 后该路径不存在）",
    )
    fetch_t = read(FETCH)
    adapt = {
        "指数退避": "2 ** i" in fetch_t,
        "财务重试3次": "attempts=3, label=\"财务摘要" in fetch_t,
        "东财年度兜底": "_fetch_em_annual" in fetch_t,
        "B组缺失显式告警": "⚠ B 组财务缺失" in fetch_t,
    }
    record(all(adapt.values()), "适配器降级护栏",
           "；".join("%s=%s" % (k, "有" if v else "缺") for k, v in adapt.items()))

    if os.path.isfile(ZIP):
        stale = []
        with zipfile.ZipFile(ZIP) as zf:
            names = set(zf.namelist())
            for path in (SKILL, RUBRIC, VERIFY, RENDER, FETCH,
                         os.path.join(SKILL_DIR, "references", "trading-rules.md"),
                         os.path.join(SKILL_DIR, "references", "data-acquisition.md"),
                         os.path.join(SKILL_DIR, "assets", "report-template.html")):
                arc = "a-stock-radar/" + os.path.relpath(path, SKILL_DIR).replace("\\", "/")
                if arc not in names or zf.read(arc) != open(path, "rb").read():
                    stale.append(arc)
        record(not stale, "zip 与源目录", "需重新打包：%s" % "、".join(stale) if stale else "一致")
    else:
        record(False, "zip 与源目录", "缺少 a-stock-radar.zip")

    return report()


def report():
    width = max(len(name) for _, name, _ in results)
    for ok, name, detail in results:
        print("  %s %-*s  %s" % ("✓" if ok else "✗", width, name, detail))
    fails = [r for r in results if not r[0]]
    print("\n结果：%s" % ("全部一致" if not fails else "%d 项不一致" % len(fails)))
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
