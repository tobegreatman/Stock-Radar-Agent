#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""修复历史报告里「PE × 净利 敏感性」表的表头串位。

背景：v2.0 模板把表头写死成「PE 低 / PE 中 / PE 高」三列，而数据里的 pes
可能有 4–5 档。表头列数少于表体列数时，浏览器会把 3 个表头按比例摊到更多
列上，看上去就是表头缺失、标题对不上数值。

修法：只重写这一张表的 <thead>，按表体实际列数逐档写上 PE 倍数，其余字节不动。

用法：
    python tools/fix_sens_thead.py .              # 扫描当前目录所有报告，自动反算 PE
    python tools/fix_sens_thead.py f.html --pes 8,12,16,20
"""

import argparse
import glob
import os
import re
import shutil
import statistics
import sys

SENS_TITLE = "PE × 净利 敏感性"


def pe_label(pe):
    pe = float(pe)
    if abs(pe - round(pe)) < 1e-9:
        return "%d×" % int(round(pe))
    return ("%.2f" % pe).rstrip("0").rstrip(".") + "×"


def parse_table(html):
    i = html.find(SENS_TITLE)
    if i < 0:
        return None
    seg = html[i:]
    m = re.search(
        r"<thead>(<tr>.*?</tr>)</thead>\s*<tbody>(.*?)</tbody>", seg, re.S
    )
    if not m:
        return None
    head, body = m.group(1), m.group(2)
    first_row = re.search(r"<tr>(.*?)</tr>", body, re.S).group(1)
    cells = re.findall(r"<td[^>]*>([\d.\-]+)</td>", first_row)
    rows = re.findall(r"<tr><th>净利 ([\d.]+) 亿</th>(.*?)</tr>", body, re.S)
    note = re.search(r'<div class="note">(.*?)</div>', seg, re.S)
    return {
        "head": head,
        "ncols": len(cells),
        "rows": rows,
        "note": re.sub(r"<[^>]+>", "", note.group(1)) if note else "",
        "span": (i + m.start(1), i + m.end(1)),  # head 在原串中的绝对区间
    }


def derive_pes(tbl):
    """由「股价 = 净利 × PE ÷ 股本」反解每一列的 PE，多行取中位数。"""
    m = re.search(r"总股本[^0-9]{0,6}([\d.]+)\s*亿股", tbl["note"]) or re.search(
        r"股本[^0-9]{0,8}([\d.]+)\s*亿股", tbl["note"]
    )
    if not m or not tbl["rows"]:
        return None
    shares = float(m.group(1))
    pes = []
    for c in range(tbl["ncols"]):
        est = []
        for np_, cells_html in tbl["rows"]:
            vals = re.findall(r">([\d.]+)</td>", cells_html)
            if c < len(vals):
                est.append(float(vals[c]) * shares / float(np_))
        if not est:
            return None
        pes.append(statistics.median(est))
    return [int(round(p)) if abs(p - round(p)) < 0.15 else round(p, 1) for p in pes]


def build_head(year_text, pes):
    cells = ['<th style="width:160px">%s</th>' % year_text]
    cells += ['<th class="num">PE %s</th>' % pe_label(p) for p in pes]
    return "<tr>%s</tr>" % "".join(cells)


def fix_file(path, pes=None, dry=False):
    html = open(path, encoding="utf-8").read()
    tbl = parse_table(html)
    if not tbl:
        return "跳过（找不到敏感性表）"
    year = re.search(r">([^<]+)</th>", tbl["head"])
    year_text = year.group(1) if year else "2027E 归母净利"
    n_old = len(re.findall(r"<th", tbl["head"]))
    if n_old == tbl["ncols"] + 1:
        return "表头 %d 列，与表体一致，跳过" % n_old
    if pes is None:
        pes = derive_pes(tbl)
        if not pes:
            return "跳过（无法从股本/股价反算 PE，请用 --pes 指定）"
    if len(pes) != tbl["ncols"]:
        return "跳过（PE 档数 %d ≠ 表体列数 %d）" % (len(pes), tbl["ncols"])
    new_head = build_head(year_text, pes)
    s, e = tbl["span"]
    out = html[:s] + new_head + html[e:]
    if not dry:
        bak_dir = os.path.join(os.path.dirname(os.path.abspath(path)), "_backup_senshead")
        os.makedirs(bak_dir, exist_ok=True)
        shutil.copy2(path, os.path.join(bak_dir, os.path.basename(path)))
        open(path, "w", encoding="utf-8").write(out)
    return "表头 %d 列 → %d 列（%s）%s" % (
        n_old,
        len(pes) + 1,
        "、".join(pe_label(p) for p in pes),
        " [dry-run]" if dry else "",
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("target", help="HTML 文件或目录")
    ap.add_argument("--pes", default=None, help="逗号分隔的 PE 档位，如 8,12,16,20")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    pes = [float(x) for x in args.pes.split(",")] if args.pes else None

    if os.path.isdir(args.target):
        files = sorted(glob.glob(os.path.join(args.target, "*.html")))
    else:
        files = [args.target]
    for f in files:
        try:
            print("%-58s %s" % (os.path.basename(f), fix_file(f, pes, args.dry_run)))
        except Exception as exc:  # noqa: BLE001
            print("%-58s 失败：%s" % (os.path.basename(f), exc))
    return 0


if __name__ == "__main__":
    sys.exit(main())
