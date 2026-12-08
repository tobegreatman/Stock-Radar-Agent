#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 .trae/skills/a-stock-radar 打包成 a-stock-radar.zip，并做完整性自检。

用法：
    python tools/package_skill.py              # 打包 + 自检 + 回写 README 尺寸
    python tools/package_skill.py --install    # 另外同步到 ~/.workbuddy/skills/（运行副本）
"""

import hashlib
import os
import re
import shutil
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL_DIR = os.path.join(ROOT, ".trae", "skills", "a-stock-radar")
OUT = os.path.join(ROOT, "a-stock-radar.zip")
README = os.path.join(ROOT, "README.md")
PROMPT = os.path.join(ROOT, "prompt.md")
INSTALL_DIR = os.path.join(os.path.expanduser("~"), ".workbuddy", "skills", "a-stock-radar")
PREFIX = "a-stock-radar"


def md5(path):
    with open(path, "rb") as fh:
        return hashlib.md5(fh.read()).hexdigest()


def kb(n):
    return "%.1f" % (n / 1024.0)


def update_readme(zip_size, n_files, prompt_size):
    """把 README 里写死的包尺寸改成实际值——否则每次重打包都要人肉回写，必漏。"""
    if not os.path.isfile(README):
        return "README 不存在，跳过"
    text = open(README, encoding="utf-8").read()
    hits = {"n": 0}
    text = re.sub(
        r"(\*\*Skill 安装包\*\*（)[\d.]+ KB / [\d,]+ 字节，\d+ 个文件",
        lambda m: (hits.__setitem__("n", hits["n"] + 1),
                   "%s%s KB / %s 字节，%d 个文件" % (m.group(1), kb(zip_size), format(zip_size, ","), n_files))[1],
        text,
    )
    text = re.sub(
        r"(单文件版提示词（v[\d.]+，)[\d.]+ KB / [\d,]+ 字节",
        lambda m: (hits.__setitem__("n", hits["n"] + 1),
                   "%s%s KB / %s 字节" % (m.group(1), kb(prompt_size), format(prompt_size, ",")))[1],
        text,
    )
    if not hits["n"]:
        return "README 尺寸行未匹配（版本日志行结构可能改了）"
    open(README, "w", encoding="utf-8", newline="").write(text)
    return "README 已更新：zip %s KB / %s 字节，prompt %s KB / %s 字节" % (
        kb(zip_size), format(zip_size, ","), kb(prompt_size), format(prompt_size, ","))


def install():
    """把源目录同步到运行副本，并把 SKILL.md 里的 .trae 前缀换成本机安装路径。"""
    n = 0
    for dirpath, dirnames, filenames in os.walk(SKILL_DIR):
        dirnames[:] = [d for d in dirnames if not d.startswith(".") and d != "__pycache__"]
        for fn in filenames:
            if fn.startswith(".") or fn.endswith(".pyc"):
                continue
            src = os.path.join(dirpath, fn)
            rel = os.path.relpath(src, SKILL_DIR)
            dst = os.path.join(INSTALL_DIR, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            if os.path.basename(src) == "SKILL.md":
                text = open(src, encoding="utf-8", newline="").read()
                text = text.replace(".trae/skills/a-stock-radar/scripts/",
                                    "~/.workbuddy/skills/a-stock-radar/scripts/")
                open(dst, "w", encoding="utf-8", newline="").write(text)
            else:
                shutil.copy2(src, dst)
            n += 1
    return n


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

    prompt_size = os.path.getsize(PROMPT) if os.path.isfile(PROMPT) else 0
    if ok:
        print("  %s" % update_readme(os.path.getsize(OUT), len(items), prompt_size))
        if "--install" in sys.argv[1:]:
            n = install()
            print("  已同步到运行副本：%s（%d 个文件，SKILL.md 路径前缀已替换）" % (INSTALL_DIR, n))
    print("结果：%s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
