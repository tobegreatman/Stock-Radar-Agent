#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""缺口规则回放：把 12-07 之前交付的报告按「旧规则 vs 新规则」重算评级，看有没有变化。

用法：
    python tools/replay_soft_rule.py [--dir 工作目录]

旧规则（v1.9 及以前）：缺 ≥2 项 → 该维锁 5.0；软维度 ≥3 个 → 评级降一档。
新规则（v1.10）      ：子项缺失取可得均值（不填 5.0）、整维缺失才 5.0 占位；缺口权重 G ≥25% 才降档。

回放做两件事：
1) 文件回放：读已交付 HTML 里的 DATA.dims 与维度卡的 soft 标记，按两套规则分别复算评级，与报告上印的评级对照。
2) 反事实：把「某维因缺数被锁 5.0」改成「按观察值计分」，看评级会不会变——这是这次改规则的核心争议点。
"""

import argparse
import glob
import json
import os
import re
import sys

WEIGHTS = [
    ("D1", 0.12), ("D2", 0.13), ("D3", 0.13), ("D4", 0.10), ("D5", 0.15),
    ("D6", 0.10), ("D7", 0.10), ("D8", 0.08), ("D9", 0.04), ("D10", 0.05),
]
GRADE_ORDER = ["A+", "A", "B", "C", "D"]


def grade_of(total):
    if total >= 8.50:
        return "A+"
    if total >= 7.50:
        return "A"
    if total >= 6.50:
        return "B"
    if total >= 5.50:
        return "C"
    return "D"


def downgrade(grade):
    return GRADE_ORDER[min(GRADE_ORDER.index(grade) + 1, len(GRADE_ORDER) - 1)]


def parse_report(html):
    """返回 (dims{id: score}, soft{id: weight}, 报告里的评级)。"""
    m = re.search(r"var DATA = (\{.*?\});", html, re.S)
    if not m:
        return None, None, None
    try:
        data = json.loads(m.group(1))
    except ValueError:
        return None, None, None
    vals = [float(d["v"]) for d in data.get("dims", [])][:10]
    if len(vals) != 10:
        return None, None, None
    dims = {k: v for (k, _), v in zip(WEIGHTS, vals)}
    pat = re.compile(
        r'class="dim\s+soft"[^>]*>\s*<summary>\s*<span class="dn">(D\d+)[^<]*<small>(\d+(?:\.\d+)?)%'
    )
    soft = {mm.group(1): float(mm.group(2)) / 100.0 for mm in pat.finditer(html)}
    g = re.search(r'class="rate[^"]*"[^>]*>\s*(A\+|A|B|C|D)\s*<', html)
    return dims, soft, (g.group(1) if g else None)


def total_of(dims):
    return sum(dims[k] * w for k, w in WEIGHTS)


def old_rule(dims, soft):
    """旧规则：soft 维锁 5.0（报告里已是 5.0）+ 个数 ≥3 降一档。"""
    total = total_of(dims)
    g = grade_of(total)
    if len(soft) >= 3:
        g = downgrade(g)
    return total, g


def new_rule(dims, soft):
    """新规则：不锁 5.0（分数取报告值），缺口权重 G ≥25% 降一档。"""
    total = total_of(dims)
    g = grade_of(total)
    gap = sum(soft.values())
    if gap >= 0.25 - 1e-9:
        g = downgrade(g)
    return total, g, gap


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    args = ap.parse_args()
    root = args.dir
    files = sorted(glob.glob(os.path.join(root, "A股雷达-*.html")))
    files += sorted(glob.glob(os.path.join(root, "reports", "A股雷达-*.html")))

    print("=" * 96)
    print("① 文件回放：已交付报告在两套规则下的评级")
    print("=" * 96)
    print("%-42s %-6s %-7s %-7s %-7s %-8s %s" % ("报告", "总分", "缺口G", "旧规则", "新规则", "已印评级", "结论"))
    changed = 0
    seen = set()
    for p in files:
        html = open(p, encoding="utf-8").read()
        dims, soft, shown = parse_report(html)
        if dims is None:
            print("%-42s 解析失败" % os.path.basename(p))
            continue
        key = os.path.basename(p)
        if key in seen and "reports" in p:
            continue
        seen.add(key)
        t_old, g_old = old_rule(dims, soft)
        t_new, g_new, gap = new_rule(dims, soft)
        soft_ids = "、".join(soft) or "无"
        ok = (g_new == shown)
        changed += 0 if ok else 1
        print("%-42s %-6.2f %-7s %-7s %-7s %-8s %s" % (
            key.replace("A股雷达-", "").replace(".html", ""), t_new,
            "%.0f%%(%s)" % (gap * 100, soft_ids), g_old, g_new, shown,
            "一致" if ok else "★不一致"))

    print()
    print("=" * 96)
    print("② 反事实：如果某维因缺数被锁 5.0，两套规则分别给什么评级")
    print("=" * 96)
    print("%-16s %-10s %-14s %-14s %-10s %s" % ("场景", "该维实际", "旧规则总分/评级", "新规则总分/评级", "评级差", "说明"))
    cases = []
    # 从实际报告里取两个有代表性的分数格局
    zj = None
    for p in files:
        if "300308" in p:
            zj = parse_report(open(p, encoding="utf-8").read())[0]
            break
    if zj is None:
        print("找不到 300308 报告，跳过反事实")
        return 0

    def cf(label, dim_id, actual, dims_base):
        d_old = dict(dims_base)
        d_old[dim_id] = 5.0                      # 旧规则把该维锁 5.0
        t_o = total_of(d_old)
        g_o = grade_of(t_o)
        d_new = dict(dims_base)
        d_new[dim_id] = actual                   # 新规则用观察值
        t_n = total_of(d_new)
        g_n = grade_of(t_n)
        w = dict(WEIGHTS)[dim_id]
        note = "G=%.0f%% 不降档" % (w * 100)
        up = GRADE_ORDER.index(g_n) - GRADE_ORDER.index(g_o)
        print("%-16s %-10.1f %-14s %-14s %-10s %s" % (
            label, actual, "%.2f / %s" % (t_o, g_o), "%.2f / %s" % (t_n, g_n),
            ("%+d 档" % up) if up else "0", note))

    cf("D6 缺数（资金失血）", "D6", zj["D6"], zj)
    cf("D10 缺数（实际满分）", "D10", 10.0, zj)
    cf("D5 缺数（估值偏贵）", "D5", 4.0, zj)

    print()
    print("=" * 96)
    print("③ 小维误触发：D9+D8+D7 三维同时有缺口（G=22%）")
    print("=" * 96)
    soft_ids = {k: dict(WEIGHTS)[k] for k in ("D9", "D8", "D7")}
    t_old, g_old = old_rule(zj, soft_ids)
    t_new, g_new, gap = new_rule(zj, soft_ids)
    print("旧规则（个数 ≥3 降档）：%.2f → %s" % (t_old, g_old))
    print("新规则（缺口 %.0f%% < 25%% 不降档）：%.2f → %s" % (gap * 100, t_new, g_new))
    print("结论：旧规则会把合计 22% 的三个小维当成与大权重维等价，新规则不会。")
    print()
    print("文件回放不一致数量：%d" % changed)
    return 0 if changed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
