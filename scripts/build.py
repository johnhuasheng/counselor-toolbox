"""本地/CI 打包脚本：生成单文件可执行程序到 dist/。

用法：
    python scripts/build.py            # 文件名自动带上系统和架构，如 CounselorToolbox-windows-x64.exe
    python scripts/build.py --name X   # 自定义文件名（不含扩展名）

发布文件名只用英文和数字，避免不同系统、浏览器下载时出现乱码。
"""

from __future__ import annotations

import argparse
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def default_name() -> str:
    system = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")
    machine = platform.machine().lower()
    arch = {"amd64": "x64", "x86_64": "x64", "arm64": "arm64", "aarch64": "arm64"}.get(machine, machine or "unknown")
    return f"CounselorToolbox-{system}-{arch}"


def main() -> int:
    parser = argparse.ArgumentParser(description="打包辅导员工具箱")
    parser.add_argument("--name", default=default_name())
    args = parser.parse_args()

    for folder in ("build", "dist"):
        shutil.rmtree(ROOT / folder, ignore_errors=True)
    env = dict(os.environ, CT_EXE_NAME=args.name)
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
           "--distpath", str(ROOT / "dist"), "--workpath", str(ROOT / "build"),
           str(ROOT / "packaging" / "counselor_toolbox.spec")]
    print("运行：", " ".join(cmd))
    result = subprocess.run(cmd, cwd=ROOT, env=env)
    if result.returncode != 0:
        return result.returncode
    produced = sorted((ROOT / "dist").iterdir())
    for p in produced:
        print(f"完成：{p}  ({p.stat().st_size / 1024 / 1024:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
