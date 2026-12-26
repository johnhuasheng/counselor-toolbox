# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 打包配置：生成单文件、无需安装 Python 的可执行文件。
# 用法：python scripts/build.py （会设置 CT_EXE_NAME 并调用本文件）
import os
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).resolve().parent  # noqa: F821  (SPECPATH 由 PyInstaller 注入)
SRC = ROOT / "src"
NAME = os.environ.get("CT_EXE_NAME", "CounselorToolbox")

hidden = collect_submodules("uvicorn") + collect_submodules("counselor_toolbox")
if sys.platform == "win32":
    hidden += ["win32com.client", "pythoncom", "pywintypes"]

a = Analysis(  # noqa: F821
    [str(ROOT / "packaging" / "entry.py")],
    pathex=[str(SRC)],
    datas=[(str(SRC / "counselor_toolbox" / "resources"), "counselor_toolbox/resources")],
    hiddenimports=hidden,
    excludes=["pandas", "numpy", "matplotlib", "PIL.ImageQt", "PyQt5", "PySide6", "IPython", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure)  # noqa: F821
exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name=NAME,
    debug=False,
    strip=False,
    upx=False,
    console=True,  # 保留控制台窗口：显示访问地址，关闭窗口即退出程序
    icon=str(ROOT / "packaging" / "icon.ico") if (ROOT / "packaging" / "icon.ico").exists() else None,
)
