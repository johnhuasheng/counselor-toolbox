"""快捷启动：在桌面 / 开始菜单（应用程序菜单）创建带图标的快捷方式，Windows 上还可以设置全局快捷键。

- Windows：创建 .lnk 快捷方式，图标取自程序本身；快捷键（默认 Ctrl+Alt+F）由 Windows 资源管理器负责响应，
  程序不需要常驻后台。快捷方式以"最小化窗口"启动，黑色窗口不会挡在前面。
- macOS：在"应用程序"中创建一个小的 .app 启动器（带图标），桌面上放一个替身。系统没有通用的快捷键机制，
  可在"快捷指令"中自行设置。
- Linux：创建 .desktop 启动器（应用菜单 + 桌面）。快捷键请在桌面环境的键盘设置中添加。

按快捷键时如果程序已经在运行，会直接在浏览器中打开它（见 instance.py），不会启动第二个。
"""

from __future__ import annotations

import contextlib
import os
import plistlib
import shlex
import shutil
import string
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import __version__, i18n
from .errors import UserError
from .paths import default_data_dir, is_frozen, resource_dir

DEFAULT_HOTKEY = "F"  # Ctrl+Alt+F，F 取"辅导员"拼音首字母
HOTKEY_KEYS = list(string.ascii_uppercase + string.digits)
LAUNCHER_ARG = "--launcher"
BUNDLE_ID = "io.github.counselor-toolbox.launcher"


@dataclass
class LaunchSpec:
    """快捷方式要执行的命令。"""

    target: str
    args: list[str] = field(default_factory=list)
    workdir: str = ""


def launch_spec(data_dir: Path) -> LaunchSpec:
    if is_frozen():
        target, args = sys.executable, [LAUNCHER_ARG]
    else:  # 从源码运行：用当前 Python 解释器启动本包
        target, args = sys.executable, ["-m", "counselor_toolbox", LAUNCHER_ARG]
    if data_dir.resolve() != default_data_dir().resolve():
        args += ["--data-dir", str(data_dir)]
    workdir = str(Path(target).parent) if is_frozen() else str(Path.home())
    return LaunchSpec(target, args, workdir)


def shortcut_names() -> list[str]:
    """各语言下的快捷方式名称（切换过界面语言时也能找到旧的快捷方式）。"""
    names = [i18n.load_messages(lang).get("app.title", "Counselor Toolbox") for lang in i18n.SUPPORTED_LANGS]
    current = i18n.t("app.title")
    return [current, *[n for n in names if n != current]]


def _icon_copy(data_dir: Path, ext: str) -> Path:
    """把图标复制到数据目录：单文件程序运行时解压的临时目录在退出后会被删除，不能直接引用。"""
    target = data_dir / "icons" / f"app.{ext}"
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(resource_dir() / "icons" / f"app.{ext}", target)
    return target


def normalize_hotkey(key: str | None) -> str | None:
    if not key:
        return None
    key = key.strip().upper()
    if key not in HOTKEY_KEYS:
        raise UserError("errors.shortcut_bad_hotkey")
    return key


# ---------------------------------------------------------------- Windows


def _wscript_shell() -> Any:
    import pythoncom  # type: ignore[import-not-found]
    import win32com.client  # type: ignore[import-not-found]

    pythoncom.CoInitialize()  # 接口在线程池中执行，每个线程都要初始化 COM
    return win32com.client.Dispatch("WScript.Shell")


def windows_locations() -> dict[str, Path]:
    shell = _wscript_shell()
    return {"desktop": Path(shell.SpecialFolders("Desktop")), "menu": Path(shell.SpecialFolders("Programs"))}


def _create_lnk(path: Path, spec: LaunchSpec, icon: str, hotkey: str | None) -> None:
    link = _wscript_shell().CreateShortcut(str(path))
    link.TargetPath = spec.target
    link.Arguments = subprocess.list2cmdline(spec.args)  # Windows 命令行的引号规则
    link.WorkingDirectory = spec.workdir
    link.IconLocation = icon
    link.Description = i18n.t("shortcut.description")
    link.WindowStyle = 7  # 最小化启动：黑色窗口不挡在前面，浏览器会自动打开
    link.Hotkey = f"CTRL+ALT+{hotkey}" if hotkey else ""
    link.Save()


def read_lnk_hotkey(path: Path) -> str | None:
    """读取快捷方式上的快捷键，返回按键字母（如 "F"），没有设置时返回 None。"""
    with contextlib.suppress(Exception):
        value = str(_wscript_shell().CreateShortcut(str(path)).Hotkey or "")
        key = value.rsplit("+", 1)[-1].strip().upper()
        if key in HOTKEY_KEYS and "+" in value:
            return key
    return None


# ---------------------------------------------------------------- macOS


def build_macos_app(apps_dir: Path, name: str, spec: LaunchSpec, icns: Path) -> Path:
    """生成一个最小的 .app：启动脚本 + Info.plist + 图标。"""
    bundle = apps_dir / f"{name}.app"
    if bundle.exists():
        shutil.rmtree(bundle)
    macos, resources = bundle / "Contents" / "MacOS", bundle / "Contents" / "Resources"
    macos.mkdir(parents=True)
    resources.mkdir(parents=True)
    shutil.copyfile(icns, resources / "app.icns")
    script = macos / "launch"
    command = shlex.join([spec.target, *spec.args])
    script.write_text(f"#!/bin/sh\ncd {shlex.quote(spec.workdir)} || cd ~\nexec {command}\n", encoding="utf-8")
    script.chmod(0o755)
    info = {
        "CFBundleName": name, "CFBundleDisplayName": name, "CFBundleIdentifier": BUNDLE_ID,
        "CFBundleExecutable": "launch", "CFBundleIconFile": "app.icns", "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": __version__, "LSUIElement": False,
    }
    (bundle / "Contents" / "Info.plist").write_bytes(plistlib.dumps(info))
    return bundle


