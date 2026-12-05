#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 .trae/skills/a-stock-radar 打包成 a-stock-radar.zip，并做完整性自检。

用法：
    python tools/package_skill.py
"""

import hashlib
import os
import shutil
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL_DIR = os.path.join(ROOT, ".trae", "skills", "a-stock-radar")
OUT = os.path.join(ROOT, "a-stock-radar.zip")
PREFIX = "a-stock-radar"


def md5(path):
    with open(path, "rb") as fh:
        return hashlib.md5(fh.read()).hexdigest()


def collect():
    items = []
    for dirpath, dirnames, filenames in os.walk(SKILL_DIR):
        dirnames[:] = sorted(
            d for d in dirnames if not d.startswith(".") and d != "__pycache__"
        )
        for fn in sorted(filenames):
            if fn.startswith(".") or fn.endswith(".pyc"):
                continue
            path = os.path.join(dirpath, fn)
            rel = os.path.relpath(path, SKILL_DIR).replace("\\", "/")
            items.append((path, "%s/%s" % (PREFIX, rel)))
    return sorted(items, key=lambda x: x[1])


def main():
    if not os.path.isdir(SKILL_DIR):
        print("找不到技能目录：%s" % SKILL_DIR)
        return 1

    items = collect()
    if not items:
        print("技能目录为空")
        return 1

    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for path, arc in items:
            zf.write(path, arc)

    ok = True
    with zipfile.ZipFile(OUT) as zf:
        bad = zf.testzip()
        if bad:
            print("FAIL zip 损坏：%s" % bad)
            ok = False
        names = sorted(zf.namelist())
        if names != [arc for _, arc in items]:
            print("FAIL zip 条目与源目录不一致")
            ok = False

    tmp = tempfile.mkdtemp(prefix="radar_pkg_")
    try:
        with zipfile.ZipFile(OUT) as zf:
            zf.extractall(tmp)
        for path, arc in items:
            extracted = os.path.join(tmp, *arc.split("/"))
            if md5(path) != md5(extracted):
                print("FAIL md5 不一致：%s" % arc)
                ok = False
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("文件数：%d ｜ 大小：%d 字节（%.1f KB）" % (len(items), os.path.getsize(OUT), os.path.getsize(OUT) / 1024))
    for path, arc in items:
        print("  %-48s %7d  %s" % (arc, os.path.getsize(path), md5(path)[:8]))
    print("结果：%s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
