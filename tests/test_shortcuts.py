"""快捷启动：快捷方式 / 启动器 / 快捷键。所有测试都写到临时目录，不碰真实桌面。"""

from __future__ import annotations

import plistlib
import struct
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from counselor_toolbox import shortcuts
from counselor_toolbox.context import AppContext
from counselor_toolbox.errors import UserError
from counselor_toolbox.paths import resource_dir


def _locations(tmp_path: Path) -> dict[str, Path]:
    return {"desktop": tmp_path / "Desktop", "menu": tmp_path / "Programs"}


def test_launch_spec_and_hotkey_validation(tmp_path: Path) -> None:
    spec = shortcuts.launch_spec(tmp_path / "custom-data")
    assert spec.target == sys.executable
    assert spec.args[:3] == ["-m", "counselor_toolbox", shortcuts.LAUNCHER_ARG]
    assert spec.args[-2:] == ["--data-dir", str(tmp_path / "custom-data")]  # 非默认数据目录要带上
    assert shortcuts.normalize_hotkey(" f ") == "F"
    assert shortcuts.normalize_hotkey("") is None
    with pytest.raises(UserError):
        shortcuts.normalize_hotkey("F1")


def test_icon_resources_are_valid() -> None:
    icons = resource_dir() / "icons"
    ico = (icons / "app.ico").read_bytes()
    assert ico[:4] == b"\0\0\1\0" and struct.unpack("<H", ico[4:6])[0] == 7
    assert (icons / "app.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    icns = (icons / "app.icns").read_bytes()
    assert icns[:4] == b"icns" and struct.unpack(">I", icns[4:8])[0] == len(icns)


def test_linux_desktop_entry(tmp_path: Path) -> None:
    spec = shortcuts.LaunchSpec("/opt/my apps/CounselorToolbox", ["--launcher", "--data-dir", "/home/u/数据 100%"], "/opt/my apps")
    path = shortcuts.build_desktop_entry(tmp_path / "apps" / "counselor-toolbox.desktop", "辅导员工具箱", spec, tmp_path / "app.png")
    text = path.read_text(encoding="utf-8")
    assert text.startswith("[Desktop Entry]\n") and "Name=辅导员工具箱" in text
    assert 'Exec="/opt/my apps/CounselorToolbox" --launcher --data-dir "/home/u/数据 100%%"' in text
    assert f"Icon={tmp_path / 'app.png'}" in text and "Terminal=false" in text


def test_macos_app_bundle(tmp_path: Path) -> None:
    spec = shortcuts.LaunchSpec("/Users/u/Downloads/CounselorToolbox-macos-arm64", ["--launcher"], "/Users/u/Downloads")
    icns = resource_dir() / "icons" / "app.icns"
    app = shortcuts.build_macos_app(tmp_path, "辅导员工具箱", spec, icns)
    info = plistlib.loads((app / "Contents" / "Info.plist").read_bytes())
    assert info["CFBundleExecutable"] == "launch" and info["CFBundleIconFile"] == "app.icns"
    script = (app / "Contents" / "MacOS" / "launch").read_text(encoding="utf-8")
    assert script.startswith("#!/bin/sh\n") and "exec /Users/u/Downloads/CounselorToolbox-macos-arm64 --launcher" in script
    assert (app / "Contents" / "Resources" / "app.icns").read_bytes() == icns.read_bytes()
    shortcuts.build_macos_app(tmp_path, "辅导员工具箱", spec, icns)  # 重新创建会替换旧的
    assert len(list(tmp_path.iterdir())) == 1


@pytest.mark.skipif(sys.platform != "win32", reason="Windows 快捷方式")
def test_windows_shortcuts_with_hotkey(tmp_path: Path) -> None:
    locations = _locations(tmp_path)
    created = shortcuts.create(tmp_path / "data", desktop=True, menu=True, hotkey="F", locations=locations)
    assert sorted(Path(p).parent.name for p in created) == ["Desktop", "Programs"]
    desktop_lnk, menu_lnk = (locations[k] / "辅导员工具箱.lnk" for k in ("desktop", "menu"))
    # 快捷键只放在开始菜单那一个上，避免两个快捷方式抢同一个快捷键
    assert shortcuts.read_lnk_hotkey(menu_lnk) == "F" and shortcuts.read_lnk_hotkey(desktop_lnk) is None
    link = shortcuts._wscript_shell().CreateShortcut(str(menu_lnk))
    assert Path(link.TargetPath) == Path(sys.executable)
    assert "--launcher" in link.Arguments and "-m counselor_toolbox" in link.Arguments
    assert link.WindowStyle == 7 and link.IconLocation.endswith("app.ico,0")
    st = shortcuts.status(locations)
    assert st["exists"] == {"desktop": True, "menu": True} and st["hotkey"] == "F"
    # 只放桌面、不设快捷键：旧的会被替换
    shortcuts.create(tmp_path / "data", desktop=True, menu=False, hotkey=None, locations=locations)
    assert shortcuts.status(locations)["exists"] == {"desktop": True, "menu": False}
    assert shortcuts.status(locations)["hotkey"] is None
    assert shortcuts.remove(locations) == 1
    with pytest.raises(UserError):
        shortcuts.create(tmp_path / "data", desktop=False, menu=False, locations=locations)


def test_shortcut_api(client: TestClient, ctx: AppContext, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    locations = _locations(tmp_path)
    for folder in locations.values():
        folder.mkdir()
    monkeypatch.setattr(shortcuts, "default_locations", lambda: locations)
    st = client.get("/api/system/shortcut").json()
    assert st["supported"] and st["exists"] == {"desktop": False, "menu": False} and st["default_hotkey"] == "F"
    r = client.post("/api/system/shortcut", json={"desktop": True, "menu": True, "hotkey": "G"})
    assert r.status_code == 200, r.text
    assert r.json()["exists"] == {"desktop": True, "menu": True}
    if sys.platform == "win32":
        assert r.json()["hotkey"] == "G"
    assert client.post("/api/system/shortcut", json={"hotkey": "!!"}).status_code == 400
    assert client.delete("/api/system/shortcut").json()["removed"] >= 2
    assert client.put("/api/settings", json={"shortcut_hint_dismissed": True}).status_code == 200
    assert client.get("/api/settings").json()["shortcut_hint_dismissed"] is True
