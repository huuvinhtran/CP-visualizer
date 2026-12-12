#!/usr/bin/env python3
"""Đóng gói skill cp-visualizer thành file .skill dùng được ngoài repo (claude.ai).

    python3 tools/package_skill.py            # -> dist/cp-visualizer.skill

Trong repo, script của skill import engine từ engine/cpviz_engine. Gói .skill phải tự
chứa, nên script này chép cpviz_engine vào scripts/ của skill trước khi nén.
"""
import os
import shutil
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(ROOT, ".claude", "skills", "cp-visualizer")
ENGINE = os.path.join(ROOT, "engine", "cpviz_engine")


def main(out=os.path.join(ROOT, "dist", "cp-visualizer.skill")):
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
    with tempfile.TemporaryDirectory() as tmp:
        dst = os.path.join(tmp, "cp-visualizer")
        shutil.copytree(SKILL, dst, ignore=ignore)
        shutil.copytree(ENGINE, os.path.join(dst, "scripts", "cpviz_engine"), ignore=ignore)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            for base, _, files in os.walk(dst):
                for name in sorted(files):
                    full = os.path.join(base, name)
                    z.write(full, os.path.relpath(full, tmp))
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
