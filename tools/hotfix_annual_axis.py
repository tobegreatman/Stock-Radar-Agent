#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把旧模板产出的报告，年度图热修成三轴（净利自适应 + 毛利率独立百分比轴）。

背景：v1.8 模板把归母净利柱和毛利率线都挂在同一根写死 `max: 25` 的轴上。
2026-12-07 那批报告里，中际旭创（净利 107.97 亿 / 毛利率 42%）、新易盛、胜宏、
生益四份的净利柱与毛利率线被裁在轴外，读者看到的是“净利两年没增长”。

本脚本只改图表配置与 DATA（注入 npMax / 归一 line.min-max），不动正文、不改分数。
改完可反复跑：已修过的文件会被识别并跳过。

用法：
    python tools/hotfix_annual_axis.py                  # 扫根目录 A股雷达-*.html
    python tools/hotfix_annual_axis.py reports/x.html   # 指定文件
    python tools/hotfix_annual_axis.py --dry-run
"""

import glob
import json
import math
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 三轴配置：净利走轴 1（自适应上限），毛利率走轴 2（独立百分比轴，带 offset 不重叠）
ANNUAL_BLOCK = """  mk('annual', (function () {
    var cfg = DATA.line || {};
    var lineName = cfg.name || '毛利率';
    var vals = (cfg.data || []).filter(function (v) { return v != null && isFinite(v); });
    var npArr = (DATA.np || []).filter(function (v) { return v != null && isFinite(v); });
    var npMax = DATA.npMax || (npArr.length ? Math.ceil(Math.max.apply(null, npArr) * 1.1 / 5) * 5 : 10);
    var lineMin = (cfg.min != null) ? cfg.min
      : (vals.length ? Math.floor((Math.min.apply(null, vals) - 5) / 10) * 10 : 0);
    var lineMax = (cfg.max != null) ? cfg.max
      : (vals.length ? Math.ceil((Math.max.apply(null, vals) + 5) / 10) * 10 : 100);
    if (vals.length && Math.max.apply(null, vals) > lineMax) {
      lineMax = Math.ceil((Math.max.apply(null, vals) + 5) / 10) * 10;
    }
    if (vals.length && Math.min.apply(null, vals) < lineMin) {
      lineMin = Math.floor((Math.min.apply(null, vals) - 5) / 10) * 10;
    }
    return {
      title: { text: '年度营收 / 归母净利 / ' + lineName, left: 0, top: 0, textStyle: { fontSize: 13, color: '#374151', fontWeight: 600 } },
      tooltip: { trigger: 'axis' },
      legend: { data: ['营收', '归母净利', lineName], top: 26, itemWidth: 12, itemHeight: 8, textStyle: { fontSize: 11, color: '#4b5563' } },
      grid: { left: 46, right: 78, top: 62, bottom: 30 },
      xAxis: { type: 'category', data: DATA.years, axisLabel: { fontSize: 10, color: '#6b7280' }, axisLine: { lineStyle: { color: '#e4e7ec' } } },
      yAxis: [
        { type: 'value', name: '营收(亿)', nameTextStyle: { fontSize: 10, color: '#9ca3af' }, axisLabel: { fontSize: 10, color: '#6b7280' }, splitLine: { lineStyle: { color: '#f0f2f5' } } },
        { type: 'value', name: '净利(亿)', min: 0, max: npMax, nameTextStyle: { fontSize: 9.5, color: '#9ca3af' }, axisLabel: { fontSize: 10, color: '#6b7280' }, splitLine: { show: false } },
        { type: 'value', name: lineName + '(%)', min: lineMin, max: lineMax, offset: 44, nameTextStyle: { fontSize: 9.5, color: '#9ca3af' }, axisLabel: { fontSize: 10, color: '#6b7280' }, splitLine: { show: false } }
      ],
      series: [
        { name: '营收', type: 'bar', data: DATA.rev, barMaxWidth: 15, itemStyle: { color: '#c3d0dc', borderRadius: [2, 2, 0, 0] } },
        { name: '归母净利', type: 'bar', yAxisIndex: 1, data: DATA.np, barMaxWidth: 11, itemStyle: { color: '#2c5f8a', borderRadius: [2, 2, 0, 0] } },
        { name: lineName, type: 'line', yAxisIndex: 2, data: DATA.line.data, symbolSize: 3.5, smooth: true, lineStyle: { width: 1.3, color: '#93a2b2', type: 'dashed' }, itemStyle: { color: '#93a2b2' } }
      ]
    };
  })());"""


def nice(vals, step=5, pad=1.1):
    return int(math.ceil(max(vals) * pad / step) * step)


def patch(path, dry_run=False):
    html = open(path, encoding="utf-8").read()
    m_data = re.search(r"var DATA = (\{.*?\});", html, re.S)
    if not m_data:
        return "跳过（无 DATA）"
    if "yAxisIndex: 2" in html and '"npMax"' in m_data.group(1):
        return "已修过，跳过"
    m_block = re.search(r"  mk\('annual', \{.*?\n  \}\);\n", html, re.S)
    if not m_block:
        return "跳过（找不到旧 annual 图表块）"

    data = json.loads(m_data.group(1))
    np_arr = [float(x) for x in (data.get("np") or []) if isinstance(x, (int, float))]
    line = data.get("line") or {}
    line_arr = [float(x) for x in (line.get("data") or []) if isinstance(x, (int, float))]
    data["npMax"] = nice(np_arr) if np_arr else 10
    if line_arr:
        lo = math.floor((min(line_arr) - 5) / 10) * 10
        hi = math.ceil((max(line_arr) + 5) / 10) * 10
        line["min"] = min(float(line.get("min") or lo), lo)
        line["max"] = max(float(line.get("max") or hi), hi)
    data["line"] = line

    out = html[:m_block.start()] + ANNUAL_BLOCK + "\n" + html[m_block.end():]
    m2 = re.search(r"var DATA = (\{.*?\});", out, re.S)
    out = out[:m2.start(1)] + json.dumps(data, ensure_ascii=False) + out[m2.end(1):]

    clipped_before = sum(1 for x in np_arr if x > 25)
    if not dry_run:
        open(path, "w", encoding="utf-8", newline="").write(out)
    return "净利轴 0–%d｜毛利率轴 %s–%s｜原被裁净利点 %d 个" % (
        data["npMax"], line.get("min"), line.get("max"), clipped_before)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    dry = "--dry-run" in sys.argv
    files = args or sorted(glob.glob(os.path.join(ROOT, "A股雷达-*.html")))
    for f in files:
        print("%-46s %s" % (os.path.basename(f), patch(f, dry_run=dry)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
