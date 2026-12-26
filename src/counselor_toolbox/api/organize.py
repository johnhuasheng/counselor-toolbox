"""文件批量整理接口：先预览，确认后执行（复制到新文件夹，原文件不动）。"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel

from .. import i18n
from ..core.organizer import OrganizePlan, execute_plan, plan_organize
from ..errors import UserError
from .check import reminder_text
from .common import get_ctx

router = APIRouter(prefix="/api/organize")
log = logging.getLogger(__name__)


class PreviewBody(BaseModel):
    source_dir: str
    target_dir: str = ""
    pattern: str = ""
    material: str = ""
    archive_mode: str = "none"
    recursive: bool = False
    grade: str = ""
    class_name: str = ""
    task: str = ""


@router.post("/preview")
def preview(request: Request, body: PreviewBody) -> dict[str, Any]:
    ctx = get_ctx(request)
    if not body.source_dir.strip():
        raise UserError("errors.organize_need_source")
    roster = ctx.roster.lite(body.grade, body.class_name)
    if not roster:
        raise UserError("errors.check_roster_empty" if ctx.roster.count() == 0 else "errors.check_scope_empty")
    source = Path(body.source_dir.strip().strip('"')).expanduser()
    target = (
        Path(body.target_dir.strip().strip('"')).expanduser()
        if body.target_dir.strip()
        else source.parent / f"{source.name}-{i18n.t('organize.result_suffix')}"
    )
    pattern = body.pattern.strip() or str(ctx.settings.get("rename_pattern") or "{学号}-{姓名}-{材料名}")
    material = body.material.strip() or source.name
    plan = plan_organize(
        source, target, roster, pattern, material, body.archive_mode, body.recursive,
        unmatched_folder=i18n.t("organize.unmatched_folder"),
    )
    data = plan.to_dict()
    data["plan_id"] = ctx.jobs.put(plan)
    data["target_exists"] = target.exists() and any(target.iterdir())
    style = str(ctx.settings.get("reminder_style", "by_class"))
    data["reminder"] = reminder_text(ctx, plan.missing, style, body.task or material, "")
    return data


class ExecuteBody(BaseModel):
    plan_id: str


@router.post("/execute")
def execute(request: Request, body: ExecuteBody) -> dict[str, Any]:
    ctx = get_ctx(request)
    plan: OrganizePlan = ctx.jobs.get(body.plan_id)
    copied = execute_plan(plan)
    log.info("organize copied %d files", copied)
    return {
        "copied": copied,
        "target_dir": plan.target_dir,
        "folder_token": ctx.outputs.register(plan.target_dir),
    }
