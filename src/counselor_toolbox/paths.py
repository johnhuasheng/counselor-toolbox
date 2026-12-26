"""程序用到的各类目录。

- 资源目录：随程序发布的只读文件（前端页面、词条、默认配置）。兼容 PyInstaller 单文件模式。
- 数据目录：用户数据（数据库、密钥、日志）。优先级：
  1. 环境变量 ``COUNSELOR_TOOLBOX_HOME``（测试与高级用户使用）；
  2. 便携模式：可执行文件旁边存在 ``CounselorToolbox-data`` 文件夹时使用它（适合放在U盘里）；
  3. 系统默认的用户数据目录（Windows 为 ``%LOCALAPPDATA%\\CounselorToolbox``）。
- 输出目录：生成的表格、文档默认保存到"我的文档/辅导员工具箱输出"，可在设置中修改。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import platformdirs

from . import APP_NAME

PORTABLE_DIR_NAME = "CounselorToolbox-data"
OUTPUT_DIR_NAME = "辅导员工具箱输出"


def is_frozen() -> bool:
    """是否运行在 PyInstaller 打包后的可执行文件中。"""
    return bool(getattr(sys, "frozen", False))


def resource_dir() -> Path:
    if is_frozen():
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
        return base / "counselor_toolbox" / "resources"
    return Path(__file__).resolve().parent / "resources"


def executable_dir() -> Path:
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path.cwd()


def default_data_dir() -> Path:
    env = os.environ.get("COUNSELOR_TOOLBOX_HOME")
    if env:
        return Path(env).expanduser().resolve()
    portable = executable_dir() / PORTABLE_DIR_NAME
    if is_frozen() and portable.is_dir():
        return portable
    return Path(platformdirs.user_data_dir(APP_NAME, appauthor=False))


def default_output_dir() -> Path:
    env = os.environ.get("COUNSELOR_TOOLBOX_HOME")
    if env:
        return Path(env).expanduser().resolve() / "output"
    try:
        docs = Path(platformdirs.user_documents_dir())
    except Exception:  # pragma: no cover - 极少数系统没有文档目录
        docs = Path.home()
    return docs / OUTPUT_DIR_NAME