# ---------------------------------------------------------------- Linux


def _desktop_quote(arg: str) -> str:
    """按 freedesktop 规范给 Exec 中的参数加引号。"""
    if arg and not any(c in arg for c in ' \t\n"\'\\><~|&;$*?#()`'):
        return arg
    escaped = arg.replace("\\", "\\\\").replace('"', '\\"').replace("`", "\\`").replace("$", "\\$")
    return f'"{escaped}"'


def build_desktop_entry(path: Path, name: str, spec: LaunchSpec, png: Path) -> Path:
    exec_line = " ".join(_desktop_quote(a) for a in [spec.target, *spec.args]).replace("%", "%%")
    lines = [
        "[Desktop Entry]", "Type=Application", f"Name={name}", f"Comment={i18n.t('shortcut.description')}",
        f"Exec={exec_line}", f"Path={spec.workdir}", f"Icon={png}", "Terminal=false", "Categories=Office;Education;",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    path.chmod(0o755)
    return path


# ---------------------------------------------------------------- 对外接口


def default_locations() -> dict[str, Path]:
    """各系统上"桌面"和"菜单"所在的文件夹。"""
    home = Path.home()
    if sys.platform == "win32":
        return windows_locations()
    if sys.platform == "darwin":
        return {"desktop": home / "Desktop", "menu": home / "Applications"}
    data_home = Path(os.environ.get("XDG_DATA_HOME") or home / ".local" / "share")
    return {"desktop": home / "Desktop", "menu": data_home / "applications"}


def _file_name(name: str) -> str:
    if sys.platform == "win32":
        return f"{name}.lnk"
    if sys.platform == "darwin":
        return f"{name}.app"
    return "counselor-toolbox.desktop"


def _existing(folder: Path) -> Path | None:
    for name in shortcut_names():
        candidate = folder / _file_name(name)
        if candidate.exists() or candidate.is_symlink():
            return candidate
    return None


def status(locations: dict[str, Path] | None = None) -> dict[str, Any]:
    try:
        locations = locations or default_locations()
    except Exception:
        return {"supported": False, "hotkey_supported": False, "exists": {}, "hotkey": DEFAULT_HOTKEY}
    exists = {where: _existing(folder) is not None for where, folder in locations.items()}
    hotkey = None
    if sys.platform == "win32":
        for folder in locations.values():
            found = _existing(folder)
            if found and (hotkey := read_lnk_hotkey(found)):
                break
    return {
        "supported": True,
        "hotkey_supported": sys.platform == "win32",
        "exists": exists,
        "hotkey": hotkey,
        "default_hotkey": DEFAULT_HOTKEY,
        "keys": HOTKEY_KEYS,
        "platform": sys.platform,
    }


def create(
    data_dir: Path,
    desktop: bool = True,
    menu: bool = True,
    hotkey: str | None = DEFAULT_HOTKEY,
    locations: dict[str, Path] | None = None,
) -> list[str]:
    """创建快捷方式，返回创建的路径。已有的旧快捷方式会被替换（例如程序换了位置之后重新创建）。"""
    if not (desktop or menu):
        raise UserError("errors.shortcut_none_selected")
    hotkey = normalize_hotkey(hotkey)
    try:
        locations = locations or default_locations()
        remove(locations)
        spec = launch_spec(data_dir)
        name = shortcut_names()[0]
        created: list[Path] = []
        if sys.platform == "win32":
            icon = f"{spec.target},0" if is_frozen() else f"{_icon_copy(data_dir, 'ico')},0"
            # 快捷键只设置在一个快捷方式上（两个相同的快捷键会冲突）；优先放在开始菜单，不怕整理桌面时被删
            hotkey_on = "menu" if menu else "desktop"
            for where, wanted in (("desktop", desktop), ("menu", menu)):
                if wanted:
                    path = locations[where] / _file_name(name)
                    path.parent.mkdir(parents=True, exist_ok=True)
                    _create_lnk(path, spec, icon, hotkey if where == hotkey_on else None)
                    created.append(path)
        elif sys.platform == "darwin":
            app = build_macos_app(locations["menu"], name, spec, _icon_copy(data_dir, "icns"))
            if menu:
                created.append(app)
            if desktop:
                alias = locations["desktop"] / app.name
                alias.parent.mkdir(parents=True, exist_ok=True)
                alias.symlink_to(app)
                created.append(alias)
        else:
            png = _icon_copy(data_dir, "png")
            for where, wanted in (("desktop", desktop), ("menu", menu)):
                if wanted:
                    created.append(build_desktop_entry(locations[where] / _file_name(name), name, spec, png))
    except UserError:
        raise
    except PermissionError as exc:
        raise UserError("errors.shortcut_permission") from exc
    except Exception as exc:
        raise UserError("errors.shortcut_failed") from exc
    return [str(p) for p in created]


def remove(locations: dict[str, Path] | None = None) -> int:
    """删除本程序创建的快捷方式（只删除我们自己命名的文件）。"""
    locations = locations or default_locations()
    count = 0
    for folder in locations.values():
        for name in shortcut_names():
            path = folder / _file_name(name)
            if path.is_symlink() or path.is_file():
                path.unlink()
                count += 1
            elif path.is_dir() and path.suffix == ".app":
                shutil.rmtree(path)
                count += 1
    return count
