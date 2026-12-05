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
    for path in (RUBRIC, SKILL, PROMPT, VERIFY, RENDER, FETCH):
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
