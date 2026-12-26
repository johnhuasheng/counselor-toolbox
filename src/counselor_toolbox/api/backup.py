"""备份与迁移接口。"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from fastapi import APIRouter, File, Form, Request, UploadFile
from pydantic import BaseModel

from .. import i18n
from ..core.backup import export_backup, read_backup, restore, snapshot
from .common import get_ctx, output_payload, read_upload

router = APIRouter(prefix="/api/backup")
log = logging.getLogger(__name__)


class ExportBody(BaseModel):
    password: str


@router.post("/export")
def export(request: Request, body: ExportBody) -> dict[str, Any]:
    ctx = get_ctx(request)
    blob = export_backup(ctx.db, ctx.cipher, body.password)
    folder = ctx.new_output_dir("feature.backup")
    path = folder / f"CounselorToolbox-{datetime.now().strftime('%Y%m%d-%H%M%S')}.ctbak"
    path.write_bytes(blob)
    log.info("backup exported (%d bytes)", len(blob))
    return output_payload(ctx, path, folder)


@router.post("/import")
async def import_backup(request: Request, file: UploadFile = File(...), password: str = Form(...)) -> dict[str, Any]:
    ctx = get_ctx(request)
    data = read_backup(await read_upload(file), password)  # 密码错误会在这里报错，本机数据不受影响
    snapshot(ctx.db, ctx.data_dir)
    counts = restore(ctx.db, ctx.cipher, data)
    i18n.set_language(str(ctx.settings.get("language", i18n.DEFAULT_LANG)))
    ctx.jobs.clear()
    log.info("backup restored")
    return counts
