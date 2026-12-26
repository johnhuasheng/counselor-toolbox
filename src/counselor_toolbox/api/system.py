"""系统：词条、设置、选择/打开文件夹、下载、退出、载入演示数据。"""

from __future__ import annotations

import logging
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel

from .. import __version__, i18n, shortcuts
from ..core.pdf import detect_converter
from ..core.roster import suggest_mapping
from ..core.table_io import read_table
from ..errors import UserError
from ..paths import is_frozen
from ..sample_data import make_students, roster_xlsx
from .common import get_ctx

router = APIRouter(prefix="/api")
log = logging.getLogger(__name__)

# 允许前端修改的设置项（白名单）
EDITABLE_SETTINGS = {
    "language", "output_dir", "reminder_template", "reminder_style", "rename_pattern",
    "docgen_filename_pattern", "urgency", "export_mask_default", "column_aliases", "shortcut_hint_dismissed",
}


@router.get("/i18n/{lang}")
def get_messages(lang: str) -> dict[str, str]:
    if lang not in i18n.SUPPORTED_LANGS:
        lang = i18n.DEFAULT_LANG
    return i18n.load_messages(lang)


@router.get("/system/info")
def info(request: Request) -> dict[str, Any]:
    ctx = get_ctx(request)
    return {
        "version": __version__,
        "language": i18n.get_language(),
        "data_dir": str(ctx.data_dir),
        "output_dir": str(ctx.output_root()),
        "student_count": ctx.roster.count(),
        "pdf_converter": detect_converter(),
        "platform": sys.platform,
    }


@router.get("/settings")
def get_settings(request: Request) -> dict[str, Any]:
    ctx = get_ctx(request)
    data = ctx.settings.all()
    data["column_aliases"] = {"groups": ctx.aliases().groups}  # 含新版本补上的字段组
    data["default_reminder_template"] = i18n.t("reminder.default_template")
    data["effective_output_dir"] = str(ctx.output_root())
    return data


@router.put("/settings")
def put_settings(request: Request, body: dict[str, Any]) -> dict[str, Any]:
    ctx = get_ctx(request)
    for key, value in body.items():
        if key not in EDITABLE_SETTINGS:
            continue
        if key == "language":
            if value not in i18n.SUPPORTED_LANGS:
                raise UserError("errors.bad_request")
            i18n.set_language(value)
        if key == "column_aliases" and value is not None:
            groups = value.get("groups") if isinstance(value, dict) else None
            if not isinstance(groups, dict) or "student_id" not in groups or "name" not in groups:
                raise UserError("errors.aliases_invalid")
        if key == "output_dir" and value:
            try:
                Path(value).expanduser().mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                raise UserError("errors.output_dir_invalid") from exc
        ctx.settings.set(key, value)
    return get_settings(request)


@router.post("/settings/reset/{key}")
def reset_setting(request: Request, key: str) -> dict[str, Any]:
    if key in EDITABLE_SETTINGS:
        get_ctx(request).settings.set(key, None)
    return get_settings(request)


def _pick_folder_subprocess() -> str | None:
    """在独立进程中弹出系统的"选择文件夹"对话框（避免 GUI 与 Web 服务线程冲突，macOS 要求在主线程）。"""
    cmd = [sys.executable, "--pick-folder"] if is_frozen() else [sys.executable, "-m", "counselor_toolbox", "--pick-folder"]
    kwargs: dict[str, Any] = {}
    if sys.platform == "win32":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=600, env=env, **kwargs)
    except (OSError, subprocess.TimeoutExpired):
        return None
    out = proc.stdout.decode("utf-8", errors="ignore").strip()
    return out or None


@router.post("/system/pick-folder")
def pick_folder() -> dict[str, Any]:
    path = _pick_folder_subprocess()
    return {"path": path}


class OpenBody(BaseModel):
    token: str


def open_in_file_manager(path: Path) -> None:
    if sys.platform == "win32":
        os.startfile(str(path))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])


@router.post("/system/open-folder")
def open_folder(request: Request, body: OpenBody) -> dict[str, bool]:
    path = Path(get_ctx(request).outputs.resolve(body.token))
    if path.is_file():
        path = path.parent
    if not path.exists():
        raise UserError("errors.file_not_found", status=404)
    try:
        open_in_file_manager(path)
    except OSError as exc:
        raise UserError("errors.open_folder_failed", path=str(path)) from exc
    return {"ok": True}


@router.post("/system/open-data-folder")
def open_data_folder(request: Request) -> dict[str, bool]:
    open_in_file_manager(get_ctx(request).data_dir)
    return {"ok": True}


@router.get("/files/{token}")
def download(request: Request, token: str) -> FileResponse:
    path = Path(get_ctx(request).outputs.resolve(token))
    if not path.is_file():
        raise UserError("errors.file_not_found", status=404)
    return FileResponse(path, filename=path.name)


@router.post("/system/shutdown")
def shutdown(request: Request) -> dict[str, bool]:
    ctx = get_ctx(request)
    ctx.jobs.clear()
    if ctx.shutdown:
        ctx.shutdown()
    return {"ok": True}


@router.post("/system/load-demo")
def load_demo(request: Request) -> dict[str, Any]:
    """名单为空时，载入随机生成的虚构名单，方便先熟悉功能。"""
    ctx = get_ctx(request)
    if ctx.roster.count() > 0:
        raise UserError("errors.demo_roster_not_empty")
    table = read_table(roster_xlsx(make_students()), "demo.xlsx", ctx.aliases().all_aliases())
    result = ctx.roster.import_table(table, suggest_mapping(table.headers, ctx.aliases()))
    log.info("demo roster loaded: %d", result.added)
    return result.to_dict()


# ---------------------------------------------------------------- 快捷启动


class ShortcutBody(BaseModel):
    desktop: bool = True
    menu: bool = True
    hotkey: str | None = shortcuts.DEFAULT_HOTKEY


@router.get("/system/shortcut")
def shortcut_status() -> dict[str, Any]:
    return shortcuts.status()


@router.post("/system/shortcut")
def create_shortcut(request: Request, body: ShortcutBody) -> dict[str, Any]:
    ctx = get_ctx(request)
    created = shortcuts.create(ctx.data_dir, desktop=body.desktop, menu=body.menu, hotkey=body.hotkey)
    log.info("shortcuts created: %d", len(created))
    return {"created": created, **shortcuts.status()}


@router.delete("/system/shortcut")
def remove_shortcut() -> dict[str, Any]:
    return {"removed": shortcuts.remove(), **shortcuts.status()}
